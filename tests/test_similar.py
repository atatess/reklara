"""Closest Board decision (MET-21). No model is loaded; the search runs on data/cases.jsonl."""

import json

import pytest

from uyum import serve
from uyum import similar as S
from uyum.similar import Index

CANDLE_AD = "Her Şeyde %50 İndirim! Tüm mumlarda geçerli, kokulu mumlar ve tütsüler hariç."


def case(case_id, description, articles, label="violation", sanctions=("stop",), fine=None,
         respondent="X A.Ş.", meeting=363):
    return {"case_id": case_id, "meeting": meeting, "meeting_date": "2025-11-13",
            "respondent": respondent, "ad_description": description, "ad_quotes": [],
            "findings": description, "label": label, "articles": articles,
            "sanctions": list(sanctions), "fine_tl": fine}


def test_turkish_lowercase_and_stems():
    assert S.tokens("İNDİRİM") == S.tokens("indirim") == ["indir"]
    assert S.tokens("IŞIK") == ["ışık"]
    assert S.tokens("indirimde indirimli") == ["indir", "indir"]  # suffixes share one stem
    assert S.tokens("a b") == []                                  # one-letter words carry nothing


def test_bm25_prefers_the_rarer_shared_word_and_filters_by_rule_family():
    index = Index([
        case("a", "kokulu mum indirim", ["14/1"], respondent="Mum Evi"),
        case("b", "indirim indirim indirim", ["14/1"], respondent="Her Yerde Indirim"),
        case("c", "kokulu mum etkileyici paylaşım", ["22/1"], respondent="Influencer"),
        case("d", "kokulu mum indirim", ["14/1"], label="clear", respondent="Temiz"),
    ])
    hits = index.search("kokulu mum indirimi", "indirim_fiyat")
    assert [h["case_id"] for h in hits] == ["a", "b"]   # c is another family, d was cleared
    assert [h["case_id"] for h in index.search("kokulu mum", "ortulu_reklam")] == ["c"]
    assert index.search("alakasız kelimeler", "indirim_fiyat") == []
    assert len(index.search("indirim", "indirim_fiyat", k=1)) == 1


def test_result_fields_and_line():
    hit = Index([case("a", "Her şeyde %50 indirim", ["14/1"], sanctions=("stop", "fine"),
                      fine=550059.0, respondent="Sebra Home İnşaat", meeting=363)]
                ).search("indirim", "indirim_fiyat")[0]
    assert hit["line"] == "Benzer karar: Sebra Home İnşaat, 363. toplantı, durdurma, idari para cezası (550.059 TL)"
    assert hit["sanctions"] == ["durdurma", "idari para cezası"]
    assert hit["fine_tl"] == 550059.0 and hit["summary"] == "Her şeyde %50 indirim"
    no_fine = Index([case("b", "indirim", ["14/1"])]).search("indirim", "indirim_fiyat")[0]
    assert no_fine["line"] == "Benzer karar: X A.Ş., 363. toplantı, durdurma"


@pytest.mark.parametrize("raw, shown", [
    ("Şemsettin Cumhur PARÇALAR", "Şahıs işletmesi"),
    ("Prof. Dr. Engin ERSÖZ", "Şahıs işletmesi"),
    ("Nazan ERTUĞRUL (Nazan Beauty Güzellik Salonu)", "Nazan Beauty Güzellik Salonu"),
    ("Büşra Temuçin (Büşra Kuaför)", "Büşra Kuaför"),
    ("https://www.youtube.com/@SLOTMASTER5", "Bir sosyal medya hesabı"),
    ("Sebra Home Ticaret Anonim Şirketi", "Sebra Home Ticaret Anonim Şirketi"),
    ("ÖRNEK İNŞAAT SAN. VE TİC. LTD. ŞTİ.", "ÖRNEK İNŞAAT SAN. VE TİC. LTD. ŞTİ."),
    ("Vasfi Bilgiç Sebra Home İnşaat", "Vasfi Bilgiç Sebra Home İnşaat"),   # known limit
    ("Kızıl Emlak", "Kızıl Emlak"),
    ("  ", "Belirsiz"),
])
def test_individuals_are_not_named_but_companies_are(raw, shown):
    assert S.display_name(raw) == shown


def test_search_results_use_the_display_name_and_hide_account_handles():
    hit = Index([case("a", "@fulya_guzellik hesabından indirim paylaşımı https://x.com/a", ["14/1"],
                      respondent="Fulya SEZER")]).search("indirim", "indirim_fiyat")[0]
    assert hit["respondent"] == "Şahıs işletmesi"
    assert hit["line"].startswith("Benzer karar: Şahıs işletmesi, 363. toplantı")
    assert "@fulya_guzellik" not in hit["summary"] and "https://" not in hit["summary"]


def test_no_real_respondent_shows_an_account_or_a_bare_person_name():
    rows = [json.loads(line) for line in S.CASES_PATH.read_text(encoding="utf-8").splitlines()]
    for r in rows:
        raw, shown = " ".join(r["respondent"].split()), S.display_name(r["respondent"])
        assert "@" not in shown and "http" not in shown and shown
        if shown == raw and not S._LEGAL.search(raw):
            assert not S._SURNAME.search(raw), raw   # "Ad SOYAD" without a business name is hidden


def test_repeated_case_ids_are_different_decisions():
    index = Index([case("same", "indirim mum", ["14/1"], respondent="Birinci"),
                   case("same", "indirim mum", ["14/1"], respondent="İkinci")])
    assert {h["respondent"] for h in index.search("indirim mum", "indirim_fiyat")} == {"Birinci", "İkinci"}


def test_sebra_home_comes_back_for_a_candle_discount_ad():
    hits = S.closest(CANDLE_AD, "indirim_fiyat")
    assert 1 <= len(hits) <= 3
    assert hits[0]["case_id"] == "rk363-2025-3574"
    assert "Sebra Home" in hits[0]["respondent"] and hits[0]["meeting"] == 363
    assert hits[0]["line"].endswith("363. toplantı, durdurma")


def test_real_cases_are_all_violations_of_the_asked_family():
    rows = [json.loads(line) for line in S.CASES_PATH.read_text(encoding="utf-8").splitlines()]
    by_id = {}
    for r in rows:
        by_id.setdefault(r["case_id"], []).append(r)
    for rule in ("indirim_fiyat", "ortulu_reklam"):
        for hit in S.closest("indirim influencer reklam paylaşım mum", rule):
            case_ = next(r for r in by_id[hit["case_id"]] if r["meeting"] == hit["meeting"])
            assert case_["label"] == "violation"


def test_closest_ignores_blank_queries_and_unknown_rules():
    assert S.closest("   ", "indirim_fiyat") == []
    assert S.closest("indirim", "no_such_rule") == []


def test_missing_cases_file_switches_the_feature_off(monkeypatch, tmp_path):
    monkeypatch.setattr(S, "_index", None)
    monkeypatch.setattr(S, "CASES_PATH", tmp_path / "missing.jsonl")
    with pytest.warns(UserWarning, match="similar Board decisions are switched off"):
        assert S.load_index(tmp_path / "missing.jsonl") is None


def test_check_adds_similar_decisions_unless_the_verdict_is_publish(monkeypatch):
    def no_model(*args, **kwargs):
        raise AssertionError("discount checks must not call the model")
    monkeypatch.setattr(serve.M, "score", no_model)
    cfg = {"platt": [1, 0], "thresholds": {"t_publish": .1, "t_fix": .9}}
    checker = serve.Checker(None, None, {"rules": {"indirim_fiyat": cfg}})

    fix = checker.check(CANDLE_AD, discount={"excluded": ["kokulu mumlar", "tütsüler"]})
    rule = fix["rules"][0]
    assert rule["decision"] == "fix"
    assert rule["similar_decisions"][0]["case_id"] == "rk363-2025-3574"

    good = checker.check(
        "Tüm soya mumlarında %20 indirim! 400 TL yerine 320 TL. Kampanya 1-15 Aralık 2026 tarihleri arasında geçerlidir.",
        discount={"price_before": 400, "lowest_price_10d": 400, "discounted_price": 320,
                  "start_date": "2026-12-01", "end_date": "2026-12-15", "channel": "Instagram"})
    assert good["rules"][0]["decision"] == "publish"
    assert "similar_decisions" not in good["rules"][0]

    nothing = checker.check("", discount={"excluded": []})   # nothing to search with
    assert nothing["rules"][0]["similar_decisions"] == []
