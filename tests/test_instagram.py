import hashlib
import hmac
import io
import json
import time

import httpx
import pytest
from PIL import Image

from uyum import instagram as ig
from uyum.channels import voice
from uyum.instagram_checks import InstagramChecks
from uyum.instagram_media import Inspector

SECRET = "app-secret"


def sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def delivery(*messaging) -> dict:
    return {"object": "instagram", "entry": [{"id": "BOT", "time": 1, "messaging": list(messaging)}]}


def msg(mid: str, **message) -> dict:
    return {"sender": {"id": "USER"}, "recipient": {"id": "BOT"}, "timestamp": 1, "message": {"mid": mid, **message}}


def test_signature_accepts_either_secret_and_rejects_tampering():
    body = b'{"a":1}'
    assert ig.verify_signature(body, sign(body), [SECRET])
    assert ig.verify_signature(body, sign(body, "other"), [SECRET, "other"])
    assert not ig.verify_signature(b'{"a":2}', sign(body), [SECRET])
    assert not ig.verify_signature(body, None, [SECRET])
    assert not ig.verify_signature(body, sign(body), ["", "wrong"])


def test_parse_shared_post_draft_echo_and_postback():
    payload = delivery(
        msg("m1", attachments=[{"type": "ig_post", "payload": {
            "url": "https://cdn/x.jpg", "title": "Her Şeyde %50 İndirim!", "ig_post_media_id": "123"}}]),
        msg("m2", text="taslak metni", attachments=[{"type": "image", "payload": {"url": "https://cdn/y.jpg"}}]),
        msg("m3", text="bot reply", is_echo=True),
        {"sender": {"id": "USER"}, "recipient": {"id": "BOT"}, "timestamp": 2,
         "postback": {"mid": "p1", "title": "Gönderimi kontrol et", "payload": "START_CHECK"}},
        {"sender": {"id": "USER"}, "recipient": {"id": "BOT"}, "timestamp": 3, "read": {"mid": "m3"}},
    )
    post, draft, echo, button, read = ig.parse_events(payload)
    assert post.attachments[0].type == "ig_post" and post.attachments[0].title.startswith("Her Şeyde")
    assert post.attachments[0].media_id == "123" and post.from_user
    assert draft.text == "taslak metni" and draft.attachments[0].url == "https://cdn/y.jpg"
    assert echo.is_echo and not echo.from_user
    assert button.kind == "postback" and button.postback == "START_CHECK" and button.from_user
    assert read.kind == "read" and not read.from_user
    assert ig.parse_events({"object": "page", "entry": []}) == []


def test_split_text_respects_bytes_and_word_breaks():
    text = ("Kampanya tarihleri ve indirimden önceki fiyat eksik. " * 60).strip()
    parts = ig.split_text(text)
    assert len(parts) > 1
    assert all(len(p.encode("utf-8")) <= ig.MAX_TEXT_BYTES for p in parts)
    assert " ".join(parts) == text
    assert ig.split_text("kısa") == ["kısa"]
    # One long word of two-byte letters still splits without breaking a character.
    long_word = "ş" * 1500
    assert all(len(p.encode("utf-8")) <= ig.MAX_TEXT_BYTES for p in ig.split_text(long_word))
    assert "".join(ig.split_text(long_word)) == long_word


@pytest.fixture
def client_and_events():
    from fastapi.testclient import TestClient

    events = []
    app = ig.make_webhook_app("verify-me", [SECRET], events.append)
    return TestClient(app), events


def test_verification_handshake(client_and_events):
    client, _ = client_and_events
    ok = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me",
                                        "hub.challenge": "1158201444"})
    assert ok.status_code == 200 and ok.text == "1158201444"
    bad = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope",
                                         "hub.challenge": "1"})
    assert bad.status_code == 403


def test_delivery_needs_signature_and_is_deduplicated(client_and_events):
    client, events = client_and_events
    body = json.dumps(delivery(msg("m1", text="merhaba"))).encode()
    assert client.post("/webhook", content=body, headers={"x-hub-signature-256": sign(body, "x")}).status_code == 401
    assert events == []
    for _ in range(2):   # Meta retries: the second delivery of the same mid is dropped
        r = client.post("/webhook", content=body, headers={"x-hub-signature-256": sign(body),
                                                           "content-type": "application/json"})
        assert r.status_code == 200
    assert [e.mid for e in events] == ["m1"]


def test_app_refuses_missing_config():
    with pytest.raises(ValueError):
        ig.make_webhook_app("", [SECRET], print)
    with pytest.raises(ValueError):
        ig.make_webhook_app("token", ["", ""], print)


def step(action="cevapla", message="", caption=False, evidence=None, discount=None):
    return {"eylem": action, "mesaj": message, "aciklama_mi": caption, "kanit": evidence, "indirim": discount}


def synthetic_inspector():
    def read(messages, **kwargs):
        count = sum(p["type"] == "image_url" for p in messages[1]["content"])
        return {"text": json.dumps({"inspected": list(range(1, count + 1)), "observations": [], "gaps": []})}
    return Inspector(call=read)


class Bot:
    """InstagramChecks with a scripted stand-in for Ember and a mock `/check`."""

    def __init__(self, steps, result=None, status=200):
        image = io.BytesIO()
        Image.new("RGB", (16, 16), "white").save(image, format="JPEG")
        self.steps, self.seen, self.checks = list(steps), [], []

        def score(request):
            self.checks.append(json.loads(request.content))
            return httpx.Response(status, json=result or {"decision": "publish", "rules": []})

        self.checker = httpx.Client(base_url="http://checker.test/", transport=httpx.MockTransport(score))
        self.media = httpx.Client(transport=httpx.MockTransport(
            lambda _: httpx.Response(200, content=image.getvalue())))
        self.handler = InstagramChecks(self.checker, self.media, ember=self.ember, quiet=0, inspector=synthetic_inspector())

    def ember(self, message, attachments, history, check, state):
        self.seen.append({"message": message, "check": check, "state": state, "history": history})
        return self.steps.pop(0)

    def say(self, text="", *attachments, at=1):
        return self.handler.reply(ig.Event("seller", "bot", at, text=text, attachments=list(attachments))).text


def photo(name="a"):
    return ig.Attachment("image", f"https://lookaside.fbsbx.com/{name}")


def test_ember_answers_without_a_check():
    bot = Bot([step(message="Gönderini yolla.")])
    assert bot.say("merhaba") == "Gönderini yolla." and not bot.checks


def test_ember_asks_for_a_check_and_words_the_findings_through_a_signed_webhook():
    from fastapi.testclient import TestClient

    bot = Bot([step("kontrol_et", caption=True), step(message="Sonuç")],
              {"decision": "fix", "rules": [{"rule": "indirim_fiyat", "decision": "fix", "articles": ["Madde 14/1"],
                                             "reason": "Tarih yok", "p_violation": 0.9}]})
    replies = []
    client = TestClient(ig.make_webhook_app("verify", [SECRET], lambda ev: replies.append(bot.handler.reply(ev))))
    body = json.dumps(delivery(msg("one", text="%50 indirim", attachments=[
        {"type": "image", "payload": {"url": "https://lookaside.fbsbx.com/a"}}]))).encode()
    assert client.post("/webhook", content=body, headers={"x-hub-signature-256": sign(body)}).status_code == 200
    assert replies[-1].bubbles == ["Sonuç\n" + voice.DISCLAIMER]
    assert bot.checks[0]["text"] == "%50 indirim" and bot.checks[0]["instagram_post"]["parts"][1]["type"] == "image_url"
    found = bot.seen[1]["check"]
    assert found["bulgular"][0]["maddeler"] == ["Madde 14/1 – İndirimli satış reklamları"]
    assert "0.9" not in json.dumps(found)


def test_answers_and_discount_facts_go_back_to_the_checker():
    bot = Bot([step("kontrol_et"), step(message="Rapor var mı?"),
               step("kontrol_et", evidence={"kural": "ispat", "metin": "Raporumuz var"},
                    discount={"price_before": "400", "start_date": "yarın", "oops": 1}),
               step(message="Tamam")])
    bot.say("En kalıcı koku", photo())
    assert bot.say("Raporumuz var").startswith("Tamam")
    assert bot.checks[1]["evidence"] == {"ispat": "Raporumuz var"}
    assert bot.checks[1]["discount"] == {"price_before": 400.0}
    assert bot.seen[2]["history"][-1] == ("bot", "Rapor var mı?\n" + voice.DISCLAIMER)


def test_chat_after_a_share_keeps_the_ad():
    bot = Bot([step("kontrol_et"), step(message="Sonuç"), step(message="Rica ederim")])
    bot.say("", ig.Attachment("ig_post", "https://lookaside.fbsbx.com/p", "Yeni mumlar"))
    assert bot.say("teşekkürler") == "Rica ederim"
    assert bot.handler.chats[("bot", "seller")].caption == "Yeni mumlar" and len(bot.checks) == 1
    assert bot.seen[1]["check"]["okunamayan"]


def test_new_media_after_a_check_is_a_new_ad():
    bot = Bot([step("kontrol_et"), step(message="x"), step(message="y")])
    bot.say("Eski reklam", photo("a"))
    bot.say("", photo("b"), at=600_000)                        # sent long after the checked ad
    chat = bot.handler.chats[("bot", "seller")]
    assert chat.caption == "" and [a.url[-1] for a in chat.attachments] == ["b"]


def test_media_redirect_cannot_leave_metas_cdn(tmp_path):
    from uyum.instagram_checks import MediaUnavailable, download

    requests = []

    def redirect(request):
        requests.append(request.url.host)
        return httpx.Response(302, headers={"location": "http://127.0.0.1/health"})

    with httpx.Client(transport=httpx.MockTransport(redirect)) as media:
        with pytest.raises(MediaUnavailable):
            download(media, "https://lookaside.fbsbx.com/attachment", tmp_path / "image", 100)
    assert requests == ["lookaside.fbsbx.com"]


def test_failures_get_the_one_fallback_line():
    down = Bot([step("kontrol_et")], status=503)
    assert down.say("x", photo()) == voice.FALLBACK
    broken = Bot([step(message=voice.FALLBACK) | {"error": "HTTP 500"}])
    assert voice.DISCLAIMER in broken.say("x", photo()) and len(broken.checks) == 1


def test_a_burst_is_answered_once_with_every_photo_and_the_caption():
    from concurrent.futures import ThreadPoolExecutor

    bot = Bot([step("kontrol_et", caption=True), step(message="Sonuç")])
    bot.handler.quiet = 0.4
    events = [ig.Event("seller", "bot", n, attachments=[photo(str(n))]) for n in (1, 2, 3)]
    events.append(ig.Event("seller", "bot", 4, text="Yeni mumlar"))
    with ThreadPoolExecutor(4) as pool:
        futures = []
        for event in (events[3], events[0], events[1], events[2]):   # delivered out of order
            futures.append(pool.submit(bot.handler.reply, event))
            time.sleep(0.05)
        replies = [f.result() for f in futures]
    assert [r.text for r in replies if r] == ["Sonuç\n" + voice.DISCLAIMER] and len(bot.checks) == 1
    assert len(bot.checks[0]["instagram_post"]["record"]["coverage"]) == 3
    assert all(c["text"] == "Yeni mumlar" for c in bot.checks)
    assert [a.url[-1] for a in bot.handler.chats[("bot", "seller")].attachments] == ["1", "2", "3"]


def test_a_late_photo_joins_the_checked_ad():
    bot = Bot([step("kontrol_et", caption=True), step(message="x"), step("kontrol_et"), step(message="y")])
    bot.say("Yeni mumlar", photo("a"))
    bot.say("", photo("b"))
    chat = bot.handler.chats[("bot", "seller")]
    assert chat.caption == "Yeni mumlar" and [a.url[-1] for a in chat.attachments] == ["a", "b"]


def test_the_worst_image_wins_and_says_which_it_is():
    from uyum.instagram_checks import findings

    def result(decision, where, **extra):
        return {"decision": decision, "yer": where,
                "rules": [{"rule": "indirim_fiyat", "decision": decision, **extra}]}

    found = findings([result("escalate", "Görsel 1"), result("fix", "Görsel 2", articles=["Madde 14/1"])], "x", {}, [])
    [item] = found["bulgular"]
    assert item["yer"] == "Görsel 2" and item["bant"] == found["bant"] == "Düzeltilmeli" and item["maddeler"]


def test_the_unverified_price_note_reaches_the_seller_above_the_disclaimer():
    from uyum.discount import UNVERIFIED_PRICE

    bot = Bot([step("kontrol_et"), step(message=f"Belirgin bir sorun göremedim.\n{voice.DISCLAIMER}")],
              {"decision": "publish", "rules": [{"decision": "publish", "note": UNVERIFIED_PRICE}]})
    assert bot.say("Bu hafta %50 indirim", photo()) == (
        f"Belirgin bir sorun göremedim.\nBu kanaldaki son 10 günün en düşük fiyatı doğrulanmadı.\n{voice.DISCLAIMER}")


def test_files_over_the_limits_are_left_out_and_said_so():
    from uyum.instagram_checks import MAX_ATTACHMENTS, TOO_MANY

    bot = Bot([step(), step(message="Sonuç")] * 3)
    reply = bot.say("x", *[photo(str(n)) for n in range(MAX_ATTACHMENTS + 1)])
    assert TOO_MANY in reply
    assert len(bot.checks[0]["instagram_post"]["record"]["coverage"]) == MAX_ATTACHMENTS
    shares = [ig.Attachment("ig_post", f"https://lookaside.fbsbx.com/s{n}", f"t{n}") for n in range(2)]
    bot.say("", *shares)
    assert [p["text"] for p in bot.checks[1:]] == ["t0", "t1"]


def test_a_seller_and_a_day_have_limits():
    from uyum.budget import Budget
    from uyum.instagram_checks import LIMIT_REPLY, OVER_LIMIT

    bot = Bot([step("kontrol_et", caption=True), step(message="Sonuç")])
    bot.handler.budget = Budget(turns=1, checks=1)
    reply = bot.say("x", photo("a"), photo("b"))
    assert voice.DISCLAIMER in reply and len(bot.checks) == 1
    assert bot.say("selam") == LIMIT_REPLY
    spent = Budget(usd=0.01)
    spent.spend(0.02)
    assert not spent.take("turn", "anyone")


@pytest.mark.parametrize("second", [step("kontrol_et"), step(message=voice.FALLBACK) | {"error": "HTTP 500"}])
def test_a_paid_check_is_shown_even_if_ember_cannot_word_it(second):
    bot = Bot([step("kontrol_et"), second],
              {"decision": "fix", "rules": [{"rule": "ispat", "decision": "fix", "reason": "Dayanak yok"}]})
    text = bot.say("En iyi mum", photo())
    assert "Düzeltilmeli" in text and "Dayanak yok" in text and text.endswith(voice.DISCLAIMER)


def test_writer_cannot_turn_its_own_finding_into_a_seller_declaration():
    bot = Bot([step("kontrol_et"), step(message="Sonuç", discount={"price_before": 400})])
    bot.say("%50 indirim", photo())
    assert bot.seen[1]["history"] == [] and bot.handler.chats[("bot", "seller")].discount == {}


@pytest.mark.parametrize("broken", [KeyError("OPENROUTER_KEY_FILE"), ValueError("not JSON")])
def test_any_ember_failure_gets_the_fallback(monkeypatch, broken):
    def fail(*args, **kwargs):
        raise broken

    monkeypatch.setattr(voice.llm, "chat", fail)
    assert voice.reply("selam")["mesaj"] == voice.FALLBACK
    bot = Bot([])
    bot.handler.ember = fail
    assert bot.say("selam") == voice.FALLBACK


def test_events_of_one_delivery_are_answered_together():
    from fastapi.testclient import TestClient

    bot = Bot([step("kontrol_et", caption=True), step(message="Sonuç")])
    replies = []
    client = TestClient(ig.make_webhook_app("verify", [SECRET], lambda ev: replies.append(bot.handler.reply(ev)),
                                            on_receive=bot.handler.add))
    body = json.dumps(delivery(
        msg("one", attachments=[{"type": "image", "payload": {"url": "https://lookaside.fbsbx.com/a"}}]),
        msg("two", text="Yeni mumlar"))).encode()
    client.post("/webhook", content=body, headers={"x-hub-signature-256": sign(body)})
    assert [r.text for r in replies if r] == ["Sonuç\n" + voice.DISCLAIMER] and bot.checks[0]["text"] == "Yeni mumlar"


def test_one_failed_image_keeps_the_others_and_is_never_clean():
    bot = Bot([step("kontrol_et"), step(message="Belirgin bir sorun göremedim.")])
    original = bot.handler.media.get("https://lookaside.fbsbx.com/a").content
    bot.handler.media = httpx.Client(transport=httpx.MockTransport(
        lambda req: httpx.Response(403) if req.url.path == "/b" else httpx.Response(200, content=original)))
    reply = bot.say("x", photo("a"), photo("b"), photo("c"))
    assert len(bot.checks) == 1 and "2. dosya okunamadı." in reply
    assert bot.seen[1]["check"]["bant"] == "Kontrol edilmeli"
    assert "Belirgin bir sorun göremedim" not in reply


def test_nothing_checked_over_the_limit_costs_no_second_call():
    from uyum.budget import Budget
    from uyum.instagram_checks import OVER_LIMIT

    bot = Bot([step("kontrol_et")])
    bot.handler.budget = Budget(checks=0)
    assert bot.say("x", photo()) == OVER_LIMIT
    assert len(bot.seen) == 1 and not bot.handler.chats[("bot", "seller")].checked


def test_a_broken_answer_is_not_paid_for_twice(monkeypatch):
    import urllib.request

    from uyum.rag import llm

    calls = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: calls.append(1) or io.BytesIO(b"<html>"))
    assert "error" in llm.chat([{"role": "user", "content": "x"}], key="k") and len(calls) == 1


@pytest.mark.parametrize("first", [
    photo("old"), ig.Attachment("ig_post", "https://lookaside.fbsbx.com/old", "Eski reklam")])
def test_a_later_draft_never_takes_the_previous_ads_caption(first):
    bot = Bot([step("kontrol_et"), step(message="x"), step(message="Rica ederim"), step("kontrol_et"),
               step(message="y")])
    bot.say("" if first.title else "Eski reklam", first, at=1_000)
    bot.say("teşekkürler", at=40_000)                           # chatting does not keep the old ad open
    bot.say("", photo("new"), at=45_000)
    chat = bot.handler.chats[("bot", "seller")]
    assert chat.caption == "" and [a.url[-3:] for a in chat.attachments] == ["new"]
    assert bot.checks[-1]["text"] == ""


def test_files_sent_with_a_share_keep_its_caption():
    bot = Bot([step("kontrol_et"), step(message="x"), step(message="y")])
    bot.say("", ig.Attachment("ig_post", "https://lookaside.fbsbx.com/p", "Yeni mumlar"), at=1_000)
    bot.say("", photo("a"), at=3_000)
    chat = bot.handler.chats[("bot", "seller")]
    assert chat.caption == "Yeni mumlar" and bot.checks[-1]["instagram_post"]["record"]["coverage"][0]["origin"] == "taslak"


@pytest.mark.parametrize("reverse", [True, False])
def test_matching_share_shapes_in_either_order_preserve_identity_and_caption(reverse):
    rich = {"type": "ig_post", "payload": {"ig_post_media_id": "123", "title": "Yeni kupalar",
            "url": "https://s.cdninstagram.com/shared.jpg?oh=short", "permalink": "https://instagram.com/p/post1/"}}
    legacy = {"type": "share", "payload": {"url": "https://s.cdninstagram.com/shared.jpg?oh=old"}}
    other = {"type": "ig_post", "payload": {"ig_post_media_id": "456", "title": "Başka", "url": "https://s.cdninstagram.com/other.jpg"}}
    event, = ig.parse_events(delivery(msg("1", text="Tarihi okuyabiliyor musun?",
                                         attachments=([legacy, rich] if reverse else [rich, legacy]) + [other])))
    share, distinct = event.attachments
    assert share.title == "Yeni kupalar" and share.media_id == "123" and distinct.media_id == "456"
    assert set(share.candidates()) == {rich["payload"]["url"], legacy["payload"]["url"], rich["payload"]["permalink"]}
    bot = Bot([step(caption=True), step(message="Sonuç")] * 2)
    bot.handler.reply(event)
    assert [p["text"] for p in bot.checks] == ["Yeni kupalar", "Başka"]
    assert all(p["instagram_post"]["question"] == event.text for p in bot.checks)
    assert bot.seen[2]["history"] == []


def test_one_typing_owner_and_cursor_on_partial_send_and_overlapping_events():
    import threading
    from concurrent.futures import ThreadPoolExecutor

    bot = Bot([step(), step(message="Karar") | {"mesajlar": ["Karar", "Düzenleme"]},
               step(message="Teşekkürler")])
    start, release = threading.Event(), threading.Event()
    actions = []
    class Graph:
        failed = True
        def typing(self, sender, on):
            actions.append(on)
            if on:
                raise httpx.ConnectError("indicator unavailable")
        def send_text(self, sender, text, buttons):
            if text == "Düzenleme" and self.failed:
                start.set()
                release.wait(5)
                raise ig.GraphError(503, "retry")
            actions.append(text)
    graph = Graph()
    first = ig.Event("seller", "bot", 1, mid="first", attachments=[photo()])
    second = ig.Event("seller", "bot", 2, mid="second", text="sağ ol")
    with ThreadPoolExecutor() as pool:
        f = pool.submit(bot.handler.deliver, first, graph)
        assert start.wait(5)
        bot.handler.add(second)
        release.set()
        with pytest.raises(ig.GraphError):
            f.result()
        assert actions == [True, "Karar\n" + voice.DISCLAIMER, False]
        graph.failed = False
        bot.handler.deliver(first, graph, duplicate=True)
        bot.handler.deliver(second, graph)
        bot.handler.deliver(first, graph, duplicate=True)
    assert actions == [True, "Karar\n" + voice.DISCLAIMER, False, True, "Düzenleme", "Teşekkürler", False]
    assert len(bot.checks) == 1


def test_login_from_dm_resumes_the_share_and_keeps_the_question_separate():
    from uyum.instagram_login import CONNECT, PublishedPost

    class Login:
        connected = False
        def resolve(self, key, share):
            assert key == ("bot", "seller")
            if self.connected:
                return PublishedPost("Satıcının yayındaki açıklaması", [photo("original")], [])
        def begin(self, key):
            return "https://www.instagram.com/oauth/authorize?state=test"
        def confirm(self, key, code):
            self.connected = code == "test"
            return self.connected

    bot = Bot([step(), step(message="Önizleme"), step(), step(message="Tam gönderi")])
    bot.handler.login = Login()
    share = ig.Attachment("ig_post", photo().url, "Önizleme açıklaması")
    reply = bot.handler.reply(ig.Event("seller", "bot", 1, text="Son günü görebiliyor musun?", attachments=[share]))
    assert reply.buttons == [(CONNECT, "IG_CONNECT")]
    assert bot.checks[0]["text"] == "Önizleme açıklaması"
    assert "oauth/authorize" in bot.say(CONNECT)
    assert bot.say("Bağla test").startswith("Tam gönderi")
    assert bot.checks[-1]["text"] == "Satıcının yayındaki açıklaması"
    assert bot.checks[-1]["instagram_post"]["record"]["coverage"][0]["origin"] == "bağlı hesap"


def test_a_requested_slide_sent_later_augments_the_current_post():
    bot = Bot([step(), step(message="İkinci slaytı gönderebilir misin?") | {"mesajlar": ["Önizlemeyi okuyabildim.", "İkinci slaytı gönderebilir misin?"], "istenen_slayt": 2},
               step(), step(message="İki görseli inceledim.")])
    bot.say("Koşul okunuyor mu?", ig.Attachment("ig_post", photo().url, "Kupa günleri"), at=1)
    bot.say("", photo("two"), at=90_000)
    post = bot.checks[-1]["instagram_post"]
    assert bot.checks[-1]["text"] == "Kupa günleri" and post["question"] == "Koşul okunuyor mu?"
    assert [(r["asset"], r["origin"]) for r in post["record"]["coverage"]] == [
        (1, "paylaşım"), (2, "satıcının ilettiği slayt")]
