"""Channel adapter (MET-29): one input shape, a short Turkish reply. No model is loaded."""

import base64
import io
import os
from datetime import date

import pytest

from uyum import serve
from uyum.channels import ChannelInput, answer, handle
from uyum.channels import questions as Q
from uyum.channels import web
from uyum.channels.base import FOOTER, format_reply, merge_slides

CANDLE_AD = "Her Şeyde %50 İndirim! Tüm mumlarda geçerli, kokulu mumlar ve tütsüler hariç."
TODAY = date(2026, 12, 1)


def rule(name, decision, title=None, **extra):
    return {"rule": name, "title": title or name, "articles": [], "decision": decision, **extra}


def result(*rules):
    decisions = {"publish": 0, "escalate": 1, "fix": 2}
    return {"decision": max((r["decision"] for r in rules), key=decisions.get), "rules": list(rules)}


# --- the reply ---------------------------------------------------------------------------------

def test_publish_reply_is_short_and_has_no_corrections():
    reply = format_reply(result(rule("sunum", "publish")))
    assert reply.decision == "publish" and reply.caption is None and reply.similar is None
    assert reply.text == f"Sonuç: Yayınlayabilirsiniz. Kontrol ettiğimiz kurallarda sorun görmedik.\n\n{FOOTER}"


def test_fix_reply_has_the_article_the_corrected_caption_the_recheck_and_the_closest_decision():
    fix = {"caption": "Mumlarda %50 indirim!\nKampanya: 5–12 Aralık", "changes": [],
           "recheck": {"decision": "publish", "passes": True, "failed": []}}
    similar = [{"line": "Benzer karar: Sebra Home İnşaat, 363. toplantı, durdurma"}]
    reply = format_reply(result(
        rule("indirim_fiyat", "fix", "Fiyat bilgisi ve indirimli satış reklamları", articles=["Madde 14/1"],
             fix=fix, similar_decisions=similar),
        rule("sunum", "publish")))
    assert reply.decision == "fix" and reply.caption == fix["caption"]
    assert reply.text.split("\n\n") == [
        "Sonuç: Düzeltme gerekiyor. Fiyat bilgisi ve indirimli satış reklamları. İlgili madde: Madde 14/1.",
        "Önerilen metin:\nMumlarda %50 indirim!\nKampanya: 5–12 Aralık\nBu metni yeniden kontrol ettik: sorun kalmadı.",
        "Benzer karar: Sebra Home İnşaat, 363. toplantı, durdurma",
        FOOTER]


def test_a_corrected_caption_that_still_fails_is_not_called_clean():
    fix = {"caption": "#reklam @marka\nx", "changes": [], "recheck": {"decision": "escalate", "passes": False}}
    text = format_reply(result(rule("ortulu_reklam", "fix", fix=fix))).text
    assert "yine de bir uzmanın bakması gerekiyor" in text and "sorun kalmadı" not in text
    fix["recheck"] = {"decision": "fix", "passes": False, "failed": ["Tarihleri yazın.", "Fiyatı yazın.", "Üçüncü."]}
    text = format_reply(result(rule("indirim_fiyat", "fix", fix=fix))).text
    assert "hâlâ sorun var. Tarihleri yazın. Fiyatı yazın." in text and "Üçüncü" not in text


def test_two_corrected_captions_are_labelled_by_rule():
    fix = {"recheck": {"decision": "publish", "passes": True}}
    text = format_reply(result(
        rule("indirim_fiyat", "fix", "İndirim", fix={**fix, "caption": "A"}),
        rule("ortulu_reklam", "fix", "Örtülü reklam", fix={**fix, "caption": "B"}))).text
    assert "Önerilen metin (İndirim):\nA" in text and "Önerilen metin (Örtülü reklam):\nB" in text


def test_fix_without_a_template_lists_what_failed():
    report = {"checks": [{"ok": False, "message": "Tarihleri yazın."}, {"ok": True, "message": "ok"},
                         {"ok": False, "message": "Fiyatı yazın."}]}
    reply = format_reply(result(rule("indirim_fiyat", "fix", discount=report), rule("ispat", "escalate", "İspat")))
    assert "- Tarihleri yazın.\n- Fiyatı yazın." in reply.text and "Önerilen metin" not in reply.text
    assert "Ayrıca şu konuda uzman görüşü gerekebilir: İspat." in reply.text


def test_escalate_reply_gives_the_reason():
    reply = format_reply(result(rule("ispat", "escalate", review_reason="İddiayı destekleyen tarihli kanıtları iletin.")))
    assert reply.decision == "escalate"
    assert reply.text.startswith("Sonuç: Bir uzmanın bakması gerekiyor.\n\nİddiayı destekleyen tarihli kanıtları iletin.")


def test_a_carousel_takes_the_most_severe_decision_per_rule():
    slide1 = result(rule("sunum", "publish"), rule("ispat", "escalate"))
    slide2 = result(rule("sunum", "fix", articles=["Madde 18"]), rule("ispat", "publish"))
    merged = merge_slides([slide1, slide2])
    assert merged["decision"] == "fix"
    by = {r["rule"]: r for r in merged["rules"]}
    assert (by["sunum"]["decision"], by["sunum"]["slide"]) == ("fix", 2)
    assert (by["ispat"]["decision"], by["ispat"]["slide"]) == ("escalate", 1)
    assert "(2. görsel)" in format_reply(merged).text
    assert merge_slides([slide1]) is slide1


# --- the input ---------------------------------------------------------------------------------

def recording_check(decision="publish"):
    calls = []

    def check(**kwargs):
        calls.append(kwargs)
        return result(rule("sunum", decision))
    return check, calls


def test_every_slide_is_checked_with_the_same_caption_and_the_channel_medium():
    check, calls = recording_check()
    handle(ChannelInput("instagram_dm", images=["a.png", "b.png"], caption="Yeni mum", brand="mumevi"), check)
    assert [c["image"] for c in calls] == ["a.png", "b.png"]
    assert all(c["text"] == "Yeni mum" and c["medium"] == "Instagram" and c["brand"] == "mumevi" for c in calls)


def test_a_caption_only_input_is_checked_once_without_an_image():
    check, calls = recording_check()
    handle(ChannelInput("web", caption="Yeni mum"), check)
    assert [c["image"] for c in calls] == [None] and calls[0]["medium"] == ""


def test_nothing_to_check_asks_for_the_ad_and_never_calls_the_check():
    check, calls = recording_check()
    reply = handle(ChannelInput("web"), check)
    assert reply.decision is None and "metnini veya görselini" in reply.text and calls == []
    assert "kapak görselini" in handle(ChannelInput("web", video="v.mp4"), check).text


def test_a_video_is_not_checked_and_the_reply_says_so():
    check, calls = recording_check()
    reply = handle(ChannelInput("instagram_dm", caption="Yeni mum", video="v.mp4", ig_post_id="123"), check)
    assert "Videonun içeriği şimdilik kontrol edilmiyor" in reply.text and len(calls) == 1


# --- discount questions ------------------------------------------------------------------------

def test_discount_questions_come_one_at_a_time_in_a_fixed_order():
    assert Q.next_question("Yeni mumlar geldi!", None) is None                    # not a discount ad
    seen, form = [], {}
    while q := Q.next_question(CANDLE_AD, form):
        seen.append(q["field"])
        answers = {"price_before": "400 TL", "discounted_price": "200", "dates": "5-12 Aralık",
                   "lowest_price_10d": "400", "excluded": "kokulu mumlar, tütsüler"}
        form = Q.apply_answer(form, q["field"], answers[q["field"]], TODAY)
    assert seen == ["price_before", "discounted_price", "dates", "lowest_price_10d", "excluded"]
    assert form["excluded"] == ["kokulu mumlar", "tütsüler"]


def test_a_post_under_a_brand_deal_gets_no_price_questions_and_is_judged_from_the_ad():
    code_post = "@ornek.saatci saatini denedim! Benim kodumla (AYSE15) sitelerinde %15 indirim var"
    check, calls = recording_check()
    reply = handle(ChannelInput("web", caption=code_post, sponsorship_confirmed=True), check)
    assert reply.question is None and reply.decision and calls[0]["discount"] is None
    half = {"price_before": 2000}                                       # answered before the deal was known
    handle(ChannelInput("web", caption=code_post, sponsorship_confirmed=True, discount=half), check)
    assert calls[1]["discount"] is None
    full = {"price_before": 2000, "discounted_price": 1700, "start_date": TODAY, "end_date": TODAY,
            "lowest_price_10d": 2000}
    handle(ChannelInput("web", caption=code_post, sponsorship_confirmed=True, discount=full), check)
    assert calls[2]["discount"] == full                                 # a complete form is still used
    for sponsored in (None, False):                                     # the seller's own discount: ask
        asked = handle(ChannelInput("web", caption=code_post, sponsorship_confirmed=sponsored), check)
        assert asked.question["field"] == "price_before"
    assert len(calls) == 3


def test_no_exclusion_question_without_a_blanket_claim_and_none_once_answered():
    form = {"price_before": 400, "discounted_price": 320, "start_date": TODAY, "end_date": TODAY,
            "lowest_price_10d": 400}
    assert Q.next_question("Mumlarda %20 indirim!", form) is None
    assert Q.next_question("Her şeyde %20 indirim!", form)["field"] == "excluded"
    assert Q.next_question("Her şeyde %20 indirim!", {**form, "excluded": []}) is None


@pytest.mark.parametrize("question, text, expected", [
    ("price_before", "400 TL", {"price_before": 400.0}),
    ("price_before", "yaklaşık 1.250,50 lira", {"price_before": 1250.5}),
    ("discounted_price", "320", {"discounted_price": 320.0}),
    ("stock_quantity", "50 adet", {"stock_quantity": 50}),
    ("dates", "5-12 Aralık", {"start_date": date(2026, 12, 5), "end_date": date(2026, 12, 12)}),
    ("dates", "28 Kasım - 5 Aralık", {"start_date": date(2026, 11, 28), "end_date": date(2026, 12, 5)}),
    ("dates", "28 Aralık - 5 Ocak", {"start_date": date(2026, 12, 28), "end_date": date(2027, 1, 5)}),
    ("dates", "05.12.2026 - 12.12.2026", {"start_date": date(2026, 12, 5), "end_date": date(2026, 12, 12)}),
    ("dates", "5/12 ile 12/12", {"start_date": date(2026, 12, 5), "end_date": date(2026, 12, 12)}),
    ("dates", "1-8 ŞUBAT 2027", {"start_date": date(2027, 2, 1), "end_date": date(2027, 2, 8)}),
    ("excluded", "yok", {"excluded": []}),
    ("excluded", "Yok.", {"excluded": []}),
    ("excluded", "kokulu mumlar ve tütsüler", {"excluded": ["kokulu mumlar", "tütsüler"]}),
])
def test_answers_are_read_into_form_fields(question, text, expected):
    assert Q.apply_answer({}, question, text, TODAY) == expected


@pytest.mark.parametrize("question, text", [("price_before", "bilmiyorum"), ("dates", "yarın"),
                                            ("dates", "5 Aralık"), ("stock_quantity", "çok")])
def test_an_unreadable_answer_is_an_error_to_ask_again(question, text):
    with pytest.raises(ValueError):
        Q.apply_answer({}, question, text, TODAY)
    inp = ChannelInput("web", caption=CANDLE_AD, discount={"price_before": 400})
    assert answer(inp, question, text, TODAY) and inp.discount == {"price_before": 400}


def make_checker(monkeypatch):
    def no_model(*args, **kwargs):
        raise AssertionError("discount checks must not call the model")
    monkeypatch.setattr(serve.M, "score", no_model)
    cfg = {"platt": [1, 0], "thresholds": {"t_publish": .1, "t_fix": .9}}
    return serve.Checker(None, None, {"rules": {"indirim_fiyat": cfg}})


def test_candle_ad_chat_from_first_message_to_the_corrected_caption(monkeypatch):
    checker = make_checker(monkeypatch)
    inp = ChannelInput("instagram_dm", caption=CANDLE_AD, rules=["indirim_fiyat"])
    asked = []
    for text in ("400 TL", "200", "5-12 Aralık", "400", "kokulu mumlar, tütsüler"):
        reply = handle(inp, checker.check)
        assert reply.decision is None and reply.question
        asked.append(reply.text)
        assert answer(inp, reply.question["field"], text, TODAY) is None
    assert asked[0] == "İndirimden önceki fiyat kaç TL?" and len(asked) == 5

    reply = handle(inp, checker.check)
    assert reply.question is None and reply.decision == "fix"
    assert reply.caption == CANDLE_AD + "\nİndirimden önceki fiyat: 400 TL · Kampanya: 5–12 Aralık"
    assert "Bu metni yeniden kontrol ettik: sorun kalmadı." in reply.text
    assert "Benzer karar: " in reply.text and "Sebra Home" in reply.similar and reply.text.endswith(FOOTER)


# --- the website channel -----------------------------------------------------------------------

def png_b64(color="white"):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def test_web_payload_becomes_the_shared_input_and_temp_files_are_removed():
    inp = web.from_payload({"caption": "Yeni mum", "images_b64": [png_b64(), "data:image/png;base64," + png_b64("red")],
                            "brand": "mumevi", "ig_post_id": "99"})
    assert inp.channel == "web" and inp.caption == "Yeni mum" and inp.brand == "mumevi" and inp.ig_post_id == "99"
    assert len(inp.images) == 2 and all(os.path.exists(p) for p in inp.images)
    paths = list(inp.images)
    inp.cleanup()
    assert not any(os.path.exists(p) for p in paths)


def test_web_rejects_bad_and_too_many_images_without_leaving_files():
    with pytest.raises(ValueError, match="invalid image"):
        web.from_payload({"images_b64": [png_b64(), "not base64!"]})
    with pytest.raises(ValueError, match="En fazla"):
        web.from_payload({"images_b64": [png_b64()] * (web.MAX_IMAGES + 1)})


def test_web_round_trip_returns_the_reply_and_the_form_for_the_next_message():
    seen = []

    def check(**kwargs):
        seen.append(kwargs["image"])
        return result(rule("sunum", "publish"))
    out = web.respond({"caption": "Yeni mum", "images_b64": [png_b64()]}, check)
    assert out["decision"] == "publish" and out["question"] is None and out["discount"] is None
    assert seen[0] and not os.path.exists(seen[0])   # the image existed during the check only

    asked = web.respond({"caption": CANDLE_AD}, check)
    assert asked["question"]["field"] == "price_before" and asked["decision"] is None
    next_ = web.respond({"caption": CANDLE_AD, "discount": asked["discount"], "answer": "400 TL"}, check,
                        reply_to="price_before")
    assert next_["question"]["field"] == "discounted_price" and next_["discount"] == {"price_before": 400.0}
    retry = web.respond({"caption": CANDLE_AD, "discount": next_["discount"], "answer": "bilmem"}, check,
                        reply_to="discounted_price")
    assert retry["question"]["field"] == "discounted_price" and retry["text"].startswith("Bir sayı yazın.")


def test_web_reply_carries_the_full_check_result():
    checked = result(rule("sunum", "escalate"))
    out = web.respond({"caption": "Yeni mumlarımız geldi"}, lambda **kwargs: checked)
    assert out["result"]["rules"] == checked["rules"]


def test_web_reply_has_no_result_while_a_discount_question_is_open():
    out = web.respond({"caption": CANDLE_AD}, lambda **kwargs: pytest.fail("checked too early"))
    assert out["question"] and out["result"] is None


def test_web_reply_hides_probabilities_cost_and_backend():
    checked = result(rule("sunum", "fix", p_violation=0.92, confidence={"band": "Düzeltilmeli", "decision": "fix",
                                                                       "p_violation": 0.92, "raw": 90},
                          fix={"caption": "x", "changes": [], "recheck": {"decision": "publish", "passes": True,
                                                                          "p_violation": 0.03}},
                          similar_decisions=[{"case_id": "a", "line": "Benzer karar: x", "score": 4.2}]))
    checked |= {"cost_usd": 0.002, "backend": "muse-ember"}
    out = web.respond({"caption": "Yeni mumlarımız geldi"}, lambda **kwargs: checked)["result"]
    shown = str(out)
    assert not any(word in shown for word in ("p_violation", "raw", "cost_usd", "backend", "score"))
    assert out["rules"][0]["confidence"]["band"] == "Düzeltilmeli" and out["rules"][0]["fix"]["recheck"]["passes"]


def test_slides_add_up_cost_and_skip_only_what_no_slide_checked():
    first = result(rule("sunum", "publish")) | {"cost_usd": 0.002, "skipped": [{"rule": "ispat", "reason": "x"}]}
    second = result(rule("ispat", "escalate")) | {"cost_usd": 0.003, "skipped": [{"rule": "genel", "reason": "y"}]}
    merged = merge_slides([first, second])
    assert merged["cost_usd"] == 0.005 and [s["rule"] for s in merged["skipped"]] == ["genel"]


def test_a_slide_with_no_applicable_rule_still_counts():
    clean = result(rule("sunum", "publish"))
    bare = {"decision": "escalate", "rules": []}
    assert merge_slides([clean, bare])["decision"] == "escalate"
