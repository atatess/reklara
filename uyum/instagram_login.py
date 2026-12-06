"""Optional, short-lived Business Login grants for a single Instagram DM conversation."""
from __future__ import annotations

import os
import secrets
import time
from dataclasses import dataclass
from threading import Lock
from urllib.parse import urlencode, urlsplit

import httpx

from .instagram import GRAPH, UNIFIED_GRAPH, VERSION, Attachment, post_code

SCOPE = "instagram_business_basic"
CONNECT = "Hesabımı bağla"
FIELDS = "id,caption,media_type,media_url,permalink,thumbnail_url"
MAX_PAGES = 20


@dataclass
class Grant:
    token: str
    account: str
    expires: float


@dataclass
class PublishedPost:
    caption: str | None
    assets: list[Attachment]
    gaps: list[str]


class InstagramLogin:
    def __init__(self, app_id, secret, redirect, client=None, clock=time.monotonic, *, config_id=None):
        url = urlsplit(redirect)
        if url.scheme != "https" or url.path != "/instagram/callback" or url.query or url.fragment:
            raise ValueError("Register an HTTPS redirect ending in /instagram/callback")
        self.app_id, self.secret, self.redirect = app_id, secret, redirect
        self.config_id = config_id
        self.graph = UNIFIED_GRAPH if config_id else GRAPH
        self.client = client or httpx.Client(timeout=10, follow_redirects=False)
        self.clock, self.lock = clock, Lock()
        self.states, self.grants, self.confirmations = {}, {}, {}

    @classmethod
    def configured(cls):
        if config_id := os.environ.get("IG_LOGIN_CONFIG_ID"):
            return cls(os.environ["META_APP_ID"], os.environ["META_APP_SECRET"],
                       os.environ["IG_LOGIN_REDIRECT_URI"], config_id=config_id)
        app_id = os.environ.get("IG_LOGIN_APP_ID")
        if app_id:
            return cls(app_id, os.environ["IG_APP_SECRET"], os.environ["IG_LOGIN_REDIRECT_URI"])

    def _prune(self):
        now = self.clock()
        self.states = {s: v for s, v in self.states.items() if v[1] > now}
        self.confirmations = {k: v for k, v in self.confirmations.items() if v[1] > now}
        self.grants = {k: g for k, g in self.grants.items() if g.expires > now}

    def begin(self, conversation):
        state = secrets.token_urlsafe(32)
        with self.lock:
            self._prune()
            self.states = {s: v for s, v in self.states.items() if v[0] != conversation}
            self.confirmations.pop(conversation, None)
            self.states[state] = conversation, self.clock() + 600
        params = dict(client_id=self.app_id, redirect_uri=self.redirect, response_type="code", state=state)
        if self.config_id:
            return "https://www.facebook.com/dialog/oauth?" + urlencode(dict(params, config_id=self.config_id))
        return "https://www.instagram.com/oauth/authorize?" + urlencode(dict(params, scope=SCOPE))

    def finish(self, state, code):
        with self.lock:
            self._prune()
            item = self.states.pop(state, None)
        if not item or not code:
            return None
        try:
            params = dict(client_id=self.app_id, client_secret=self.secret, code=code, redirect_uri=self.redirect)
            if self.config_id:
                response = self.client.get(f"{self.graph}/{VERSION}/oauth/access_token", params=params)
                response.raise_for_status()
                data = response.json()
                token = data["access_token"]
                if not isinstance(token, str) or not token:
                    return None
                response = self.client.get(f"{self.graph}/{VERSION}/me/assigned_instagram_accounts",
                                           params={"fields": "id", "limit": 2},
                                           headers={"Authorization": f"Bearer {token}"})
                response.raise_for_status()
                assigned = response.json()
                if assigned.get("paging", {}).get("next"):
                    return None
                [selected] = assigned["data"]
                account = str(selected["id"])
            else:
                response = self.client.post("https://api.instagram.com/oauth/access_token",
                                            data=dict(params, grant_type="authorization_code"))
                response.raise_for_status()
                data = response.json()
                if "data" in data:
                    [data] = data["data"]
                account, token = str(data["user_id"]), data["access_token"]
            if not account.isdecimal() or not token:
                return None
            grant = Grant(token, account, self.clock() + min(3600, int(data.get("expires_in", 3600))))
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None
        # A forwarded login URL alone cannot attach the browser user's media to the sender.
        confirmation = secrets.token_hex(8)
        with self.lock:
            self.confirmations[item[0]] = confirmation, self.clock() + 600, grant
        return confirmation

    def confirm(self, conversation, code):
        with self.lock:
            self._prune()
            pending = self.confirmations.get(conversation)
            if pending and secrets.compare_digest(code.encode(), pending[0].encode()):
                self.grants[conversation] = self.confirmations.pop(conversation)[2]
                return True
        return False

    def mount(self, app):
        from fastapi.responses import PlainTextResponse

        @app.get("/instagram/callback", include_in_schema=False)
        def callback(state: str = "", code: str = ""):
            confirmation = self.finish(state, code)
            body = (f"Bağlantıyı tamamlamak için Reklara ile başladığın DM’ye şu mesajı gönder: Bağla {confirmation}"
                    if confirmation else "Bağlantı tamamlanamadı. DM’den tekrar başlatıp tek bir profesyonel Instagram hesabı seçebilirsin.")
            return PlainTextResponse(body, status_code=200 if confirmation else 400,
                                     headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    def _pages(self, grant, edge, fields):
        params = {"fields": fields, "limit": 100}
        for _ in range(MAX_PAGES):
            response = self.client.get(f"{self.graph}/{VERSION}/{edge}", params=params,
                                       headers={"Authorization": f"Bearer {grant.token}"})
            response.raise_for_status()
            page = response.json()
            yield from page["data"]
            paging = page.get("paging") or {}
            if not paging.get("next"):
                return
            params["after"] = paging["cursors"]["after"]
        raise ValueError("page limit")

    def resolve(self, conversation, share):
        with self.lock:
            self._prune()
            grant = self.grants.get(conversation)
        code = post_code(share.permalink or share.url)
        if not grant or not (share.media_id or code):
            return None
        # Enumerate only this grant's own published media. Never request an inbound ID directly.
        matched, assets = None, []
        try:
            matched = next((row for row in self._pages(grant, f"{grant.account}/media", FIELDS)
                            if (share.media_id and str(row["id"]) == share.media_id)
                            or (code and post_code(row.get("permalink")) == code)), None)
            if not matched:
                return None
            assets, gaps = [], []
            rows = (self._pages(grant, f"{matched['id']}/children", "id,media_type,media_url,thumbnail_url")
                    if matched["media_type"] == "CAROUSEL_ALBUM" else [matched])
            for row in rows:
                if len(assets) == 20:
                    gaps.append("Albümün ilk 20 görseli alındı.")
                    break
                kind = {"IMAGE": "image", "VIDEO": "video"}.get(row.get("media_type"), "unavailable")
                assets.append(Attachment(kind, row.get("media_url"), media_id=str(row["id"]),
                                         urls=tuple(u for u in [row.get("thumbnail_url")] if u)))
            return PublishedPost(matched.get("caption"), assets, gaps)
        except httpx.HTTPStatusError as exc:
            try:
                revoked = exc.response.json().get("error", {}).get("code") == 190
            except (ValueError, AttributeError):
                revoked = False
            if exc.response.status_code == 401 or revoked:
                with self.lock:
                    if self.grants.get(conversation) is grant:
                        self.grants.pop(conversation, None)
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            pass
        if matched:
            return PublishedPost(matched.get("caption"), assets, ["Bağlı hesaptaki medyanın tamamı alınamadı."])
        return None
