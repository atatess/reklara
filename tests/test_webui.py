"""The Reklara web app (MET-10): the pages, the routes they call, and what never reaches the browser.
No model is loaded."""

import base64
import io
import json
import re

import pytest

from uyum import serve, webui
from uyum.channels.base import FOOTER

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

CANDLE_AD = "Her Şeyde %50 İndirim! Tüm mumlarda geçerli, kokulu mumlar ve tütsüler hariç."
CANDLE_ANSWERS = ("400 TL", "200", "5-12 Aralık", "400", "kokulu mumlar, tütsüler")
PLAIN_AD = "Yeni mumlarımız geldi"
SHELL_PATHS = ("/kontrol", "/kontrol/mihzg4k8ab123", "/kontrol/ornek-mum", "/gecmis", "/kurallar", "/karsilastir", "/r/abc123")
BROWSER = {"accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
HIDDEN = ("respondent", "Sebra", "Vasfi", "sebrahome", "Benzer karar:", "p_violation", "cost_usd", "backend", "score",
          "latency")


def rule(name, decision, **extra):
    return {"rule": name, "title": name, "articles": [], "decision": decision, **extra}


def clean(**kwargs):
    return {"decision": "publish", "rules": [rule("sunum", "publish")]}


def flagged(**kwargs):
    """A check result the way the server holds it: with the numbers and the names the pages must not get."""
    fix = {"caption": "x", "changes": [], "recheck": {"decision": "publish", "passes": True, "p_violation": 0.03}}
    similar = [{"case_id": "c1", "meeting": 363, "meeting_date": "2025-11-13", "sanctions": ["durdurma"],
                "summary": 'Vasfi BİLGİÇ Sebra Home İnşaat firmasına ait "sebrahome" kullanıcı isimli hesaptaki kampanya',
                "respondent": "Vasfi BİLGİÇ Sebra Home İnşaat", "score": 4.2,
                "line": "Benzer karar: Sebra Home İnşaat, 363. toplantı, durdurma"}]
    return {"decision": "fix", "cost_usd": 0.002, "backend": "muse-ember", "latency_ms": 9000,
            "rules": [rule("sunum", "fix", p_violation=0.92, fix=fix, similar_decisions=similar,
                           explanation="Sebra Home kararındaki gibi istisnalar yazmıyor.")]}


def discount_check():
    cfg = {"platt": [1, 0], "thresholds": {"t_publish": .1, "t_fix": .9}}
    checker = serve.Checker(None, None, {"rules": {"indirim_fiyat": cfg}})
    return lambda **kwargs: checker.check(**(kwargs | {"rules": ["indirim_fiyat"]}))


def make_client(tmp_path, check=clean, **kwargs):
    app = fastapi.FastAPI()

    @app.get("/boom")
    def boom():
        raise RuntimeError("on purpose")

    @app.get("/api/boom")
    def api_boom():
        raise RuntimeError("on purpose")

    webui.mount_api(app, check, feedback_path=tmp_path / "feedback.jsonl", **kwargs)
    webui.mount_pages(app)
    return TestClient(app, raise_server_exceptions=False)


def png_b64():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def candle_chat(client):
    """The candle ad from the first message to the result: the replies, in order."""
    replies = [client.post("/api/chat", json={"caption": CANDLE_AD}).json()]
    for text in CANDLE_ANSWERS:
        last = replies[-1]
        assert last["question"], last
        replies.append(client.post("/api/chat", json={"caption": CANDLE_AD, "discount": last["discount"], "answer": text,
                                                      "reply_to": last["question"]["field"]}).json())
    return replies


# --- pages -------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", ("/", "/gizlilik", "/cevrimdisi") + SHELL_PATHS)
def test_every_page_is_a_turkish_html_page_that_is_revalidated(tmp_path, path):
    r = make_client(tmp_path).get(path)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert '<html lang="tr"' in r.text and r.headers["cache-control"] == "no-cache"
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"      # a /r/<token> address never rides along


def test_the_app_paths_share_one_shell(tmp_path):
    client = make_client(tmp_path)
    shell = client.get("/kontrol").text
    assert all(client.get(path).text == shell for path in SHELL_PATHS)


def test_a_check_id_opens_the_app_whatever_its_length(tmp_path):
    """uid() gives 13 characters now, but the shorter IDs already saved in browsers must still open."""
    client = make_client(tmp_path)
    shell = client.get("/kontrol").text
    for check_id in ("mihzg4k8ab", "mihzg4k8ab123"):                     # 10 and 13 characters
        opened = client.get(f"/kontrol/{check_id}", headers=BROWSER)
        assert opened.status_code == 200 and opened.text == shell
    for check_id in ("zzzjunk!!", "mihzg4k8ab" + "1" * 30):              # not base36, and 40 characters
        assert client.get(f"/kontrol/{check_id}", headers=BROWSER).status_code == 404


def test_a_page_route_serves_its_own_file_whatever_the_query_says(tmp_path):
    client = make_client(tmp_path)
    home = client.get("/").text
    for query in ("?name=../uyum/webui.py", "?name=app.html", "?name=..%2F..%2Fpyproject.toml"):
        assert client.get("/" + query).text == home
        assert client.get("/kontrol" + query).text == client.get("/kontrol").text
    icon = client.get("/favicon.svg?name=../uyum/webui.py")
    assert icon.status_code == 200 and icon.text.lstrip().startswith("<svg")


def test_a_missing_page_gets_the_designed_404_and_everything_else_gets_json(tmp_path):
    client = make_client(tmp_path)
    page = client.get("/boyle-bir-sayfa-yok", headers=BROWSER)
    assert page.status_code == 404 and '<html lang="tr"' in page.text and "Reklara" in page.text
    assert client.get("/boyle-bir-sayfa-yok").json() == {"detail": "Not Found"}          # not a browser
    assert client.get("/api/yok", headers=BROWSER).json() == {"detail": "Not Found"}
    asset = client.get("/assets/yok.css", headers=BROWSER)
    assert asset.status_code == 404 and "<html" not in asset.text
    for path in ("/kontrol/junk", "/kontrol/ornek-missing", "/kontrol/ornek-mum/extra"):
        missing = client.get(path, headers=BROWSER)
        assert missing.status_code == 404 and missing.text == page.text


def test_a_crash_gets_the_designed_500_page_and_json_for_the_api(tmp_path):
    client = make_client(tmp_path)
    page = client.get("/boom", headers=BROWSER)
    assert page.status_code == 500 and '<html lang="tr"' in page.text and "RuntimeError" not in page.text
    api = client.get("/api/boom", headers=BROWSER)
    assert api.status_code == 500 and api.json() == {"detail": "server_error"}
    assert client.get("/boom").text == "Internal Server Error"


def test_the_host_apps_own_error_handlers_still_answer_what_is_not_a_page(tmp_path):
    from fastapi.responses import JSONResponse
    from starlette.exceptions import HTTPException

    app = fastapi.FastAPI()

    @app.exception_handler(HTTPException)
    def host_error(request, exc):
        return JSONResponse({"host": exc.status_code}, status_code=exc.status_code)

    webui.mount_api(app, clean, feedback_path=tmp_path / "f.jsonl")
    webui.mount_pages(app)
    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/check/yok").json() == {"host": 404}
    assert client.get("/check/yok", headers=BROWSER).json() == {"host": 404}
    assert "<html" in client.get("/yok", headers=BROWSER).text


def test_root_files_and_assets_are_served_with_the_right_cache_rule(tmp_path):
    client = make_client(tmp_path)
    for name in webui.ROOT_FILES:
        assert client.get(f"/{name}").status_code == 200, name
    assert client.get("/assets/css/base.css").headers["cache-control"] == "no-cache"
    assert client.get("/assets/data/examples.json").headers["cache-control"] == "no-cache"
    assert client.get("/assets/img/posts/mum.jpg").headers["cache-control"] == "public, max-age=604800"


# --- the chat ----------------------------------------------------------------------------------

def test_a_check_returns_the_result_a_token_and_how_long_it_took(tmp_path):
    client = make_client(tmp_path)
    r = client.post("/api/chat", json={"caption": PLAIN_AD, "images_b64": [png_b64()]})
    reply = r.json()
    assert reply["decision"] == "publish" and reply["result"]["rules"][0]["rule"] == "sunum"
    assert reply["token"] and isinstance(reply["latency_ms"], int) and reply["text"].endswith(FOOTER)
    assert r.headers["cache-control"] == "no-store"

    found = client.get(f"/api/results/{reply['token']}")
    stored = found.json()
    assert stored["caption"] == PLAIN_AD and stored["reply"]["result"] == reply["result"] and stored["created"] > 0
    assert stored["has_images"] is True
    gone = client.get("/api/results/olmayan")
    assert gone.status_code == 404 and gone.json() == {"detail": "gone"}
    assert found.headers["cache-control"] == gone.headers["cache-control"] == "no-store"


def test_a_discount_post_under_a_brand_deal_is_checked_at_once(tmp_path):
    reply = make_client(tmp_path).post("/api/chat", json={"caption": CANDLE_AD, "sponsorship_confirmed": True}).json()
    assert reply["question"] is None and reply["result"] and reply["token"]


def test_overlapping_requests_and_a_reload_run_and_charge_once(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    started, finish = Event(), Event()
    calls = []

    def slow_check(**kwargs):
        calls.append(kwargs["text"])
        started.set()
        assert finish.wait(5)
        return clean()

    client = make_client(tmp_path, slow_check, limit=webui.RateLimit(limit=1))
    body = {"caption": PLAIN_AD, "request_id": "draft-round-1"}
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(client.post, "/api/chat", json=body)
        assert started.wait(5)
        second = pool.submit(client.post, "/api/chat", json=body)
        try:
            assert client.post("/api/chat", json=body | {"caption": "another post"}).status_code == 409
        finally:
            finish.set()
        assert first.result().status_code == second.result().status_code == 200
        saved = first.result().json()
        assert second.result().json() == saved
    assert client.post("/api/chat", json=body).json() == saved
    assert client.post("/api/chat", json=body | {"resume_only": True}).json() == saved
    assert client.get(f"/api/results/{saved['token']}").json()["has_images"] is False
    assert client.post("/api/chat", json=body | {"request_id": "next-round"}).status_code == 429
    assert calls == [PLAIN_AD]


def test_resume_can_rebuild_a_free_question_but_never_start_a_new_check(tmp_path):
    client = make_client(tmp_path, limit=webui.RateLimit(limit=1))
    recovery = {"request_id": "old-round", "resume_only": True}
    assert client.post("/api/chat", json=recovery | {"caption": CANDLE_AD}).json()["question"]
    missing = client.post("/api/chat", json=recovery | {"caption": PLAIN_AD})
    assert missing.status_code == 409 and missing.json()["detail"] == "round_unknown"
    assert client.post("/api/chat", json={"caption": PLAIN_AD}).status_code == 200


def test_failed_paid_round_wakes_retries_without_charging_twice(tmp_path):
    calls = []

    def unavailable(**kwargs):
        calls.append(kwargs["text"])
        raise RuntimeError("upstream failed")

    client = make_client(tmp_path, unavailable)
    body = {"caption": PLAIN_AD, "request_id": "failed-check"}
    assert client.post("/api/chat", json=body).status_code == 500
    assert client.post("/api/chat", json=body).status_code == 500
    assert client.post("/api/chat", json=body | {"resume_only": True}).json() == {"detail": "round_failed"}
    assert calls == [PLAIN_AD]


def test_a_round_that_dies_before_it_is_charged_runs_again_on_the_same_request_id(tmp_path, monkeypatch):
    attempts, calls, real = [], [], webui.web_channel.respond

    def dies(payload, check, reply_to=None):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("lost before the check")       # the round never reached a check
        return real(payload, check, reply_to)

    def counted(**kwargs):
        calls.append(kwargs["text"])
        return clean()

    client = make_client(tmp_path, counted, limit=webui.RateLimit(limit=1))
    monkeypatch.setattr(webui.web_channel, "respond", dies)
    body = {"caption": PLAIN_AD, "request_id": "uncharged-round"}
    assert client.post("/api/chat", json=body).status_code == 500
    assert calls == []
    # nothing was charged: no failed round is kept, and the one check of the hour is still there
    assert client.post("/api/chat", json=body | {"resume_only": True}).json() == {"detail": "round_unknown"}
    assert client.post("/api/chat", json=body).status_code == 200
    assert calls == [PLAIN_AD]


def test_a_round_that_dies_after_it_is_charged_is_kept_as_failed(tmp_path):
    calls = []

    def unavailable(**kwargs):
        calls.append(kwargs["text"])
        raise RuntimeError("upstream failed")                 # after limit.take: the check was charged

    client = make_client(tmp_path, unavailable, limit=webui.RateLimit(limit=1))
    body = {"caption": PLAIN_AD, "request_id": "charged-round"}
    assert client.post("/api/chat", json=body).status_code == 500
    assert client.post("/api/chat", json=body).status_code == 500      # the saved failure, not a new round
    assert client.post("/api/chat", json=body | {"resume_only": True}).json() == {"detail": "round_failed"}
    assert calls == [PLAIN_AD]
    # the client paid for that round, so a new one is over its hour
    assert client.post("/api/chat", json={"caption": PLAIN_AD, "request_id": "next-round"}).status_code == 429


def test_question_rounds_have_no_result_and_no_token(tmp_path):
    replies = candle_chat(make_client(tmp_path, discount_check()))
    assert [r["question"]["field"] for r in replies[:-1]] == [
        "price_before", "discounted_price", "dates", "lowest_price_10d", "excluded"]
    assert all(r["result"] is None and "token" not in r and "latency_ms" not in r for r in replies[:-1])
    last = replies[-1]
    assert last["question"] is None and last["decision"] == "fix" and last["token"]
    assert last["caption"].startswith(CANDLE_AD) and "400 TL" in last["caption"]


def test_an_unreadable_answer_asks_the_same_question_again(tmp_path):
    client = make_client(tmp_path, discount_check())
    first = client.post("/api/chat", json={"caption": CANDLE_AD}).json()
    again = client.post("/api/chat", json={"caption": CANDLE_AD, "discount": first["discount"], "answer": "bilmem",
                                           "reply_to": "price_before"}).json()
    assert again["question"]["field"] == "price_before" and again["result"] is None


def test_the_client_cannot_choose_the_rules_or_other_fields_of_the_check(tmp_path):
    seen = {}

    def check(**kwargs):
        seen.update(kwargs)
        return clean()
    client = make_client(tmp_path, check)
    client.post("/api/chat", json={"caption": PLAIN_AD, "rules": ["yok"], "ig_post_id": "1", "brand": "marka"})
    assert seen["rules"] is None and seen["brand"] == "marka" and seen["text"] == PLAIN_AD


# --- the limits --------------------------------------------------------------------------------

def test_only_rounds_that_run_the_check_count_towards_the_hourly_limit(tmp_path):
    client = make_client(tmp_path, discount_check(), limit=webui.RateLimit(limit=1))
    assert candle_chat(client)[-1]["decision"] == "fix"          # five question rounds, then one check

    asked = client.post("/api/chat", json={"caption": CANDLE_AD})   # a question is still free
    assert asked.status_code == 200 and asked.json()["question"]
    blocked = client.post("/api/chat", json={"caption": PLAIN_AD})
    assert blocked.status_code == 429 and blocked.json() == {"detail": "rate_limited"}
    assert 0 < int(blocked.headers["retry-after"]) <= 3601


def test_the_last_answer_of_a_form_cannot_skip_the_limit(tmp_path):
    client = make_client(tmp_path, discount_check(), limit=webui.RateLimit(limit=1))
    first = candle_chat(client)
    form = first[-2]["discount"]                                    # the form before its last answer
    again = client.post("/api/chat", json={"caption": CANDLE_AD, "discount": form, "answer": "yok", "reply_to": "excluded"})
    assert again.status_code == 429


def test_each_image_of_a_post_is_one_check(tmp_path):
    calls = []

    def check(**kwargs):
        calls.append(kwargs["image"])
        return clean()
    client = make_client(tmp_path, check, limit=webui.RateLimit(limit=7))
    post = {"caption": PLAIN_AD, "images_b64": [png_b64(), png_b64(), png_b64()]}
    assert client.post("/api/chat", json=post).status_code == 200
    assert client.post("/api/chat", json=post).status_code == 200
    assert client.post("/api/chat", json=post).status_code == 429      # 6 used, 3 more do not fit
    assert len(calls) == 6                                             # and none of the three was checked
    assert client.post("/api/chat", json={"caption": PLAIN_AD}).status_code == 200


def test_a_forwarded_header_from_the_client_does_not_buy_a_new_limit(tmp_path):
    client = make_client(tmp_path, limit=webui.RateLimit(limit=1))
    assert client.post("/api/chat", json={"caption": PLAIN_AD}, headers={"x-forwarded-for": "10.0.0.1"}).status_code == 200
    assert client.post("/api/chat", json={"caption": PLAIN_AD}, headers={"x-forwarded-for": "10.0.0.2"}).status_code == 429


def test_the_daily_total_has_its_own_code(tmp_path):
    client = make_client(tmp_path, limit=webui.RateLimit(limit=5, daily=2))
    assert client.post("/api/chat", json={"caption": PLAIN_AD}).status_code == 200
    assert client.post("/api/chat", json={"caption": PLAIN_AD}).status_code == 200
    full = client.post("/api/chat", json={"caption": PLAIN_AD})
    assert full.status_code == 429 and full.json() == {"detail": "daily_limit"} and int(full.headers["retry-after"]) > 3600


def test_the_limits_are_read_when_the_app_is_built_so_a_dot_env_file_counts(monkeypatch):
    monkeypatch.setenv("REKLARA_WEB_CHECKS_PER_HOUR", "60")
    monkeypatch.setenv("REKLARA_WEB_CHECKS_PER_DAY", "500")
    limit = webui.RateLimit()
    assert (limit.limit, limit.daily) == (60, 500)
    assert webui.RateLimit(limit=3, daily=4).limit == 3
    monkeypatch.delenv("REKLARA_WEB_CHECKS_PER_HOUR")
    monkeypatch.setenv("REKLARA_WEB_CHECKS_PER_DAY", "")
    assert (webui.RateLimit().limit, webui.RateLimit().daily) == (webui.CHECKS_PER_HOUR, webui.CHECKS_PER_DAY)


def test_the_limit_is_a_sliding_hour_per_client():
    limit = webui.RateLimit(limit=2, window=3600, daily=100)
    assert limit.wait("a", now=0) == 0 and limit.wait("a", now=600) == 0
    assert limit.wait("a", now=1200) == 2401          # the first check leaves the window at 3600
    assert limit.wait("b", now=1200) == 0
    assert limit.wait("a", now=3601) == 0 and limit.wait("a", now=3602) > 0
    assert limit.take("c", cost=2, now=0) == (0, "") and limit.take("c", cost=1, now=1)[1] == "rate_limited"
    assert limit.take("d", cost=99, now=0) == (0, "")                  # a post never costs more than the hour holds


# --- bad requests ------------------------------------------------------------------------------

def test_bad_requests_get_a_code_the_page_can_explain(tmp_path):
    client = make_client(tmp_path)
    code = lambda body: (lambda r: (r.status_code, r.json()["detail"]))(client.post("/api/chat", json=body))  # noqa: E731
    assert code({"caption": PLAIN_AD, "images_b64": ["not base64!"]}) == (400, "invalid_image")
    assert code({"caption": PLAIN_AD, "images_b64": [png_b64()] * 99}) == (400, "too_many_images")
    assert code({"caption": "a" * (webui.MAX_CAPTION + 1)}) == (400, "too_long")
    for body in ({"caption": ["not", "text"]}, {"caption": PLAIN_AD, "images_b64": "x"},
                 {"caption": PLAIN_AD, "images_b64": [None]}, {"caption": PLAIN_AD, "discount": "x"},
                 {"caption": CANDLE_AD, "reply_to": "yok", "answer": "1"}, {"caption": CANDLE_AD, "reply_to": ["x"]},
                 {"caption": CANDLE_AD, "reply_to": "price_before", "answer": 5},
                 {"caption": CANDLE_AD, "discount": {"price_before": "çok"}}, {"caption": CANDLE_AD, "discount": {"uydurma": 1}},
                 {"caption": CANDLE_AD, "discount": {"start_date": "yarın"}}, {"caption": CANDLE_AD, "discount": {"excluded": [1]}},
                 {"caption": PLAIN_AD, "sponsorship_confirmed": "evet"}):
        assert code(body) == (400, "bad_request"), body


def test_a_body_over_the_limit_is_refused_before_it_is_read(tmp_path, monkeypatch):
    client = make_client(tmp_path)
    monkeypatch.setattr(webui, "MAX_BODY", 200)
    big = json.dumps({"caption": "a" * 400}).encode()
    declared = client.post("/api/chat", content=big, headers={"content-type": "application/json"})
    assert declared.status_code == 413 and declared.json() == {"detail": "too_large"}

    def chunks():
        for at in range(0, len(big), 50):
            yield big[at:at + 50]
    streamed = client.post("/api/chat", content=chunks(), headers={"content-type": "application/json"})
    assert streamed.status_code == 413 and streamed.json() == {"detail": "too_large"}
    assert client.post("/api/chat", json={"caption": PLAIN_AD}).status_code == 200


# --- what the browser never gets -----------------------------------------------------------------

def test_the_reply_has_no_numbers_and_no_name_from_a_board_decision(tmp_path):
    client = make_client(tmp_path, flagged)
    reply = client.post("/api/chat", json={"caption": PLAIN_AD}).json()
    shown_rule = reply["result"]["rules"][0]
    similar = shown_rule["similar_decisions"][0]
    assert sorted(similar) == ["case_id", "meeting", "meeting_date", "sanctions", "summary"]
    assert similar["summary"] == f'{webui.HIDDEN} İnşaat firmasına ait "{webui.HIDDEN}" kullanıcı isimli hesaptaki kampanya'
    assert shown_rule["explanation"] == f"{webui.HIDDEN} kararındaki gibi istisnalar yazmıyor."
    assert reply["similar"] is None and reply["text"].endswith(FOOTER)
    assert isinstance(reply.pop("latency_ms"), int)                  # the one number the page shows: seconds
    shown = json.dumps(reply, ensure_ascii=False)
    assert not any(word in shown for word in HIDDEN)

    stored = client.get(f"/api/results/{reply['token']}").text
    assert not any(word in stored for word in HIDDEN[:-1])


@pytest.mark.parametrize("respondent, text, expected", [
    ("Duygu BATUM", 'Duygu BATUM isimli şahsa ait "@duygu.batum" kullanıcı isimli Instagram hesabından yayımlanan paylaşımlar',
     'Bir şahsa ait "[gizlendi]" kullanıcı isimli Instagram hesabından yayımlanan paylaşımlar'),
    ("Uzm. Dr. Peyami DUMAN", "Uzm. Dr. Peyami DUMAN'a ait internet sitelerinde yapılan reklamlar",
     "Uzm. Dr. [gizlendi]'a ait internet sitelerinde yapılan reklamlar"),
    ("Yeliz KETENCİ AKKOYUN", "Yeliz Ketenci Akkoyun isimli şahsa ait “yelizketencii” kullanıcı isimli hesaptaki tanıtımlar",
     "Bir şahsa ait “[gizlendi]” kullanıcı isimli hesaptaki tanıtımlar"),
    ("Hasan ALAN", "Şahsa ait sayfada yer alan tanıtımlar ve Hasan Alan imzalı yazı",
     "Şahsa ait sayfada yer alan tanıtımlar ve [gizlendi] imzalı yazı"),
    ("X Ticaret Ltd. Şti.", "Firmaya ait www.ornek-magaza.com.tr adresli internet sitesinde ve ornekmagaza.com/kampanya sayfasında",
     "Firmaya ait [gizlendi] adresli internet sitesinde ve [gizlendi] sayfasında"),
    ("", 'Firmaya ait "Her Şeyde %50 İndirim" kampanyası', 'Firmaya ait "Her Şeyde %50 İndirim" kampanyası'),
])
def test_names_and_accounts_are_taken_out_of_a_decision_text(respondent, text, expected):
    assert webui.redact(text, respondent) == expected


def test_public_reply_leaves_a_question_round_alone():
    asked = {"text": "İndirimden önceki fiyat kaç TL?", "question": {"field": "price_before"}, "result": None,
             "similar": None, "decision": None}
    assert webui.public_reply(asked) == asked


def test_feedback_keeps_the_reason_and_the_bands_and_nothing_that_opens_the_result(tmp_path):
    client = make_client(tmp_path, flagged)
    token = client.post("/api/chat", json={"caption": PLAIN_AD}).json()["token"]
    sent = {"token": token, "rule": "sunum", "band": "fix", "reason": "false_flag",
            "caption": CANDLE_AD, "email": "biri@example.com", "note": "serbest metin"}
    assert client.post("/api/feedback", json=sent).json() == {"ok": True}
    assert client.post("/api/feedback", json={"token": "ornek-mum", "reason": "missed", "rule": "uydurma"}).json() == {"ok": True}
    for bad in ({"token": token, "reason": CANDLE_AD}, {"token": token}, {"reason": ["missed"]}):
        assert client.post("/api/feedback", json=bad).status_code == 400

    text = (tmp_path / "feedback.jsonl").read_text(encoding="utf-8")
    first, second = (json.loads(line) for line in text.splitlines())
    assert {k: v for k, v in first.items() if k != "t"} == {
        "reason": "false_flag", "rule": "sunum", "decision": "fix", "rules": {"sunum": "fix"}}
    assert {k: v for k, v in second.items() if k != "t"} == {"reason": "missed", "rule": "", "example": "mum"}
    assert token not in text and "İndirim" not in text and "example.com" not in text and "serbest" not in text


# --- the store ---------------------------------------------------------------------------------

def test_the_store_forgets_the_oldest_results_when_full_and_old_ones_after_two_weeks(monkeypatch):
    store = webui.MemoryStore(limit=10)
    now = [1000.0]
    monkeypatch.setattr(webui.time, "time", lambda: now[0])
    tokens = []
    for k in range(10):
        now[0] += 1
        tokens.append(store.put({"k": k}))
    assert len(set(tokens)) == 10 and all(len(t) >= 16 for t in tokens)
    now[0] += 1
    newest = store.put({"k": 10})
    assert store.get(tokens[0]) is None and store.get(tokens[1]) == {"k": 1} and store.get(newest) == {"k": 10}
    now[0] += webui.RESULT_TTL + 1
    assert store.get(newest) is None
    store.put({"k": 11})
    assert len(store._items) == 1                      # a new result sweeps out the ones that are too old


# --- the files the pages read --------------------------------------------------------------------

def test_the_recorded_examples_follow_the_same_rules_as_a_live_reply():
    text = (webui.WEB_DIR / "assets/data/examples.json").read_text(encoding="utf-8")
    assert not any(word in text for word in ("respondent", "p_violation", "cost_usd", "backend", "Benzer karar:"))
    examples = json.loads(text)["examples"]
    assert [ex["id"] for ex in examples] == ["mum", "sabun", "saat"]
    bands = {r["decision"] for ex in examples for r in ex["rounds"][-1]["reply"]["result"]["rules"]}
    assert bands == {"fix", "escalate", "publish"}                  # together the examples show every band
    for ex in examples:
        last = ex["rounds"][-1]["reply"]
        assert last["result"] and last["decision"] == ex["decision"] and (webui.WEB_DIR / ex["image"][1:]).exists()
        assert all(r["reply"]["result"] is None and r["reply"]["question"] for r in ex["rounds"][:-1])


def test_every_page_carries_the_notice_that_this_is_not_legal_advice():
    for name in ("index.html", "gizlilik.html", "assets/js/app/copy.js"):
        assert FOOTER in (webui.WEB_DIR / name).read_text(encoding="utf-8"), name


def test_pages_link_only_to_files_that_exist():
    for name in ("index.html", "app.html", "gizlilik.html", "404.html", "500.html", "offline.html"):
        html = (webui.WEB_DIR / name).read_text(encoding="utf-8")
        for ref in re.findall(r'(?:href|src)="(/assets/[^"#?]+)', html):
            assert (webui.WEB_DIR / ref[1:]).exists(), f"{name}: {ref}"
