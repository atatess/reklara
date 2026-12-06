from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from uyum.instagram import Attachment
from uyum.instagram_login import InstagramLogin

SELLER = ("bot", "seller")
PERMALINK = "https://www.instagram.com/p/blue_cup/"
CDN = "https://lookaside.fbsbx.com/"


def authorize(login, conversation=SELLER):
    state = parse_qs(urlsplit(login.begin(conversation)).query)
    assert state["scope"] == ["instagram_business_basic"]
    code = login.finish(state["state"][0], "test-code")
    assert login.finish(state["state"][0], "test-code") is None
    assert not login.confirm(("other-bot", conversation[1]), code)
    assert not login.confirm((conversation[0], "other-seller"), code)
    assert login.confirm(conversation, code)
    assert not login.confirm(conversation, code)


@pytest.mark.parametrize("kind, types", [("IMAGE", ["image"]), ("CAROUSEL_ALBUM", ["image", "video"]),
                                         ("VIDEO", ["video"])])
@pytest.mark.parametrize("match", ["id", "permalink"])
def test_grants_only_resolve_owned_published_posts(kind, types, match):
    paths, now = [], [0.]

    def graph(req):
        paths.append(req.url.path)
        if req.url.host == "api.instagram.com":
            return httpx.Response(200, json={"access_token": "seller-grant", "user_id": 12, "expires_in": 100})
        assert req.headers["Authorization"] == "Bearer seller-grant"
        if req.url.path.endswith("12/media"):
            if not req.url.params.get("after"):
                return httpx.Response(200, json={"data": [], "paging": {"next": "unused", "cursors": {"after": "2"}}})
            rows = [dict(id="34", caption="Kupa günleri", media_type=kind, media_url=CDN+"original", permalink=PERMALINK)]
        else:
            assert req.url.path.endswith("34/children")
            rows = [dict(id="1", media_type="IMAGE", media_url=CDN+"first"),
                    dict(id="2", media_type="VIDEO", media_url=CDN+"second")]
        return httpx.Response(200, json={"data": rows})

    login = InstagramLogin("123", "secret", "https://example.org/instagram/callback",
                           httpx.Client(transport=httpx.MockTransport(graph)), clock=lambda: now[0])
    share = Attachment("ig_post", CDN+"preview", media_id="34" if match == "id" else None,
                       permalink="" if match == "id" else PERMALINK+"?igsh=test")
    assert login.resolve(SELLER, share) is None and not paths
    authorize(login)
    assert login.resolve(("bot", "other"), share) is None
    assert login.resolve(SELLER, Attachment("ig_post", media_id="foreign")) is None
    assert all("foreign" not in p for p in paths)
    post = login.resolve(SELLER, share)
    assert post.caption == "Kupa günleri" and [a.type for a in post.assets] == types
    if len(types) == 2:
        assert [a.url for a in post.assets] == [CDN+"first", CDN+"second"]
    now[0] += 101
    length = len(paths)
    assert login.resolve(SELLER, share) is None and len(paths) == length


def test_revoked_or_inaccessible_media_and_denied_callback():
    calls = []
    def mock(req):
        if req.url.host == "api.instagram.com":
            return httpx.Response(200, json={"access_token": "grant", "user_id": 12})
        calls.append(1)
        return httpx.Response(400, json={"error": {"code": 190}})
    login = InstagramLogin("123", "secret", "https://example.org/instagram/callback",
                           httpx.Client(transport=httpx.MockTransport(mock)))
    app = FastAPI()
    login.mount(app)
    r = TestClient(app).get("/instagram/callback?state=unknown&code=invalid")
    assert r.status_code == 400 and r.headers["Cache-Control"] == "no-store"
    authorize(login)
    for _ in range(2):
        assert login.resolve(SELLER, Attachment("ig_post", media_id="4")) is None
    assert len(calls) == 1


@pytest.mark.parametrize("assigned,granted", [
    ({"data": [{"id": "42"}]}, True),
    ({"data": []}, False),
    ({"data": [{"id": "42"}, {"id": "44"}]}, False),
    ({"data": [{"id": "42"}], "paging": {"next": "more"}}, False),
])
def test_unified_login_uses_only_the_single_assigned_account(monkeypatch, assigned, granted):
    for name, value in dict(IG_LOGIN_CONFIG_ID="123", META_APP_ID="456", META_APP_SECRET="app-secret",
                            IG_LOGIN_REDIRECT_URI="https://example.org/instagram/callback").items():
        monkeypatch.setenv(name, value)
    login = InstagramLogin.configured()
    reads = []
    def provider(req):
        assert req.url.host == "graph.facebook.com"
        if req.url.path.endswith("/oauth/access_token"):
            assert req.url.params["client_secret"] == "app-secret" and req.url.params["code"] == "one-use"
            return httpx.Response(200, json={"access_token": "scoped-grant"})
        assert req.headers["Authorization"] == "Bearer scoped-grant"
        if req.url.path.endswith("/me/assigned_instagram_accounts"):
            return httpx.Response(200, json=assigned)
        reads.append(req.url.path)
        return httpx.Response(200, json={"data": [{"id": "34", "media_type": "IMAGE", "media_url": CDN+"1"}]})
    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        login.client.close()
        login.client = client
        url = urlsplit(login.begin(SELLER))
        args = parse_qs(url.query)
        assert url.netloc == "www.facebook.com" and args["config_id"] == ["123"] and "scope" not in args
        code = login.finish(args["state"][0], "one-use")
        assert (code is not None) == granted
        if granted:
            assert not login.confirm(("other", "seller"), code)
            assert login.confirm(SELLER, code)
            assert login.resolve(SELLER, Attachment("ig_post", media_id="34")).assets[0].url == CDN+"1"
        assert reads == (["/v27.0/42/media"] if granted else [])
