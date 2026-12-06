"""The Reklara web app (MET-10): pages, static files and the small API the pages call.

    from uyum import webui
    webui.mount_api(app, checker.check)   # POST /api/chat, GET /api/results/{token}, POST /api/feedback
    webui.mount_pages(app)                # /, /kontrol, /gecmis, /kurallar, /karsilastir, /r/{token}, error pages

The pages are plain files in `web/` with no build step, so the server only needs Python.
`mount_api` follows the routes and limits in docs/backend.md. Results are kept in memory here; the
`store` argument takes anything with `put(dict) -> token` and `get(token) -> dict | None`, so the
SQLite store of MET-57 can replace it without touching the pages. docs/web.md has the contract.
"""

# No `from __future__ import annotations` here: FastAPI has to see the real `Request` class in the
# route signatures, and that name is imported inside the functions below.
import hashlib
import json
import os
import re
import secrets
import threading
import time
from collections import deque
from concurrent.futures import Future
from pathlib import Path

from .channels import questions as Q
from .channels import web as web_channel

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
# Paths the single-page app owns. The server returns the same shell for each; the page reads the URL.
APP_PATHS = ("/kontrol", "/gecmis", "/kurallar", "/karsilastir", "/r/{token}")
PAGES = {"/": "index.html", "/gizlilik": "gizlilik.html", "/cevrimdisi": "offline.html"}
ROOT_FILES = ("favicon.svg", "site.webmanifest", "robots.txt", "og.png", "apple-touch-icon.png", "sw.js")
# Requests under these prefixes belong to the host app (docs/backend.md) or are data: errors stay JSON.
NOT_PAGES = ("/api/", "/assets/", "/check", "/webhook", "/health")

MAX_BODY = 15 * 1024 * 1024          # docs/backend.md: 15 MB per upload
MAX_CAPTION = 10_000                 # docs/backend.md: 10,000 characters of seller text per check
CHECKS_PER_HOUR = 10                 # per client; REKLARA_WEB_CHECKS_PER_HOUR
CHECKS_PER_DAY = 2000                # for everyone; REKLARA_WEB_CHECKS_PER_DAY
RESULT_TTL = 14 * 24 * 3600
CHAT_KEYS = ("caption", "images_b64", "discount", "evidence", "sponsorship_confirmed", "brand", "answer")
FEEDBACK_REASONS = ("false_flag", "missed", "unrelated")
NO_STORE = {"Cache-Control": "no-store"}
# no-referrer: a page under /r/<token> would otherwise send its address, token included, with every
# request for its scripts and images, and a proxy's error log keeps request headers.
PAGE_HEADERS = {"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer"}


def _setting(name: str, default: int) -> int:
    """A number from the environment, read when it is used: `python -m uyum.app` loads `.env` after
    this module is imported."""
    return int(os.environ.get(name) or default)


# --- names ---------------------------------------------------------------------------------------
# The pages show what a Board decision was about, never who it was about: many respondents are
# private people. The name is taken out of every text of a similar decision before it is sent.
NAME_KEYS = ("respondent", "line")
HIDDEN = "[gizlendi]"                # the pages draw this as a redaction bar
_WORD = re.compile(r"[^\W\d_]+")
_HANDLE = re.compile(r"[\"“”'‘’«]([^\"“”'‘’«»]{2,60})[\"“”'‘’»](?=\s+(?:kullanıcı\s+(?:isimli|adlı|adıyla|adı\s+ile)|"
                     r"(?:isimli|adlı)\s+(?:hesap|sayfa|kanal|profil|satıcı|mağaza)))", re.IGNORECASE)
_ADDRESS = re.compile(r"https?://\S+|www\.\S+|@[\w.]+|(?<![\w.@])(?:[\w-]+\.)+(?:com|net|org|info|biz|shop|store|"
                      r"online|site|xyz|app|io|me|co|tr)\b(?:/\S*)?", re.IGNORECASE)
_PLATFORM = re.compile(r"(?:https?://)?(?:www\.)?(?:instagram|facebook|youtube|tiktok|twitter|x|linkedin|google|"
                       r"whatsapp|telegram|sahibinden|trendyol|hepsiburada|n11)\.com(?:\.tr)?/?", re.IGNORECASE)
_ACCOUNT = re.compile(r"([\"“”'‘’«])[a-z0-9._]{4,40}([\"“”'‘’»])")      # a quoted account name: one word, lower case
_OWNER = re.compile(re.escape(HIDDEN) + r"\s+(?:isimli|adlı)\s+(şahsa|kişiye|firmaya|şirkete)\s+ait", re.IGNORECASE)
_RUN = re.compile(r"(?:" + re.escape(HIDDEN) + r"[\s.,]*){2,}")
# Words of a company or professional name that say nothing about who it is.
_GENERIC = frozenset("""
    ticaret sanayi limited şirketi şirket anonim ltd şti inşaat turizm gıda tekstil sağlık hizmetleri hizmet
    pazarlama dış kozmetik bilişim elektronik otomotiv reklam medya danışmanlık eğitim yayıncılık iletişim
    teknoloji enerji lojistik market mağaza mağazacılık online internet sitesi adresli instagram facebook
    youtube tiktok hesabı isimli adlı şahıs firma firması uzm doç prof ecz dyt psk özel merkezi kliniği
    güzellik salonu ürünleri ithalat ihracat tic san ve ile
""".split())


def _fold(text: str) -> str:
    """Lower case the Turkish way, without changing the length of the text."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def redact(text, respondent: str | None):
    """`text` without the name of the party in a Board decision, and without account names."""
    if not isinstance(text, str) or not text:
        return text
    text = text.replace("[hesap]", HIDDEN)                              # `similar._summary` marks accounts so
    text = _ADDRESS.sub(lambda m: m.group(0) if _PLATFORM.fullmatch(m.group(0)) else HIDDEN, text)
    text = _HANDLE.sub(lambda m: m.group(0).replace(m.group(1), HIDDEN), text)
    text = _ACCOUNT.sub(lambda m: m.group(1) + HIDDEN + m.group(2), text)
    names = {w for w in _WORD.findall(_fold(respondent or "")) if len(w) >= 3 and w not in _GENERIC}
    if names:
        folded, out, last = _fold(text), [], 0
        for m in _WORD.finditer(folded):
            # A name is written with a capital. "ALAN" the surname goes, "yer alan" stays.
            if m.group(0) in names and text[m.start()].isupper():
                out += [text[last:m.start()], HIDDEN]
                last = m.end()
        text = "".join(out) + text[last:]
    text = _RUN.sub(HIDDEN + " ", text).replace(HIDDEN + " '", HIDDEN + "'").replace(HIDDEN + " ’", HIDDEN + "’")
    text = _OWNER.sub(lambda m: f"Bir {m.group(1).lower()} ait", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def _public(result: dict) -> dict:
    """The check result as the pages get it.

    `channels.web.public_result` keeps probabilities, cost and the backend on the server. Here the
    names of the parties in the similar Board decisions are taken out too.
    """
    out = web_channel.public_result(result)
    for shown, full in zip(out["rules"], result.get("rules", [])):
        similar = full.get("similar_decisions") or []
        names = " ".join(str(d.get("respondent") or "") for d in similar)
        for key in ("reason", "explanation", "note", "review_reason", "question"):
            if names.strip() and isinstance(shown.get(key), str):
                shown[key] = redact(shown[key], names)
        if shown.get("similar_decisions"):
            shown["similar_decisions"] = [
                {k: redact(v, d.get("respondent")) if k in ("summary", "fix") else v
                 for k, v in d.items() if k not in NAME_KEYS}
                for d in shown["similar_decisions"]]
    return out


def public_reply(reply: dict) -> dict:
    """A chat reply as the pages get it: `_public` result, and no respondent names in the text."""
    out = dict(reply)
    if out.get("result"):
        out["result"] = _public(out["result"])
    out["similar"] = None
    if out.get("text"):
        blocks = out["text"].split("\n\n")
        out["text"] = "\n\n".join(b for b in blocks if not b.startswith("Benzer karar:"))
    return out


# --- the store and the limits --------------------------------------------------------------------

class MemoryStore:
    """Results under a random token, for at most `ttl` seconds. Lost on restart; fine for the prototype."""

    def __init__(self, limit: int = 2000, ttl: float = RESULT_TTL):
        self._items: dict[str, tuple[float, dict]] = {}
        self._limit, self._ttl = limit, ttl
        self._lock = threading.Lock()

    def put(self, item: dict) -> str:
        token = secrets.token_urlsafe(12)
        now = time.time()
        with self._lock:
            for key in [k for k, (born, _) in self._items.items() if now - born > self._ttl]:
                del self._items[key]
            if len(self._items) >= self._limit:
                oldest = sorted(self._items, key=lambda k: self._items[k][0])[: self._limit // 10 or 1]
                for key in oldest:
                    del self._items[key]
            self._items[token] = (now, item)
        return token

    def get(self, token: str) -> dict | None:
        with self._lock:
            found = self._items.get(token)
            if found and time.time() - found[0] > self._ttl:
                del self._items[token]
                return None
        return found[1] if found else None


class RateLimit:
    """docs/backend.md: at most `limit` checks per client in a sliding hour, and `daily` checks for
    everyone in a sliding day. Each image of a post is one check."""

    def __init__(self, limit: int | None = None, window: float = 3600.0, daily: int | None = None):
        self.limit = _setting("REKLARA_WEB_CHECKS_PER_HOUR", CHECKS_PER_HOUR) if limit is None else limit
        self.daily = _setting("REKLARA_WEB_CHECKS_PER_DAY", CHECKS_PER_DAY) if daily is None else daily
        self.window = window
        self._hits: dict[str, deque] = {}
        self._day: deque = deque()
        self._calls = 0
        self._lock = threading.Lock()

    def take(self, client: str, cost: int = 1, now: float | None = None) -> tuple[int, str]:
        """(0, "") if the client may run `cost` checks now, and they are counted. Otherwise the seconds
        until it may, and which limit is in the way: "rate_limited" (its hour) or "daily_limit"."""
        now = time.time() if now is None else now
        cost = max(1, min(cost, self.limit))
        with self._lock:
            self._calls += 1
            if self._calls % 256 == 0:      # forget clients whose checks have all left the window
                for key in [k for k, hits in self._hits.items() if not hits or now - hits[-1] > self.window]:
                    del self._hits[key]
            while self._day and now - self._day[0] > 86400:
                self._day.popleft()
            hits = self._hits.setdefault(client, deque())
            while hits and now - hits[0] > self.window:
                hits.popleft()
            short = len(hits) + cost - self.limit
            if short > 0:
                return max(1, int(self.window - (now - hits[short - 1])) + 1), "rate_limited"
            short = len(self._day) + cost - self.daily
            if short > 0:
                oldest = self._day[min(short, len(self._day)) - 1] if self._day else now
                return max(1, int(86400 - (now - oldest)) + 1), "daily_limit"
            hits.extend([now] * cost)
            self._day.extend([now] * cost)
            return 0, ""

    def wait(self, client: str, now: float | None = None, cost: int = 1) -> int:
        """0 if the client may check now (and the check is counted), else seconds until it may."""
        return self.take(client, cost, now)[0]


class _Limited(Exception):
    """A limit is in the way; `wait` is the seconds until the next check, `code` names the limit."""

    def __init__(self, wait: int, code: str):
        super().__init__(code)
        self.wait, self.code = wait, code


class BodyLimit:
    """ASGI middleware: refuse a request body over the limit before it is read into memory."""

    def __init__(self, app, limit: int | None = None, prefix: str = "/api/"):
        self.app, self.limit, self.prefix = app, limit, prefix

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH") \
                or not scope["path"].startswith(self.prefix):
            return await self.app(scope, receive, send)
        from fastapi import HTTPException      # FastAPI's own class: its body parser lets that one through
        from starlette.responses import JSONResponse

        limit = MAX_BODY if self.limit is None else self.limit
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            return await JSONResponse({"detail": "too_large"}, status_code=413, headers=NO_STORE)(scope, receive, send)
        seen = 0

        async def counted():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body") or b"")
                if seen > limit:        # a body sent in chunks with no length
                    raise HTTPException(status_code=413, detail="too_large")
            return message

        return await self.app(scope, counted, send)


# The discount form the page sends back between rounds (`uyum.discount.DiscountForm`, as JSON).
_FORM = {"price_before": (int, float), "lowest_price_10d": (int, float), "discounted_price": (int, float),
         "discount_percent": (int, float), "stock_quantity": (int, float), "start_date": str, "end_date": str,
         "channel": str, "excluded": list, "limited_stock": bool, "perishable_or_service": bool}


def _bad_request(payload: dict) -> str:
    """The error code for a payload the pages would never send, or "" when it is fine."""
    caption, images = payload.get("caption") or "", payload.get("images_b64") or []
    if not isinstance(caption, str) or not isinstance(images, list) or not all(isinstance(i, str) for i in images):
        return "bad_request"
    if len(caption) > MAX_CAPTION:
        return "too_long"
    for key, kind in (("answer", str), ("brand", str), ("discount", dict), ("evidence", dict)):
        if payload.get(key) is not None and not isinstance(payload[key], kind):
            return "bad_request"
    if payload.get("sponsorship_confirmed") not in (None, True, False):
        return "bad_request"
    reply_to = payload.get("reply_to")
    if reply_to and (not isinstance(reply_to, str) or reply_to not in Q.QUESTIONS):
        return "bad_request"
    form = payload.get("discount") or {}
    for key, value in form.items():
        kind = _FORM.get(key)
        if kind is None or (value is not None and (not isinstance(value, kind) or (kind is not bool and value is True))):
            return "bad_request"
    if not all(isinstance(x, str) for x in form.get("excluded") or []):
        return "bad_request"
    try:                                  # the same reading of the form the chat does next
        Q.next_question(caption, payload.get("discount"))
    except Exception:
        return "bad_request"
    return ""


# --- the routes ----------------------------------------------------------------------------------

def mount_api(app, check, store=None, limit: RateLimit | None = None, feedback_path: str | Path | None = None):
    """Add the routes the pages call. `check` has the signature of `Checker.check`.

    The client address is `request.client.host`: behind a proxy, run uvicorn with `--proxy-headers`
    and `--forwarded-allow-ips` set to the proxy, or every visitor shares one limit.
    """
    from fastapi import Body, HTTPException, Request
    from fastapi.encoders import jsonable_encoder
    from fastapi.responses import JSONResponse

    from . import rules as R

    store = store or MemoryStore()
    limit = limit or RateLimit()
    feedback_path = Path(feedback_path or os.environ.get("REKLARA_FEEDBACK_FILE", "runs/web_feedback.jsonl"))
    feedback_lock = threading.Lock()
    # One process serves the site. Only a digest and the public response survive a round.
    rounds = {}
    rounds_lock = threading.Lock()
    app.add_middleware(BodyLimit)

    def refuse(status: int, code: str, **headers):
        return HTTPException(status_code=status, detail=code, headers=NO_STORE | headers)

    @app.post("/api/chat")
    def chat(request: Request, payload: dict = Body(...)):
        code = _bad_request(payload)
        if code:
            raise refuse(400, code)
        client = request.client.host if request.client else "unknown"
        request_id = payload.get("request_id")
        resume_only = payload.get("resume_only", False)
        if not isinstance(resume_only, bool) or (resume_only and not request_id):
            raise refuse(400, "bad_request")
        if request_id is None:  # older clients
            response, _ = run_round(client, payload)
            return response
        if not isinstance(request_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", request_id):
            raise refuse(400, "bad_request")
        key = (client, request_id)
        inputs = {k: payload[k] for k in (*CHAT_KEYS, "reply_to") if k in payload}
        digest = hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()).digest()
        with rounds_lock:
            now = time.monotonic()
            for old in [k for k, (_, _, expiry) in rounds.items() if expiry <= now]:
                del rounds[old]
            existing = rounds.get(key)
            if existing is None and not resume_only:
                future = Future()
                rounds[key] = (digest, future, float("inf"))
            elif existing is not None:
                saved_digest, future, _ = existing
                if digest != saved_digest:
                    raise refuse(409, "request_conflict")
        if existing is not None:
            response = future.result()
            if resume_only and response.status_code >= 500:
                raise refuse(409, "round_failed")
            return response
        if resume_only:
            # A free question can be reconstructed even after a process restart. Stop at
            # counted_check if answering would start new billable work.
            response, _ = run_round(client, payload, resume_only=True)
            return response
        state = {"counted": False}
        keep = False
        try:
            response, keep = run_round(client, payload, state=state)
        except BaseException:
            # Wake joiners even if the model or result store failed. Only a round that reached the
            # check was charged, so only that one stays failed: an uncharged one is dropped and a
            # retry with the same request_id runs fresh instead of being refused as round_failed.
            response = JSONResponse({"detail": "server_error"}, status_code=500, headers=NO_STORE)
            keep = state["counted"]
            raise
        finally:
            with rounds_lock:
                future.set_result(response)
                if keep:
                    rounds[key] = (digest, future, time.monotonic() + 600)
                else:  # a free question, invalid input or a rate limit can safely be retried
                    del rounds[key]
        return response

    def run_round(client, payload, resume_only=False, state=None):
        """One round of the chat. `state["counted"]` tells the caller, even when this raises, whether
        the round reached the check and was charged."""
        reply_to = payload.get("reply_to") or None
        slides = len(payload.get("images_b64") or []) or 1
        state = {"counted": False} if state is None else state

        def counted_check(**kwargs):
            """A question round costs nothing. A round that runs the check counts towards the limits:
            once per image, taken together before the first one is checked."""
            if not state["counted"]:
                if resume_only:
                    raise refuse(409, "round_unknown")
                wait, which = limit.take(client, slides)
                if wait:
                    raise _Limited(wait, which)
                state["counted"] = True
            return check(**kwargs)

        started = time.perf_counter()
        try:
            reply = web_channel.respond({k: payload[k] for k in CHAT_KEYS if k in payload}, counted_check, reply_to)
        except _Limited as exc:
            return JSONResponse({"detail": exc.code}, status_code=429,
                                headers=NO_STORE | {"Retry-After": str(exc.wait)}), state["counted"]
        except ValueError as exc:
            code = "too_many_images" if "En fazla" in str(exc) else "invalid_image" if "image" in str(exc) else "bad_request"
            return JSONResponse({"detail": code}, status_code=400, headers=NO_STORE), state["counted"]
        reply = jsonable_encoder(public_reply(reply))       # the form holds dates
        if reply.get("result"):
            reply["latency_ms"] = int((time.perf_counter() - started) * 1000)   # shown as "Kontrol tamamlandı · 12 sn"
            reply["token"] = store.put({"caption": payload.get("caption") or "", "reply": reply,
                                        "has_images": bool(payload.get("images_b64")),
                                        "created": int(time.time())})
        return JSONResponse(reply, headers=NO_STORE), state["counted"]

    @app.get("/api/results/{token}")
    def result(token: str):
        item = store.get(token)
        if not item:
            raise refuse(404, "gone")
        return JSONResponse(item, headers=NO_STORE)

    @app.post("/api/feedback")
    def feedback(payload: dict = Body(...)):
        """"Bu sonuç yanlış mı?": one line per report. The line holds the reason and the bands of the
        result. It holds no caption, no image, no free text and no token that could open the result."""
        reason = payload.get("reason")
        if reason not in FEEDBACK_REASONS:
            raise refuse(400, "bad_request")
        token, rule = payload.get("token"), payload.get("rule")
        line = {"t": int(time.time()), "reason": reason, "rule": rule if rule in R.RULES else ""}
        item = store.get(token) if isinstance(token, str) else None
        if item:
            found = item["reply"].get("result") or {}
            line["decision"] = item["reply"].get("decision")
            line["rules"] = {r["rule"]: r["decision"] for r in found.get("rules", [])}
        elif isinstance(token, str) and re.fullmatch(r"ornek-[a-z]{1,20}", token):
            line["example"] = token[6:]
        with feedback_lock:
            feedback_path.parent.mkdir(parents=True, exist_ok=True)
            with feedback_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
        return {"ok": True}

    return app


def mount_pages(app, web_dir: str | Path = WEB_DIR):
    """Serve the pages in `web/`. A browser that asks for a page that fails gets the designed error
    pages; every other error is left to the handlers the app had before."""
    from fastapi import Request
    from fastapi.exception_handlers import http_exception_handler
    from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
    from fastapi.staticfiles import StaticFiles
    from starlette.exceptions import HTTPException as StarletteHTTPException

    web_dir = Path(web_dir)
    before_http = app.exception_handlers.get(StarletteHTTPException)
    before_crash = app.exception_handlers.get(Exception)

    def page(name: str, status: int = 200):
        return FileResponse(web_dir / name, status_code=status, media_type="text/html; charset=utf-8", headers=PAGE_HEADERS)

    def serve_page(name: str):
        def handler():      # no arguments: FastAPI would read a `name` argument from the query string
            return page(name)
        return handler

    def serve_file(name: str):
        def handler():
            return FileResponse(web_dir / name, headers={"Cache-Control": "no-cache"})
        return handler

    async def earlier(handler, request, exc):
        """Call a handler the app had before this module was mounted; it may be sync or async."""
        out = handler(request, exc)
        return await out if hasattr(out, "__await__") else out

    def wants_page(request: Request) -> bool:
        return (request.method in ("GET", "HEAD") and not request.url.path.startswith(NOT_PAGES)
                and "text/html" in request.headers.get("accept", ""))

    class Assets(StaticFiles):
        """There is no build step and no file hashes, so code and data are revalidated on every load
        (a `git pull` shows at once). Fonts and images may be kept for a week."""

        async def get_response(self, path, scope):
            response = await super().get_response(path, scope)
            fresh = path.endswith((".js", ".css", ".json"))
            response.headers["Cache-Control"] = "no-cache" if fresh else "public, max-age=604800"
            return response

    app.mount("/assets", Assets(directory=web_dir / "assets"), name="assets")
    for path, name in PAGES.items():
        app.add_api_route(path, serve_page(name), methods=["GET"], include_in_schema=False)
    for path in APP_PATHS:
        app.add_api_route(path, serve_page("app.html"), methods=["GET"], include_in_schema=False)

    @app.get("/kontrol/{check_id}", include_in_schema=False)
    def local_check(check_id: str):
        # The browser owns check history. Only its generated base36 IDs and the three demos
        # can be served here; a well-formed ID absent from this browser gets its local empty state.
        # New IDs are 13 characters, but IDs saved before that can be as short as 9.
        if re.fullmatch(r"[a-z0-9]{9,13}|ornek-(mum|sabun|saat)", check_id):
            return page("app.html")
        raise StarletteHTTPException(404)
    for name in ROOT_FILES:
        if (web_dir / name).exists():
            app.add_api_route(f"/{name}", serve_file(name), methods=["GET"], include_in_schema=False)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if wants_page(request):
            if exc.status_code == 404:
                return page("404.html", 404)
            if exc.status_code >= 500:
                return page("500.html", exc.status_code)
        return await earlier(before_http or http_exception_handler, request, exc)

    @app.exception_handler(Exception)
    async def crash(request: Request, exc: Exception):
        if wants_page(request):
            return page("500.html", 500)
        if before_crash:
            return await earlier(before_crash, request, exc)
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "server_error"}, status_code=500, headers=NO_STORE)
        return PlainTextResponse("Internal Server Error", status_code=500)

    return app
