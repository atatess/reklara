"""Instagram DM transport (MET-30): the webhook, the payload parser and the Send API.

This module only moves messages. It knows nothing about the check: the channel adapter
(`uyum.channels`, MET-29) turns an `Event` into a `ChannelInput` and a reply into text.

Setup steps are in docs/instagram-setup.md. The Graph client supports Instagram Login
and Unified Login.
"""

# No `from __future__ import annotations`: FastAPI must resolve the Request and
# BackgroundTasks annotations inside make_webhook_app, where they are local imports.
import hashlib
import hmac
import json
import re
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

GRAPH = "https://graph.instagram.com"
UNIFIED_GRAPH = "https://graph.facebook.com"
VERSION = "v27.0"
MAX_TEXT_BYTES = 1000   # Send API limit for one text message, in UTF-8 bytes


# ---------------------------------------------------------------- webhook payloads

def verify_signature(body: bytes, header: str | None, secrets: list[str]) -> bool:
    """True if `X-Hub-Signature-256` matches the body under any of `secrets`.

    Meta signs with an app secret. Which one (the Meta app secret or the Instagram app
    secret) is not stated clearly for Instagram Login, so both may be configured.
    """
    if not header or not header.startswith("sha256="):
        return False
    got = header.removeprefix("sha256=")
    for secret in secrets:
        if secret and hmac.compare_digest(hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(), got):
            return True
    return False


@dataclass
class Attachment:
    type: str                    # image, ig_post, ig_reel, reel, video, audio, file, story_mention, ...
    url: str | None = None
    title: str | None = None     # ig_post: reported to hold the caption. Confirm on a real payload
    media_id: str | None = None  # ig_post / ig_reel: the shared media's ID, when present
    raw: dict = field(default_factory=dict)
    urls: tuple[str, ...] = ()
    permalink: str = ""

    def candidates(self):
        return tuple(dict.fromkeys(u for u in (self.url, *self.urls) if u))


SHARE_TYPES = ("ig_post", "ig_reel", "reel", "share")


def post_code(url):
    """The shortcode in an Instagram post permalink, independent of query and post/reel alias."""
    try:
        parts = urlsplit(url or "")
        if parts.scheme == "https" and parts.hostname in ("instagram.com", "www.instagram.com", "m.instagram.com"):
            match = re.fullmatch(r"/(?:p|reels?)/([A-Za-z0-9_-]+)/?", parts.path)
            return match[1] if match else None
    except ValueError:
        pass
    return None


@dataclass
class Event:
    sender: str                  # the Instagram-scoped ID (IGSID) of whoever sent it
    recipient: str
    timestamp: int
    mid: str | None = None
    text: str | None = None
    attachments: list[Attachment] = field(default_factory=list)
    quick_reply: str | None = None   # payload of a tapped quick reply
    postback: str | None = None      # payload of a tapped ice breaker or button
    is_echo: bool = False            # sent by our own account
    is_self: bool = False            # dashboard test message
    is_deleted: bool = False
    is_unsupported: bool = False
    kind: str = "message"            # message, postback, read, reaction, other
    ticket: int = 0                  # set when the DM handler queues the event

    @property
    def from_user(self) -> bool:
        """A message a person sent us that should get an answer."""
        return self.kind in ("message", "postback") and not (self.is_echo or self.is_deleted)


def _attachment(a: dict) -> Attachment:
    payload = a.get("payload") or {}
    urls = tuple(u for u in (payload.get("url"), payload.get("media_url"), payload.get("thumbnail_url"),
                              payload.get("permalink")) if isinstance(u, str) and u)
    media_id = (payload.get("ig_post_media_id") or payload.get("reel_video_id")
                or payload.get("ig_reel_media_id") or payload.get("id"))
    return Attachment(a.get("type", ""), next(iter(urls), None), payload.get("title") or payload.get("caption"),
                      str(media_id) if media_id else None, a, urls, next((u for u in urls if post_code(u)), ""))


def _same_share(left, right):
    if left.media_id and right.media_id:
        return left.media_id == right.media_id
    if left.permalink and right.permalink:
        return post_code(left.permalink) == post_code(right.permalink)

    def identity(url):
        # CDN signatures expire. Retain identifying query fields on proxy URLs such as lookaside.
        try:
            u = urlsplit(url)
            host = u.hostname or ""
            if any(host == h or host.endswith("." + h) for h in ("cdninstagram.com", "fbcdn.net", "lookaside.fbsbx.com")):
                params = tuple(sorted((k, v) for k, v in parse_qsl(u.query)
                                      if k not in ("oh", "oe", "ccb") and not k.startswith("_nc_")))
                return host, u.path, params
        except ValueError:
            pass
        return url
    return bool({identity(u) for u in left.candidates()} & {identity(u) for u in right.candidates()})


def attachments(rows):
    """Coalesce only identifiable rich/legacy pairs within this message, preserving post order."""
    out = []
    for row in rows:
        item = _attachment(row)
        for i, other in enumerate(out):
            if (item.type in SHARE_TYPES and other.type in SHARE_TYPES and
                    (item.type in ("share", "reel")) != (other.type in ("share", "reel")) and _same_share(item, other)):
                rich, legacy = (other, item) if item.type in ("share", "reel") else (item, other)
                rich.urls = tuple(dict.fromkeys((*rich.candidates(), *legacy.candidates())))
                rich.permalink = rich.permalink or legacy.permalink
                rich.title = rich.title or legacy.title
                rich.media_id = rich.media_id or legacy.media_id
                out[i] = rich
                break
        else:
            out.append(item)
    return out


def parse_events(payload: dict) -> list[Event]:
    """Every messaging event in one webhook delivery. Non-Instagram objects give none."""
    if payload.get("object") != "instagram":
        return []
    events = []
    for entry in payload.get("entry") or []:
        for m in entry.get("messaging") or []:
            ev = Event(sender=(m.get("sender") or {}).get("id", ""),
                       recipient=(m.get("recipient") or {}).get("id", ""),
                       timestamp=int(m.get("timestamp") or 0))
            if "message" in m:
                msg = m["message"] or {}
                ev.mid = msg.get("mid")
                ev.text = msg.get("text")
                ev.attachments = attachments(msg.get("attachments") or [])
                ev.quick_reply = (msg.get("quick_reply") or {}).get("payload")
                ev.is_echo = bool(msg.get("is_echo"))
                ev.is_self = bool(msg.get("is_self"))
                ev.is_deleted = bool(msg.get("is_deleted"))
                ev.is_unsupported = bool(msg.get("is_unsupported"))
            elif "postback" in m:
                ev.kind = "postback"
                ev.mid = (m["postback"] or {}).get("mid")
                ev.postback = (m["postback"] or {}).get("payload")
                ev.text = (m["postback"] or {}).get("title")
            elif "read" in m:
                ev.kind = "read"
            elif "reaction" in m:
                ev.kind = "reaction"
            else:
                ev.kind = "other"
            events.append(ev)
    return events


class Seen:
    """Message IDs already handled. Meta retries deliveries, so the same mid can arrive twice."""

    def __init__(self, size: int = 5000):
        self.size, self._ids = size, OrderedDict()

    def add(self, key: str | None) -> bool:
        """Record `key`; False if it was already there. Events without an ID always pass."""
        if not key:
            return True
        if key in self._ids:
            return False
        self._ids[key] = None
        if len(self._ids) > self.size:
            self._ids.popitem(last=False)
        return True


# ---------------------------------------------------------------- Send API

def split_text(text: str, limit: int = MAX_TEXT_BYTES) -> list[str]:
    """Split text into messages of at most `limit` UTF-8 bytes, at paragraph, line or word
    breaks where possible. Turkish letters such as ş and ğ take two bytes."""
    def size(s: str) -> int:
        return len(s.encode("utf-8"))

    parts, rest = [], text.strip()
    while size(rest) > limit:
        cut = rest[:limit]                                   # at most `limit` characters
        while size(cut) > limit:
            cut = cut[:-1]
        best = max(cut.rfind("\n\n"), cut.rfind("\n"), cut.rfind(" "))
        if best > len(cut) // 3:
            cut = cut[:best]
        parts.append(cut.strip())
        rest = rest[len(cut):].strip()
    if rest:
        parts.append(rest)
    return parts


class Graph:
    """The few Graph API calls the bot needs, as the bot's own Instagram professional account."""

    def __init__(self, token: str, account: str = "me", version: str = VERSION,
                 timeout: float = 20, *, unified: bool = False):
        import httpx

        if unified and not account.isdecimal():
            raise ValueError("Unified Login requires the Instagram account ID")
        self.account, self.version = account, version
        self.unified = unified
        host = UNIFIED_GRAPH if unified else GRAPH
        self.http = httpx.Client(base_url=f"{host}/{version}", timeout=timeout,
                                 headers={"Authorization": f"Bearer {token}"})

    def _post(self, path: str, body: dict) -> dict:
        r = self.http.post(path, json=body)
        if r.status_code >= 400:
            raise GraphError(r.status_code, r.text)
        return r.json()

    def me(self) -> dict:
        if self.unified:
            r = self.http.get(f"/{self.account}", params={"fields": "id,username"})
        else:
            r = self.http.get("/me", params={"fields": "user_id,username,account_type"})
        if r.status_code >= 400:
            raise GraphError(r.status_code, r.text)
        data = r.json()
        if self.unified:
            return {"user_id": data["id"], "username": data["username"]}
        return data

    def send_text(self, igsid: str, text: str, quick_replies: list[tuple[str, str]] | None = None) -> list[dict]:
        """Send `text`, split to fit. Quick replies (title, payload) go on the last part."""
        parts = split_text(text)
        out = []
        for i, part in enumerate(parts):
            message: dict = {"text": part}
            if quick_replies and i == len(parts) - 1:
                message["quick_replies"] = [{"content_type": "text", "title": t, "payload": p}
                                            for t, p in quick_replies]
            out.append(self._post(f"/{self.account}/messages", {"recipient": {"id": igsid}, "message": message}))
        return out

    def send_image(self, igsid: str, url: str) -> dict:
        """Send an image by public URL (png or jpeg, up to 8 MB)."""
        return self._post(f"/{self.account}/messages", {
            "recipient": {"id": igsid},
            "message": {"attachment": {"type": "image", "payload": {"url": url}}}})

    def typing(self, igsid: str, on: bool = True) -> None:
        """Show the typing indicator. Best effort: a failure here must not stop the reply."""
        try:
            self._post(f"/{self.account}/messages",
                       {"recipient": {"id": igsid}, "sender_action": "typing_on" if on else "typing_off"})
        except GraphError:
            pass

    def subscribe(self, fields: str = "messages,messaging_postbacks") -> dict:
        """Turn on webhook delivery for this account (`/subscribed_apps`)."""
        r = self.http.post(f"/{self.account}/subscribed_apps", params={"subscribed_fields": fields})
        if r.status_code >= 400:
            raise GraphError(r.status_code, r.text)
        return r.json()

    def set_ice_breakers(self, items: list[tuple[str, str]]) -> dict:
        """At most four (question, payload) pairs shown on an empty chat. Not shown on desktop."""
        entry = {"call_to_actions": [{"question": q, "payload": p} for q, p in items[:4]]}
        if self.unified:
            entry["locale"] = "default"
        return self._post(f"/{self.account}/messenger_profile", {
            "platform": "instagram", "ice_breakers": [entry]})


class GraphError(RuntimeError):
    def __init__(self, status: int, body: str):
        super().__init__(f"Graph API {status}: {body[:500]}")
        self.status, self.body = status, body


def long_lived_token(short_token: str, app_secret: str, timeout: float = 20) -> dict:
    """Exchange a short-lived Instagram User token for a 60-day one."""
    import httpx

    r = httpx.get(f"{GRAPH}/access_token", timeout=timeout, params={
        "grant_type": "ig_exchange_token", "client_secret": app_secret, "access_token": short_token})
    if r.status_code >= 400:
        raise GraphError(r.status_code, r.text)
    return r.json()


# ---------------------------------------------------------------- the webhook app

def make_webhook_app(verify_token: str, secrets: list[str], on_event, log_dir: str | Path | None = None,
                     on_receive=None, on_duplicate=None):
    """FastAPI app with `GET /webhook` (Meta's verification) and `POST /webhook` (deliveries).

    `on_event(event)` runs after the 200 has gone back to Meta, once per new message ID.
    `on_receive(event)`, if given, runs for every new event of a delivery before any `on_event`.
    With `log_dir`, each verified delivery is appended to `<log_dir>/YYYY-MM-DD.jsonl`.
    Those files hold people's messages: keep them out of git and delete them after the event.
    """
    from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
    from fastapi.responses import PlainTextResponse

    if not verify_token or not any(secrets):
        raise ValueError("Set a verify token and at least one app secret")
    seen = Seen()
    log_dir = Path(log_dir) if log_dir else None
    app = FastAPI(title="Instagram webhook")

    @app.get("/webhook")
    def verify(request: Request):
        q = request.query_params
        if q.get("hub.mode") == "subscribe" and hmac.compare_digest(q.get("hub.verify_token", ""), verify_token):
            return PlainTextResponse(q.get("hub.challenge", ""))
        raise HTTPException(status_code=403, detail="verification failed")

    @app.post("/webhook")
    async def receive(request: Request, background: BackgroundTasks):
        body = await request.body()
        if not verify_signature(body, request.headers.get("x-hub-signature-256"), secrets):
            raise HTTPException(status_code=401, detail="bad signature")
        try:
            payload = json.loads(body)
        except ValueError:
            raise HTTPException(status_code=400, detail="not JSON")
        if log_dir:
            log_dir.mkdir(parents=True, exist_ok=True)
            with open(log_dir / f"{time.strftime('%Y-%m-%d')}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"received": int(time.time()), "payload": payload}, ensure_ascii=False) + "\n")
        for ev in parse_events(payload):
            if seen.add(ev.mid and (ev.recipient, ev.sender, ev.kind, ev.mid)):
                if on_receive:
                    on_receive(ev)
                background.add_task(on_event, ev)
            elif on_duplicate:
                background.add_task(on_duplicate, ev)
        return PlainTextResponse("EVENT_RECEIVED")

    @app.get("/health")
    def health():
        return {"ok": True}

    return app
