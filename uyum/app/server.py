"""The single process: the Instagram webhook, the web pages and `/check` in one app, with one loaded reviewer.

The DM and the web pages call the checker directly, through the same gate as `/check`. Web results
live in `webui.MemoryStore` until the SQLite store exists.
"""
from __future__ import annotations

import contextvars
import hashlib
import hmac
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from .. import events, webui
from .. import instagram as ig
from ..budget import Budget
from ..channels import voice
from ..instagram_checks import QUIET_SECONDS, InstagramChecks
from ..serve import check_payload, gated, make_app

def logged(run):
    """`run` with one summary line per check: bands, time and cost."""
    def check(*args, **kwargs):
        t0 = time.time()
        result = run(*args, **kwargs)
        events.event("check", decision=result.get("decision"),
                     rules={r["rule"]: r["decision"] for r in result.get("rules", [])},
                     seconds=round(time.time() - t0, 2), cost_usd=result.get("cost_usd"))
        return result

    return check


class _Done:
    def __init__(self, result: dict):
        self.result = result

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        return self.result


CHECK_SECONDS = 90          # how long the DM waits for one check, queueing included


class LocalChecker:
    """Stands where `InstagramChecks` expects an HTTP client for `/check`, without the HTTP."""

    def __init__(self, run, seconds: float = CHECK_SECONDS):
        self.run, self.seconds = run, seconds
        self.pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="check")

    def post(self, path: str, json: dict) -> _Done:
        # A check that overruns keeps its thread until the model call's own timeout ends it.
        job = self.pool.submit(contextvars.copy_context().run, check_payload, self.run, json)
        try:
            return _Done(job.result(timeout=self.seconds))
        except Exception as exc:  # over HTTP this would be an error status; the DM answers with its fallback
            job.cancel()                 # still queued: do not pay for an answer nobody waits for
            events.event("check_error", error=type(exc).__name__)
            raise ValueError("check failed") from exc


def dm_handler(checks: InstagramChecks, graph, secret: str):
    """What runs for each webhook event, after Meta has had its 200."""
    def on_event(ev: ig.Event, duplicate=False) -> None:
        if not ev.from_user or ev.is_self or not ev.sender:
            return
        events.new_request()
        t0 = time.time()
        seller = hmac.new(secret.encode(), ev.sender.encode(), hashlib.sha256).hexdigest()[:10]
        events.event("dm_received", seller=seller, kind=ev.kind, text=bool(ev.text),
                     attachments=[a.type for a in ev.attachments])
        try:
            reply = checks.deliver(ev, graph, duplicate)
            if reply is None:
                return
            events.event("dm_sent", seconds=round(time.time() - t0, 2))
        except Exception as exc:  # the message may hold the seller's words: log the type only
            events.event("dm_error", error=type(exc).__name__, status=getattr(exc, "status", None))

    return on_event


def build(checker, *, api_key: str, verify_token: str, secrets: list[str], graph, media: httpx.Client,
          ember=voice.reply, budget: Budget | None = None, quiet: float = QUIET_SECONDS, whisper_model=None, inspector=None, login=None):
    """The whole app. `graph` sends the replies; `media` downloads attachments."""
    if not api_key:
        raise ValueError("Set a /check key: every check is paid")
    app = make_app(checker, api_key=api_key)
    app.router.routes = [r for r in app.router.routes          # nothing here is for the public to browse
                         if getattr(r, "path", "") not in ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")]
    checks = InstagramChecks(LocalChecker(logged(gated(checker))), media, whisper_model, ember=ember,
                             quiet=quiet, budget=budget, inspector=inspector, login=login)
    secret = next((s for s in secrets if s), "")
    handler = dm_handler(checks, graph, secret)
    hook = ig.make_webhook_app(verify_token, secrets, handler, on_receive=checks.add,
                               on_duplicate=lambda ev: handler(ev, duplicate=True))
    if login:
        login.mount(app)
    app.router.routes.extend(r for r in hook.router.routes if getattr(r, "path", "") == "/webhook")
    webui.mount_api(app, logged(gated(checker)))      # the pages' API, behind the same gate as the DM
    webui.mount_pages(app)                            # last: the pages, /assets and the error pages
    return app
