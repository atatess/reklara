"""The single process (MET-57). Offline: a stand-in checker, Ember and Instagram."""
import hashlib
import hmac
import io
import json
import logging
import urllib.request

import httpx
import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from uyum import events  # noqa: E402
from uyum.app.server import build  # noqa: E402
from uyum.instagram_media import Inspector
from uyum.channels import voice
from uyum.rag import llm  # noqa: E402

SECRET = "app-secret"
CAPTION = "Tüm mumlarda indirim"


class Checker:
    cfg, rules, parallel = {"ispat": {}}, ["ispat"], 2

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def check(self, text, image, *rest, **named):
        if self.fail:
            raise RuntimeError(text)
        if "instagram_post" in named:
            self.calls.append((text, named["instagram_post"]["parts"][1]["type"]))
        else:
            with Image.open(image) as picture:
                self.calls.append((text, picture.format))
        return {"decision": "publish", "rules": [{"rule": "ispat", "decision": "publish"}], "cost_usd": 0.001}


class Graph:
    def __init__(self):
        self.sent = []

    def typing(self, to, on):
        pass

    def send_text(self, to, text, buttons=None):
        self.sent.append((to, text))


def ember(message, attachments, history, check, state):
    action, reply = ("cevapla", "Sonuç") if check is not None else ("kontrol_et", "")
    return {"eylem": action, "mesaj": reply, "aciklama_mi": True, "kanit": None, "indirim": None}


def make(checker, **kwargs):
    picture = io.BytesIO()
    Image.new("RGB", (16, 16), "white").save(picture, format="JPEG")
    media = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=picture.getvalue())))
    graph = Graph()
    app = build(checker, api_key="k", verify_token="verify", secrets=[SECRET], graph=graph, media=media,
                ember=ember, quiet=0, inspector=Inspector(lambda *a, **k: {"text": '{"inspected":[1],"observations":[]}'}), **kwargs)
    return TestClient(app), graph


def send(client, mid="one"):
    body = json.dumps({"object": "instagram", "entry": [{"messaging": [{
        "sender": {"id": "seller-123456"}, "recipient": {"id": "bot"}, "timestamp": 1,
        "message": {"mid": mid, "text": CAPTION, "attachments": [
            {"type": "image", "payload": {"url": "https://lookaside.fbsbx.com/a"}}]}}]}]}).encode()
    signature = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/webhook", content=body, headers={"x-hub-signature-256": signature})


def lines(caplog):
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == "reklara"]


def test_one_app_serves_the_dm_and_check_and_logs_without_the_sellers_words(caplog):
    caplog.set_level(logging.INFO, logger="reklara")
    checker = Checker()
    client, graph = make(checker)
    assert client.get("/health").json()["ok"]
    assert client.post("/check", json={"text": "x"}).status_code == 401
    assert send(client).status_code == 200
    assert graph.sent == [("seller-123456", "Sonuç\n" + voice.DISCLAIMER)] and checker.calls == [(CAPTION, "image_url")]
    steps = lines(caplog)
    assert [s["step"] for s in steps] == ["dm_received", "check", "dm_sent"]
    assert len({s["req"] for s in steps}) == 1 and steps[1]["rules"] == {"ispat": "publish"}
    assert CAPTION not in caplog.text and "seller-123456" not in caplog.text


def test_a_failing_check_still_gets_the_seller_an_answer(caplog):
    caplog.set_level(logging.INFO, logger="reklara")
    client, graph = make(Checker(fail=True))
    send(client)
    assert graph.sent and "check_error" in [s["step"] for s in lines(caplog)]
    assert CAPTION not in caplog.text


def test_a_model_call_logs_its_use_and_nothing_it_said(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="reklara")
    reply = {"provider": "Google", "choices": [{"message": {"content": "gizli cevap"}}],
             "usage": {"prompt_tokens": 10, "completion_tokens": 4, "cost": 0.0004,
                       "prompt_tokens_details": {"cached_tokens": 8},
                       "completion_tokens_details": {"reasoning_tokens": 3}}}
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(reply).encode()))
    events.new_request()
    llm.chat([{"role": "user", "content": "gizli soru"}], key="k")
    line = lines(caplog)[-1]
    assert (line["provider"], line["cached_tokens"], line["reasoning_tokens"], line["cost_usd"]) == ("Google", 8, 3, 0.0004)
    assert "gizli" not in caplog.text


def test_a_stalled_check_ends_at_the_deadline():
    import threading

    from uyum.app.server import LocalChecker

    release = threading.Event()
    local = LocalChecker(lambda *a: release.wait(30), seconds=0.2)
    with pytest.raises(ValueError):
        local.post("check", json={"text": "x"})
    release.set()


def test_a_model_that_does_not_answer_is_a_failed_check_with_short_timeouts(monkeypatch):
    from uyum.rag import checker, confidence
    from uyum.rag.reviewer import EmberReviewer

    seen = []
    monkeypatch.setattr(llm, "chat", lambda messages, **k: seen.append(k) or {"error": "timed out"})
    table = {"ispat": {"points": [[0, 0.1]], "thresholds": {"t_publish": 0.1, "t_fix": 0.6}}}
    reviewer = EmberReviewer(checker=checker.Checker(law_parts=(), timeout=45, retries=2),
                             confidence=confidence.Confidence(table=table))
    with pytest.raises(llm.ModelError):
        reviewer.check(text="En iyi krem", rules=["ispat"])
    assert (seen[0]["timeout"], seen[0]["retries"]) == (45, 2)


def test_the_api_docs_are_not_served():
    client, _ = make(Checker())
    assert all(client.get(path).status_code == 404 for path in ("/docs", "/redoc", "/openapi.json"))


def test_the_web_pages_and_their_api_share_the_process():
    checker = Checker()
    client, _ = make(checker)
    assert client.get("/", headers={"accept": "text/html"}).status_code == 200
    assert client.get("/kontrol", headers={"accept": "text/html"}).status_code == 200
    assert client.get("/missing-page", headers={"accept": "text/html"}).status_code == 404
    assert client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verify",
                                          "hub.challenge": "7"}).text == "7"
    assert client.post("/check", json={"text": CAPTION}).status_code == 401
    picture = io.BytesIO()
    Image.new("RGB", (16, 16), "white").save(picture, format="PNG")
    import base64
    reply = client.post("/api/chat", json={"caption": "El yapımı soya mumu, lavanta kokulu.",
                                           "images_b64": [base64.b64encode(picture.getvalue()).decode()],
                                           "sponsorship_confirmed": False}).json()
    assert checker.calls and reply.get("token")       # the check ran through the shared gate and was stored
