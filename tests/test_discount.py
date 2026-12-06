"""Article 14 discount checks (MET-19). No model is loaded."""

import time

import pytest

from uyum import discount as D
from uyum.channels import questions as Q

GOOD_TEXT = ("Tüm soya mumlarında %20 indirim! 400 TL yerine 320 TL. "
             "Kampanya 1-15 Aralık 2026 tarihleri arasında geçerlidir.")
GOOD_FORM = {"price_before": 400, "lowest_price_10d": 400, "discounted_price": 320,
             "start_date": "2026-12-01", "end_date": "2026-12-15", "channel": "Instagram"}


def failed(report):
    return {c["id"] for c in report["checks"] if c["ok"] is False}


def test_parsers():
    assert D.money("1.250,50 TL yerine ₺99, sonra 12.50 TL") == [1250.5, 99, 12.5]
    assert D.percents("%100 soya mum, %20 indirim, yüzde 30") == [20, 30]
    assert D.up_to_claims("%70'e varan indirim, %50’ye kadar") == [70, 50]
    assert D.date_mentions("1-15 Aralık 2026") == 2
    assert D.date_mentions("01.12.2026 - 15.12.2026") == 2
    assert D.date_mentions("15 Aralık'a kadar") == 1
    assert D.date_mentions("Sadece 12.05 TL, 1.250 TL") == 0


def test_compliant_candle_ad_publishes():
    report = D.check(GOOD_TEXT, GOOD_FORM)
    assert report["decision"] == "publish"
    assert not report["missing"] and not failed(report)
    assert {c["id"] for c in report["checks"]} >= {"price_before_stated", "dates_stated",
                                                    "reference_price", "percent_not_overstated"}


def test_sebra_home_blanket_claim_with_hidden_exclusions():
    # Meeting 363: "Her Şeyde %50 İndirim", scented candles and incense excluded, no dates.
    report = D.check("Her Şeyde %50 İndirim", {"excluded": ["kokulu mumlar", "tütsüler"]})
    assert report["decision"] == "fix"
    assert failed(report) == {"price_before_stated", "dates_stated", "exclusions_disclosed"}
    assert {"price_before", "start_date", "end_date", "lowest_price_10d"} <= set(report["missing"])
    message = next(c["message"] for c in report["checks"] if c["id"] == "exclusions_disclosed")
    assert "kokulu mumlar" in message


def test_blanket_claim_passes_when_exclusions_are_stated():
    text = "Her şeyde %20 indirim (kokulu mumlar hariç)! 400 TL yerine 320 TL. 1-15 Aralık 2026."
    report = D.check(text, {**GOOD_FORM, "excluded": ["kokulu mumlar"]})
    assert report["decision"] == "publish"


def test_reference_price_above_ten_day_low():
    report = D.check(GOOD_TEXT.replace("400 TL", "500 TL"),
                     {**GOOD_FORM, "price_before": 500, "lowest_price_10d": 400, "discounted_price": 320})
    assert failed(report) == {"reference_price"}
    item = next(c for c in report["checks"] if c["id"] == "reference_price")
    assert item["article"] == "14/3" and "400 TL" in item["message"] and "Instagram" in item["message"]


def test_overstated_percent():
    text = "%50 indirim! 400 TL yerine 240 TL. 1-15 Aralık 2026."
    report = D.check(text, {**GOOD_FORM, "discounted_price": 240})
    assert failed(report) == {"percent_not_overstated"}


def test_up_to_claim_needs_the_real_rate():
    report = D.check("Tüm ürünlerde %70'e varan indirim!", {})
    assert "up_to_supported" in failed(report)
    assert "discounted_price" in report["missing"]
    text = "Mumlarda %70'e varan indirim! 400 TL yerine 200 TL. 1-15 Aralık 2026."
    report = D.check(text, {**GOOD_FORM, "discounted_price": 200})
    assert failed(report) == {"percent_not_overstated"}  # 50% real, 70% promised


def test_limited_stock_needs_quantity():
    form = {**GOOD_FORM, "limited_stock": True, "stock_quantity": 50}
    report = D.check(GOOD_TEXT + " Stoklarla sınırlıdır.", form)
    assert failed(report) == {"stock_quantity_stated"}
    assert D.check(GOOD_TEXT + " Stoklarla sınırlı, 50 adet.", form)["decision"] == "publish"
    # The ad says stock is limited even though the form does not.
    report = D.check(GOOD_TEXT + " Son 3 gün, stoklarla sınırlı!", GOOD_FORM)
    assert failed(report) == {"stock_quantity_stated"}


def test_single_date_and_reversed_dates():
    report = D.check("%20 indirim! 400 TL yerine 320 TL. 15 Aralık'a kadar.", GOOD_FORM)
    assert failed(report) == {"dates_stated"}
    assert "yalnızca bir tarih" in report["checks"][1]["message"]
    report = D.check(GOOD_TEXT, {**GOOD_FORM, "start_date": "2026-12-15", "end_date": "2026-12-01"})
    assert "dates_order" in failed(report)


def test_perishable_goods_need_no_ten_day_price():
    form = {k: v for k, v in GOOD_FORM.items() if k != "lowest_price_10d"}
    assert D.check(GOOD_TEXT, form)["missing"] == ["lowest_price_10d"]
    assert D.check(GOOD_TEXT, {**form, "perishable_or_service": True})["decision"] == "publish"


def test_not_a_discount_ad():
    report = D.check("Yeni koleksiyon: %100 soya mumları, 320 TL.", {})
    assert report == {"applies": False, "decision": "publish", "checks": [], "missing": [],
                      "note": report["note"]}


def test_unknown_form_field():
    with pytest.raises(ValueError):
        D.check(GOOD_TEXT, {"price": 400})


def test_endpoint_routes_discount_ads_without_the_model(monkeypatch):
    from fastapi.testclient import TestClient
    from uyum import serve

    calls = []

    def score(model, processor, examples, **kwargs):
        calls.extend(examples)
        return [0.]
    monkeypatch.setattr(serve.M, "score", score)
    cfg = {"platt": [1, 0], "thresholds": {"t_publish": .1, "t_fix": .9}}
    checker = serve.Checker(None, None, {"rules": {"indirim_fiyat": cfg}})
    client = TestClient(serve.make_app(checker))
    req = lambda body: client.post("/check", json={"rules": ["indirim_fiyat"], **body})

    body = req({"text": GOOD_TEXT, "discount": GOOD_FORM}).json()
    assert body["decision"] == "publish"
    assert body["rules"][0]["discount"]["applies"] is True and body["rules"][0]["articles"] == []

    body = req({"text": "Her Şeyde %50 İndirim", "discount": {"excluded": ["tütsüler"]}}).json()
    assert body["decision"] == "fix"
    assert body["rules"][0]["articles"] == ["Madde 14/1", "Madde 14/2"]

    assert not calls  # with a form, the checks decide
    assert req({"text": GOOD_TEXT}).json()["rules"][0]["p_violation"] == 0.5  # no form: the model judges
    assert [c["rule"] for c in calls] == ["indirim_fiyat"]
    assert req({"text": "", "discount": GOOD_FORM}).json()["rules"][0]["review_reason"]
    assert req({"text": GOOD_TEXT, "discount": {"price": 1}}).status_code == 422
    assert req({"text": GOOD_TEXT, "discount": {"start_date": "1 Aralık"}}).status_code == 422


@pytest.mark.parametrize("text", ["9" * 10_000, "1" + " " * 9000 + "x", "%1" + " " * 9000 + "a",
                                  "1 " * 5000, "%5" + " " * 9990 + "x", "yüzde" + "\n" * 9990 + "x",
                                  "1" + ".000" * 2500, "1 tl " * 2000])
def test_no_caption_can_stall_the_process(text):
    """Python's regex engine holds every other thread while it backtracks."""
    started = time.perf_counter()
    D.check(text, GOOD_FORM)
    D.money(text)
    D.percents(text)
    D.up_to_claims(text)
    D.date_mentions(text)
    assert time.perf_counter() - started < 0.5


@pytest.mark.parametrize("text", ["Kargo bedava, kapıda ödeme!", "%100 bitkisel çay", "%100 saf zeytinyağı"])
def test_free_shipping_and_what_a_product_is_made_of_ask_no_discount_questions(text):
    assert Q.next_question(text, None) is None
