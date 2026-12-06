"""Checks for the issue #22 audit helpers and the old-bulletin filter. Synthetic data only."""

import collections
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uyum.dataset import build_examples  # noqa: E402
from uyum.oldaudit import (docx_text, leak_flags, match_originals, rule_rows, segment, squash,  # noqa: E402
                           stratified_sample, weighted_rate, wilson)
from uyum.oldcases import (DATE_FIXES, advertiser_keys, cap_per_advertiser, era_matched,  # noqa: E402
                           old_rows, overlap_report, repair, select_cases)


def case(meeting, no, respondent="Deneme Gıda A.Ş.", label="violation", articles=("7/1", "13/1"),
         findings="İnternet sitesinde “Yüzde elli indirim” ifadesine yer verildiği tespit edilmiştir.",
         decision="Yapılan incelemeler sonucunda mevzuata aykırı olduğuna karar verilmiştir.", **extra):
    year = 2000 + meeting // 20
    return {"case_id": f"rk{meeting}-{year}-{no}", "meeting": meeting, "meeting_date": f"{year}-01-01",
            "sector": "GIDA", "file_no": f"{year}/{no}", "respondent": respondent,
            "ad_description": "reklam", "medium": "İnternet", "findings": findings, "decision": decision,
            "label": label, "articles": list(articles) if label == "violation" else [], **extra}


HELD = [case(366, 1, "TURKCELL İLETİŞİM HİZMETLERİ A.Ş.", findings="Kalibrasyon metni."),
        case(371, 2, "Migros Ticaret A.Ş.", findings="Test metni.")]


# ---------------------------------------------------------- extraction

def make_docx(path, paragraphs):
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t xml:space='preserve'>{p}</w:t></w:r>"
                   "<w:del><w:r><w:delText>SILINDI</w:delText></w:r></w:del></w:p>" for p in paragraphs)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document xmlns:w='{ns}'><w:body>{body}</w:body></w:document>")


def test_independent_segmentation(tmp_path):
    path = tmp_path / "rk_300.docx"
    make_docx(path, [
        "KOZMETİK", "1)", "Dosya No: 2019/10", "Şikayet Edilen: Örnek A.Ş.",
        "Şikayet Edilen Reklâm: Bir internet sitesi", "Reklam Yayın Tarihi: 01.01.2020",
        "Tespitler: Sitede “mucize” ifadesi görülmüştür.Değerlendirme/Karar: Aykırı olduğuna.",
        "GIDA", "2)", "Dosya  No: 2019 / 11", "Şikayet Edilen: Diğer Ltd. Şti.",
        "Tespitler: Metin.", "Değerlendirme / Karar: Aykırı olmadığına.",
    ])
    text = docx_text(path)
    assert "SILINDI" not in text  # tracked deletions are not part of the bulletin
    first, second = segment(text)
    assert first["respondent"] == "Örnek A.Ş."
    assert first["ad_description"] == "Bir internet sitesi"
    assert first["findings"].endswith("görülmüştür.")
    assert first["decision"] == "Aykırı olduğuna."  # trailing sector heading dropped
    assert second["file_no"] == "2019/11" and second["decision"] == "Aykırı olmadığına."
    matched = match_originals([{"meeting": 300, "file_no": "2019/11"}, {"meeting": 300, "file_no": "2019/99"}],
                              {300: [first, second]})
    assert matched == [second, None]


def test_squash_ignores_extractor_hyphenation():
    assert squash("e￾ticaret “reklam”") == squash('e-ticaret "reklam"')
    assert squash("bir iki") != squash("iki bir")


# ---------------------------------------------------------- statistics

def test_intervals():
    lo, hi = wilson(0, 239)
    assert lo == 0 and 0.015 < hi < 0.017
    lo, hi = wilson(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-3) and hi == pytest.approx(0.7634, abs=1e-3)
    rate, lo, hi = weighted_rate([(0, 10, 900), (5, 10, 100)])
    assert rate == pytest.approx(0.05) and lo <= rate < hi


def test_sample_is_seeded_stratified_and_one_row_per_case():
    cases = [case(250, i, label="clear" if i % 3 == 0 else "violation") for i in range(60)]
    quotas = {("clear", "genel"): {"B": 5}, ("positive", "indirim_fiyat"): {"B": 7},
              ("negative_on_violation", "sunum"): {"B": 4}}
    a = stratified_sample(cases, seed=3, quotas=quotas)
    assert a == stratified_sample(list(reversed(cases)), seed=3, quotas=quotas)
    assert collections.Counter((r["bucket"], r["rule"]) for r in a) == {
        ("clear", "genel"): 5, ("positive", "indirim_fiyat"): 7, ("negative_on_violation", "sunum"): 4}
    assert len({(r["case_id"], r["occurrence"]) for r in a}) == len(a)
    assert len({r["row_id"] for r in rule_rows(cases)}) == len(list(rule_rows(cases)))


def test_leak_markers_ignore_quoted_ad_copy():
    quoted = "Reklamda “rakipler yanıltıcı, mevzuata aykırı” ifadesine yer verildiği tespit edilmiştir."
    assert not any(leak_flags(quoted).values())
    own = "Güzellik salonlarında izin verilmeyen işlemlerin tanıtıldığı tespit edilmiştir."
    assert leak_flags(own)["verdict_language"]
    moved = "Tanıtım yapıldığı tespit edilmiştir. sorunundan çarpıklığı bacak"
    assert leak_flags(moved)["text_after_closing"]
    defence = "Reklam veren Açıklamaları: belge sunulmuştur."
    assert leak_flags(defence)["advertiser_defence"]


# ---------------------------------------------------------- advertisers

@pytest.mark.parametrize("a, b", [
    ("TURKCELL İLETİŞİM HİZMETLERİ A.Ş.", "Turkcell İletişim Hizm. A.Ş."),
    ("Yeni Mağazacılık A. Ş.", "Yeni Mağazacılık A.Ş. (A101)"),
    ("BİM Birleşik Mağazalar Anonim Şirketi", "Bim Birleşik Mağazalar A.Ş."),
    ("Unılever Sanayi ve Ticaret Türk A.Ş.", "Unilever Sanayi ve Ticaret Türk Anonim Şirketi"),
])
def test_spellings_of_one_advertiser_match(a, b):
    assert advertiser_keys(a) & advertiser_keys(b)


@pytest.mark.parametrize("a, b", [
    ("Tasfiye Halinde Majör Kozmetik Ltd. Şti.", "Tasfiye Halinde Korpus Sağlık Ltd. Şti."),
    ("https://www.instagram.com/gizemlikutu", "https://www.instagram.com/baskahesap"),
    ("Migros Ticaret A.Ş.", "Metro Grosmarket A.Ş."),
])
def test_different_advertisers_do_not_match(a, b):
    assert not advertiser_keys(a) & advertiser_keys(b)


# ---------------------------------------------------------- repair

def test_repair_splits_absorbed_fields():
    broken = case(341, 7, "Obilet A.Ş. Şikayet Edilen Reklam: obilet.com tanıtımları", ad_description="")
    broken["ad_description"] = ""
    fixed = repair(broken)
    assert fixed["respondent"] == "Obilet A.Ş." and fixed["ad_description"] == "obilet.com tanıtımları"
    no_colon = repair(dict(case(326, 8, "Be Special Ltd. Şikayet Edilen Reklam https://x.com mağazası"),
                           ad_description=""))
    assert no_colon["respondent"] == "Be Special Ltd." and no_colon["ad_description"].startswith("https://x.com")
    plural = repair(dict(case(250, 9, ""), file_no="2014/904 Şikayet Edilenler: Dent Lazer Ltd."))
    assert plural["respondent"] == "Dent Lazer Ltd." and plural["file_no"] == "2014/904"
    named = repair(case(291, 10, "", decision="x aykırı olduğuna, Buna göre, reklam veren/ticari uygulamada "
                                              "bulunan Rengarenk Pansiyon hakkında ceza verilmiştir."))
    assert named["respondent"] == "Rengarenk Pansiyon"
    assert repair(case(330, 11))["meeting_date"] == DATE_FIXES[330]


def test_pdf_meetings_need_the_original_text():
    pdf = case(340, 5, "Örnek A.Ş.", findings="Bacak sorunundan çarpıklığı tespit edilmiştir.")
    kept, dropped = select_cases([pdf], HELD)
    assert not kept and dropped["pdf_word_order"] == 1
    original = {"respondent": "Örnek A.Ş.", "findings": "Bacak çarpıklığı sorunu tespit edilmiştir.",
                "decision": pdf["decision"]}
    kept, _ = select_cases([pdf], HELD, [original])
    assert kept[0]["findings"] == "Bacak çarpıklığı sorunu tespit edilmiştir."


# ---------------------------------------------------------- selection

def test_every_exclusion_reason():
    old = [
        case(231, 1),
        case(250, 2, "Turkcell İletişim Hizm. A.Ş."),
        dict(case(250, 3), file_no=HELD[1]["file_no"]),
        case(250, 4, label="unknown"),
        case(250, 5, findings=""),
        case(250, 6, ""),
        case(250, 7, "Eski Karar A.Ş."), dict(case(260, 99, "Eski Karar A.Ş."), file_no="2012/7"),
        case(250, 8, "İkiz A.Ş."), case(250, 8, "İkiz A.Ş."),
        case(250, 9, "Kapsam A.Ş.", label="clear", decision="Tanıtım tüketicilere yönelik olmadığından."),
        case(250, 10, "Sızıntı A.Ş.", findings="Mevzuata aykırı tanıtım yapıldığı tespit edilmiştir."),
        case(250, 11, "Temiz A.Ş."),
    ]
    old[6]["file_no"] = "2012/7"
    kept, dropped = select_cases(old, HELD)
    assert dropped == {
        "meeting_out_of_range": 1, "advertiser_in_calib_or_test": 1, "file_in_calib_or_test": 1,
        "no_verdict": 1, "no_findings": 1, "no_respondent": 1, "superseded_by_later_decision": 1,
        "duplicate": 1, "procedural_clear": 1, "findings_leak": 1,
    }
    assert {c["respondent"] for c in kept} == {"Eski Karar A.Ş.", "İkiz A.Ş.", "Temiz A.Ş."}
    assert select_cases(old, HELD, drop_leaky=False)[1]["findings_leak"] == 0
    with pytest.raises(ValueError):
        select_cases(old, [case(350, 1)])


def test_under_cited_negatives_get_no_row():
    hidden = case(250, 1, "A A.Ş.", articles=("7/1",), decision="Örtülü reklam yapıldığı, aykırı olduğuna.")
    cited = case(250, 2, "B A.Ş.", articles=("22/1",), decision="Örtülü reklam yapıldığı, aykırı olduğuna.")
    rows = old_rows(select_cases([hidden, cited], HELD)[0], HELD)
    got = {(r["case_id"], r["rule"]): r["label"] for r in rows}
    assert (hidden["case_id"], "ortulu_reklam") not in got
    assert got[cited["case_id"], "ortulu_reklam"] == 1
    assert got[hidden["case_id"], "genel"] == 1 and got[hidden["case_id"], "indirim_fiyat"] == 0
    assert {r["split"] for r in rows} == {"train"} and {r["source"] for r in rows} == {"rk_bulletin_old"}


def test_cap_and_era_matching():
    old = build_examples([case(250, i, "Tek Yayıncı A.Ş.", articles=("22/1",)) for i in range(30)]
                         + [case(250, 100 + i, f"Firma{i} A.Ş.", articles=("13/1",)) for i in range(90)])
    capped = cap_per_advertiser(old, cap=10)
    assert sum(r["rule"] == "ortulu_reklam" and r["label"] == 1 for r in capped) == 10
    current = build_examples([case(350, i, f"Güncel{i} A.Ş.", articles=("22/1",) if i < 20 else ("13/1",))
                              for i in range(60)])
    extra = era_matched(capped, current, rare={"ortulu_reklam": 1})
    n = collections.Counter(r["label"] for r in extra)
    have = collections.Counter(r["label"] for r in current if r["rule"] == "ortulu_reklam")
    assert {r["rule"] for r in extra} == {"ortulu_reklam"}
    assert n[1] / (n[1] + have[1]) == pytest.approx(n[0] / (n[0] + have[0]), abs=0.02)
    assert extra == era_matched(capped, current, rare={"ortulu_reklam": 1})


def test_overlap_report_catches_held_out_advertisers():
    clean = old_rows(select_cases([case(250, 1, "Temiz A.Ş.")], HELD)[0], HELD)
    assert not any(overlap_report(clean, HELD).values())
    leaked = [dict(clean[0], respondent="MİGROS TİCARET A.Ş.")]
    assert overlap_report(leaked, HELD)["advertiser"] == 1
