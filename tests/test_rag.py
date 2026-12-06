"""Offline tests for uyum.rag (MET-46). No network, no embedding model."""
import json

import pytest

from uyum.rag import facts, keys, law, llm, prompt, retrieve, search


def test_amendment_markers_become_dated_notes():
    text = "(1) Eski hüküm. (5) (Ek:RG-1/7/2026-33297) (3) Yeni fıkra. (2) (Değişik:RG-1/2/2022-31737) Eski değişiklik."
    out = law.dated(text)
    assert "[2026-07-01 tarihinde eklendi; bu tarihten önce yayınlanan reklamlara uygulanmaz] Yeni fıkra." in out
    assert "RG-" not in out and "2022" not in out  # older amendments apply to every ad in the data


def test_regulation_has_no_raw_markers_and_dates_article_14():
    t = law.regulation_text()
    assert "(Ek:RG" not in t and "(Değişik:RG" not in t
    art14 = t[t.index("MADDE 14 "): t.index("MADDE 15 ")]
    assert "2026-07-01 tarihinde değiştirildi" in art14


def test_law_block_includes_sources():
    b = law.law_block()
    assert "6502" in b and "Sosyal Medya Etkileyicileri" in b and "Fiyat Bilgisi" in b
    assert law.law_block(("regulation",)).count("=====") == 0


def test_strict_key_matches_spelling_variants():
    assert keys.strict_key("TT Mobil İletişim Hizmetleri A.Ş.") == keys.strict_key("TT Mobil İletişim Hizm. A. Ş.")
    assert keys.shared("Migros Ticaret A.Ş.", "Migros Tic. A.Ş. (Macrocenter)")
    assert not keys.shared("Ayşe Yılmaz", "Ayşe Yılmaz")  # people are not matched


def test_turkish_tokens_fold_dotted_i_and_stem():
    assert search.tokens("İNDİRİMLİ Satış") == ["indiri", "satış"]


def test_threads_setting_overrides_core_count(monkeypatch):
    monkeypatch.setenv("UYUM_THREADS", "2")
    assert search.threads() == 2
    monkeypatch.delenv("UYUM_THREADS")
    assert search.threads() >= 1


def _records():
    base = {"medium": "Instagram", "desc": "", "claims": [], "keywords": [], "articles": [], "families": [],
            "fix": "", "date": "2025-01-01", "respondent": "X Ltd. Şti."}
    return [
        dict(base, id="a", violation=True, families=["ortulu_reklam"], articles=["23/A"],
             pattern="influencer paylaşımında reklam ibaresi yok marka etiketi var", decisive="etiket eksik",
             fix="Reklam ibaresi eklenmeli"),
        dict(base, id="b", violation=True, families=["indirim_fiyat"], articles=["14"],
             pattern="indirim öncesi fiyat ve kampanya süresi belirtilmemiş", decisive="süre yok"),
        dict(base, id="c", violation=False, pattern="indirim öncesi fiyat ve süre açıkça verilmiş", decisive="bilgiler tam",
             respondent="Y A.Ş."),
    ]


def test_bm25_index_ranks_the_matching_pattern_first():
    idx = search.Index(_records(), search.fact_text, dense=False)
    top = idx.search("indirimden önceki fiyat yok, kampanya süresi yok", k=2, method="bm25")
    assert top[0][0]["id"] in ("b", "c")
    only_cleared = idx.search("indirim fiyat süre", k=3, method="bm25", keep=lambda d: not d["violation"])
    assert [d["id"] for d, _ in only_cleared] == ["c"]


def test_records_block_numbers_decisions_and_shows_fixes():
    text, cited = retrieve.records_block(_records()[:2], compliant=True)
    assert "[1] Kurul kararı 2025-01-01 (1 Temmuz 2026 değişikliğinden önce): İHLAL (Madde 23/A)" in text
    assert "Uygun hâli: Reklam ibaresi eklenmeli" in text
    assert [d["id"] for d in cited] == ["a", "b"]


def test_verdict_prompt_puts_the_law_first_and_the_post_last():
    item = {"rules": ["ortulu_reklam"], "medium": "Instagram", "description": "", "caption": "Harika ürün @marka"}
    msgs = prompt.verdict_messages(item, context="BENZER", law="MEVZUAT", ad_date="2026-12-05")
    assert msgs[0]["content"].startswith("MEVZUAT")
    text = msgs[1]["content"][-1]["text"]
    assert text.index("BENZER") < text.index("Yayın tarihi: 2026-12-05") < text.index("Harika ürün")


def test_fact_record_maps_cited_articles_to_rule_families():
    d = {"id": "x", "meeting": 300, "date": "2024-01-01", "medium": "TV", "desc": "", "quotes": [], "find": "",
         "ruling": "", "articles": ["7/1", "14/2", "23/A-3"], "y": {"genel": 1}}
    rec = facts.record(d, {"iddialar": ["%50 indirim"], "olgu": "süre yok", "konu": ["sunum"], "anahtar": ["indirim"]})
    assert rec["families"] == ["ortulu_reklam", "indirim_fiyat"] and rec["violation"] and rec["parsed"]
    assert facts.record(d, None)["parsed"] is False


def test_checker_explains_only_flagged_rules(monkeypatch, tmp_path):
    from uyum.rag import checker

    path = tmp_path / "facts.jsonl"
    path.write_text("\n".join(json.dumps(dict(r, parsed=True)) for r in _records()), encoding="utf-8")
    replies = iter([
        '{"kurallar": [{"kural": "ortulu_reklam", "olasilik": 90, "karar": "EVET", "gerekce": "ibare yok"},'
        ' {"kural": "sunum", "olasilik": 5, "karar": "HAYIR", "gerekce": ""}]}',
        '{"aciklama": "Reklam ibaresi yok.", "duzeltme": "Reklam yazın.", "emsal": [1, 9]}',
    ])
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {"text": next(replies), "usage": {}, "seconds": 0.1})
    c = checker.Checker(law_parts=(), facts_path=path)
    c._index = search.Index(facts.load(path), search.fact_text, dense=False)
    monkeypatch.setattr(retrieve, "whole_post", lambda idx, post, **k: [d for d, _ in idx.search(
        retrieve.post_text(post), k=2, method="bm25")])
    monkeypatch.setattr(retrieve, "closest_cleared", lambda *a, **k: [])
    out = c.check({"medium": "Instagram hikâyesi", "caption": "Bu serumu çok sevdim @marka"}, ["ortulu_reklam", "sunum"])
    assert out["flagged"] == ["ortulu_reklam"]
    assert len(out["explanation"]["precedents"]) == 1  # number 9 is not in the context and is dropped


@pytest.mark.parametrize("text,expected", [("ok {\"a\": 1} tail", {"a": 1}), ("no json", None), ("{bad", None)])
def test_json_object(text, expected):
    assert llm.json_object(text) == expected
