"""A minimal OpenRouter chat client (no SDK). The key comes from OPENROUTER_API_KEY or OPENROUTER_KEY_FILE."""
from __future__ import annotations

import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from .. import events

URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "meta/muse-ember"
# Over 200K input tokens Ember bills the whole request at three times the price (docs/dm-workflow-spec.md).
MAX_INPUT_TOKENS = int(os.environ.get("EMBER_MAX_INPUT_TOKENS") or 180_000)
IMAGE_TOKENS, OVERHEAD_TOKENS = 2000, 600


def api_key() -> str:
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ["OPENROUTER_API_KEY"].strip()
    return Path(os.environ["OPENROUTER_KEY_FILE"]).read_text(encoding="utf-8").strip()


class ModelError(RuntimeError):
    """The model gave no answer: a timeout, an HTTP error or a refused request."""


def estimate_tokens(messages) -> int:
    """The input size, estimated on the high side: 2 characters a token, plus a flat count per image."""
    chars = images = media_tokens = 0
    for m in messages:
        content = m.get("content") or ""
        for part in [{"text": content}] if isinstance(content, str) else content:
            if part.get("type") == "image_url":
                images += 1
            elif part.get("type") == "video_url":
                media_tokens += 24_000   # bounded 90 s clips
            elif part.get("type") == "input_audio":
                media_tokens += 3_000
            else:
                chars += len(part.get("text") or "")
    return chars // 2 + images * IMAGE_TOKENS + media_tokens + OVERHEAD_TOKENS


def _log(model, effort, seconds, attempt, usage=None, provider=None, error=None):
    """What a call used. Never the messages or the reply."""
    usage = usage or {}
    events.event("model_call", model=model, effort=effort, provider=provider, seconds=round(seconds, 2),
                 attempts=attempt + 1, prompt_tokens=usage.get("prompt_tokens"),
                 cached_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                 completion_tokens=usage.get("completion_tokens"),
                 reasoning_tokens=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                 cost_usd=usage.get("cost"), error=error)


def chat(messages, model=MODEL, effort="low", key=None, max_tokens=32000, retries=4, timeout=600,
         response_format=None) -> dict:
    """One completion. Returns {"text", "usage", "seconds"} or {"error"}."""
    if model.startswith("meta/muse-ember") and (size := estimate_tokens(messages)) > MAX_INPUT_TOKENS:
        return {"error": f"input too large: about {size} tokens, limit {MAX_INPUT_TOKENS}"}
    body = {"model": model, "messages": messages, "reasoning": {"effort": effort, "exclude": True},
            "max_tokens": max_tokens, "usage": {"include": True}}
    if response_format:
        body["response_format"] = response_format
    data = json.dumps(body).encode()
    key = key or api_key()
    for attempt in range(retries):
        t0 = time.time()
        try:
            req = urllib.request.Request(URL, data=data, method="POST", headers={
                "Authorization": f"Bearer {key}", "Content-Type": "application/json", "X-Title": "bench"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                out = json.loads(resp.read())
            if "choices" not in out:
                raise RuntimeError(json.dumps(out)[:300])
            msg = out["choices"][0].get("message") or {}
            _log(model, effort, time.time() - t0, attempt, out.get("usage") or {}, out.get("provider"))
            return {"text": msg.get("content") or "", "usage": out.get("usage") or {}, "seconds": time.time() - t0}
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, RuntimeError, ConnectionError) as e:
            detail = e.read().decode()[:300] if isinstance(e, urllib.error.HTTPError) else str(e)[:300]
            if isinstance(e, urllib.error.HTTPError) and e.code in (400, 401, 402, 403):
                _log(model, effort, time.time() - t0, attempt, error=f"HTTP {e.code}")
                return {"error": f"HTTP {e.code}: {detail}"}
            if attempt == retries - 1:
                _log(model, effort, time.time() - t0, attempt, error=type(e).__name__)
                return {"error": detail}
            time.sleep(2 ** attempt * 3)
        except (http.client.HTTPException, ValueError) as e:
            # A cut-off or non-JSON answer was probably generated and charged: do not pay for it again.
            _log(model, effort, time.time() - t0, attempt, error=type(e).__name__)
            return {"error": f"{type(e).__name__}: {str(e)[:200]}"}


def json_object(text: str):
    """The first JSON object in a reply, or None."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
