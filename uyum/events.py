"""One JSON line per step on the `reklara` logger (MET-57), tied together by a request ID.

Never pass captions, images, tokens or raw Instagram user IDs here.
"""
from __future__ import annotations

import json
import logging
import uuid
from contextvars import ContextVar

log = logging.getLogger("reklara")
request_id: ContextVar[str] = ContextVar("request_id", default="-")


def new_request() -> str:
    """Start a new request: later `event` calls on this thread carry its ID."""
    rid = uuid.uuid4().hex[:12]
    request_id.set(rid)
    return rid


def event(step: str, **fields) -> None:
    log.info(json.dumps({"req": request_id.get(), "step": step, **fields}, ensure_ascii=False))
