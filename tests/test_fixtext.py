"""Corrected captions from templates (MET-20). No model is loaded."""

import time
from datetime import date

import pytest

from uyum import discount as D
from uyum import fixtext as F
from uyum import serve

CANDLE_AD = "Her Şeyde %50 İndirim! Tüm mumlarda geçerli, kokulu mumlar ve tütsüler hariç."
NO_EXCLUSION = "Her Şeyde %50 İndirim! Tüm mumlarda geçerli."
FORM = {"price_before": 400, "lowest_price_10d": 400, "discounted_price": 200,
        "start_date": "2026-12-05", "end_date": "2026-12-12", "channel": "Instagram",
        "excluded": ["kokulu mumlar", "tütsüler"]}


def test_date_ranges_and_prices_are_written_the_way_the_checks_read_them():
    assert F._date_range(date(2026, 12, 5), date(2026, 12, 12)) == "5–12 Aralık"
    assert F._date_range(date(2026, 11, 28), date(2026, 12, 5)) == "28 Kasım – 5 Aralık"
    assert F._date_range(date(2026, 12, 28), date(2027, 1, 5)) == "28 Aralık 2026 – 5 Ocak 2027"
    assert [F._price(x) for x in (400, 1250.5, 1250)] == ["400", "1.250,50", "1.250"]
    assert D.money("1.250,50 TL") == [1250.5]
    assert F._capitalize("kokulu mumlar") == "Kokulu mumlar" and F._capitalize("ışık") == "Işık"
    assert F._capitalize("iç mekan") == "İç mekan"


def test_candle_demo_ad_gets_the_template_line_and_passes_the_recheck():
    assert D.check(NO_EXCLUSION + " Kokulu mumlar ve tütsüler hariç.", FORM)["decision"] == "fix"
    fix = F.discount_fix(CANDLE_AD, FORM)
    assert fix["caption"] == CANDLE_AD + "\nİndirimden önceki fiyat: 400 TL · Kampanya: 5–12 Aralık"
    assert fix["recheck"] == {"decision": "publish", "passes": True, "failed": []}
    assert fix["changes"] == ["İndirimden önceki fiyat eklendi.", "Kampanya tarihleri eklendi."]


def test_an_up_to_claim_is_lowered_to_the_real_top_rate():
    fix = F.discount_fix("Mumlarda %70'e varan indirim! 400 TL yerine 200 TL, 5-12 Aralık.",
                         dict(FORM, excluded=[]))
    assert fix["caption"].startswith("Mumlarda %50'e varan indirim!") and fix["recheck"]["passes"]


def test_each_missing_piece_is_added_once_and_only_what_is_missing():
    fix = F.discount_fix(NO_EXCLUSION, FORM)
    assert fix["caption"].endswith("İndirimden önceki fiyat: 400 TL · Kampanya: 5–12 Aralık · "
                                   "Kokulu mumlar, tütsüler hariç")
    assert fix["recheck"]["passes"]
    complete = "Her şeyde %50 indirim! 400 TL yerine 200 TL. 5-12 Aralık. Kokulu mumlar hariç."
    assert D.check(complete, FORM)["decision"] == "publish"
    assert F.discount_fix(complete, FORM) is None   # nothing to fix: publish has no fix


def test_stock_quantity_is_added_for_limited_stock():
    form = dict(FORM, limited_stock=True, stock_quantity=50, excluded=[])
    fix = F.discount_fix("Her Şeyde %50 İndirim! Stoklarla sınırlı.", form)
    assert "Stok: 50 adet" in fix["caption"] and fix["recheck"]["passes"]


def test_an_overstated_percent_is_lowered_never_raised():
    form = dict(FORM, discounted_price=320, excluded=[])   # a real 20% discount
    fix = F.discount_fix("Tüm mumlarda %50 indirim! 400 TL yerine 320 TL, 5-12 Aralık.", form)
    assert fix["caption"].startswith("Tüm mumlarda %20 indirim!")
    assert "%50" not in fix["caption"] and fix["recheck"]["passes"]
    assert fix["changes"] == ["İndirim oranı gerçek indirime göre %20 olarak düzeltildi."]
    # a smaller claim is left alone
    low = F.discount_fix("Tüm mumlarda %10 indirim! 400 TL yerine 320 TL, 5-12 Aralık.", form)
    assert low is None


def test_the_price_before_is_the_lowest_of_the_last_ten_days():
    form = dict(FORM, price_before=500, lowest_price_10d=400, discounted_price=320, excluded=[])
    fix = F.discount_fix("Mumlarda indirim! 500 TL yerine 320 TL, 5-12 Aralık.", form)
    assert "İndirimden önceki fiyat: 400 TL" in fix["caption"]
    assert fix["changes"][0].startswith("İndirim öncesi fiyat 500 TL yerine son 10 günün en düşük fiyatı olan 400 TL")
    assert fix["recheck"]["passes"]


def test_no_caption_when_the_form_is_incomplete_or_the_seller_must_decide():
    assert F.discount_fix(CANDLE_AD, {"excluded": ["kokulu mumlar"]}) is None            # fields missing
    assert F.discount_fix("Yeni mumlar geldi!", {}) is None                              # not a discount ad
    backwards = dict(FORM, start_date="2026-12-12", end_date="2026-12-05")
    assert F.discount_fix(CANDLE_AD, backwards) is None                                   # dates reversed


@pytest.mark.parametrize("text", ["%1" + " " * 9000 + "a", "9" * 10_000, "1 " * 5000])
def test_no_caption_can_stall_the_discount_fix(text):
    """`discount_fix` runs `_PERCENT` on the caption as written, so long runs stretched it to seconds."""
    started = time.perf_counter()
    F.discount_fix(text, FORM)
    assert time.perf_counter() - started < 0.5


def test_disclosure_tag_goes_first():
    fix = F.disclosure_fix("Yeni sezon mumlarım yayında!", "mumevi")
    assert fix["caption"] == "#reklam @mumevi\nYeni sezon mumlarım yayında!"
    assert F.disclosure_fix("Yeni mum", "@mumevi")["caption"].startswith("#reklam @mumevi\n")
    assert F.disclosure_fix("Yeni mum")["caption"].startswith("#reklam @markaadı\n")
    assert F.disclosure_fix("")["caption"] == "#reklam @markaadı"
    assert F.disclosure_fix("#reklam @mumevi Yeni mum", "mumevi") is None   # already disclosed
    assert F.disclosure_fix("Yeni mum @mumevi'den", "mumevi")["caption"] == "#reklam\nYeni mum @mumevi'den"
    assert F.disclosure_fix("@mumevi.shop", "mumevi")["caption"].startswith("#reklam @mumevi\n")


def make_checker(monkeypatch, margins):
    """A Checker whose model returns the given margins in turn."""
    calls = []

    def fake_score(model, processor, examples, **kwargs):
        calls.append(examples)
        return [margins.pop(0) for _ in examples]
    monkeypatch.setattr(serve.M, "score", fake_score)
    cfg = {"platt": [1, 0], "thresholds": {"t_publish": .1, "t_fix": .9}}
    return serve.Checker(None, None, {"rules": {"indirim_fiyat": cfg, "ortulu_reklam": cfg}}), calls


def test_check_adds_a_rechecked_caption_to_a_discount_fix_without_the_model(monkeypatch):
    checker, calls = make_checker(monkeypatch, [])
    out = checker.check(CANDLE_AD, rules=["indirim_fiyat"], discount=FORM)
    rule = out["rules"][0]
    assert rule["decision"] == "fix"
    assert rule["fix"]["caption"].endswith("Kampanya: 5–12 Aralık")
    assert rule["fix"]["recheck"]["passes"] is True
    assert calls == []   # the Article 14 checks never call the model


def test_check_rescores_the_disclosure_caption_with_the_model(monkeypatch):
    checker, calls = make_checker(monkeypatch, [5.0, -5.0])   # violation, then publish after the fix
    out = checker.check("Yeni sezon mumlarım yayında!", rules=["ortulu_reklam"],
                        evidence={"ortulu_reklam": "Marka ürünü gönderdi."}, sponsorship_confirmed=True,
                        brand="mumevi")
    rule = out["rules"][0]
    assert rule["decision"] == "fix"
    assert rule["fix"]["caption"] == "#reklam @mumevi\nYeni sezon mumlarım yayında!"
    assert rule["fix"]["recheck"]["decision"] == "publish" and rule["fix"]["recheck"]["passes"]
    assert [ex[0]["ad_text"] for ex in calls] == ["Yeni sezon mumlarım yayında!", rule["fix"]["caption"]]


def test_a_disclosure_caption_that_still_fails_says_so(monkeypatch):
    checker, _ = make_checker(monkeypatch, [5.0, 0.0])   # second score lands between the thresholds
    out = checker.check("Yeni mum", rules=["ortulu_reklam"], evidence={"ortulu_reklam": "x"},
                        sponsorship_confirmed=True)
    assert out["rules"][0]["fix"]["recheck"]["decision"] == "escalate"
    assert out["rules"][0]["fix"]["recheck"]["passes"] is False


def test_publish_and_escalate_get_no_fix(monkeypatch):
    checker, _ = make_checker(monkeypatch, [-5.0])
    out = checker.check("Yeni mum", rules=["ortulu_reklam"], evidence={"ortulu_reklam": "x"},
                        sponsorship_confirmed=True)
    assert out["rules"][0]["decision"] == "publish" and "fix" not in out["rules"][0]
    escalated = checker.check("Yeni mum", rules=["ortulu_reklam"])   # no sponsorship context
    assert escalated["rules"][0]["decision"] == "escalate" and "fix" not in escalated["rules"][0]


def test_an_incomplete_form_gives_a_fix_verdict_without_a_caption(monkeypatch):
    checker, _ = make_checker(monkeypatch, [])
    out = checker.check(CANDLE_AD, rules=["indirim_fiyat"], discount={"excluded": ["kokulu mumlar"]})
    rule = out["rules"][0]
    assert rule["decision"] == "fix" and "fix" not in rule
    assert rule["discount"]["missing"]


@pytest.mark.parametrize("brand", ["", "  "])
def test_blank_brand_falls_back_to_the_placeholder(brand):
    assert F.disclosure_fix("x", brand)["caption"].startswith("#reklam @markaadı")
