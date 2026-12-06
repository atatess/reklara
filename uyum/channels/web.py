"""The website channel (MET-29): a JSON request from the demo UI in, a JSON reply out.

    POST body: {"caption": "...", "images_b64": ["...", ...], "discount": {...}, "brand": "...",
                "evidence": {...}, "sponsorship_confirmed": true}
"""

from __future__ import annotations

import base64
import io
import tempfile

from .base import ChannelInput, answer, ask_again, handle

MAX_IMAGES = 10   # Instagram carousels hold up to 10 slides

# What of the `/check` reply the browser may see. Probabilities, cost and the backend stay on the
# server: sellers are shown the band (docs/reviewer.md). A new field must be listed here.
RESULT_KEYS = ("decision", "scope", "skipped", "review_reason")
RULE_KEYS = ("rule", "title", "decision", "articles", "card_articles", "evidence", "slide", "reason",
             "explanation", "question", "question_kind", "review_reason", "note", "discount")
SIMILAR_KEYS = ("case_id", "line", "summary", "fix", "date", "articles", "respondent", "meeting",
                "meeting_date", "sanctions", "fine_tl")


def _only(source: dict, keys) -> dict:
    return {k: source[k] for k in keys if k in source}


def _public_rule(rule: dict) -> dict:
    out = _only(rule, RULE_KEYS)
    if "confidence" in rule:
        out["confidence"] = _only(rule["confidence"], ("band", "decision"))
    if "similar_decisions" in rule:
        out["similar_decisions"] = [_only(d, SIMILAR_KEYS) for d in rule["similar_decisions"]]
    if "fix" in rule:
        out["fix"] = _only(rule["fix"], ("caption", "changes", "source"))
        if "recheck" in rule["fix"]:
            out["fix"]["recheck"] = _only(rule["fix"]["recheck"], ("decision", "passes", "failed"))
    return out


def public_result(result: dict | None) -> dict | None:
    if result is None:
        return None
    return _only(result, RESULT_KEYS) | {"rules": [_public_rule(r) for r in result.get("rules", [])]}


def from_payload(payload: dict) -> ChannelInput:
    """Build a ChannelInput. Images are decoded to PNG files; call `cleanup()` when done."""
    from PIL import Image

    inp = ChannelInput(
        channel="web", caption=payload.get("caption") or "", discount=payload.get("discount"),
        evidence=payload.get("evidence"), sponsorship_confirmed=payload.get("sponsorship_confirmed"),
        brand=payload.get("brand") or "", rules=payload.get("rules"), ig_post_id=payload.get("ig_post_id"))
    images = payload.get("images_b64") or []
    if len(images) > MAX_IMAGES:
        raise ValueError(f"En fazla {MAX_IMAGES} görsel gönderilebilir.")
    try:
        for b64 in images:
            raw = base64.b64decode(b64.split(",", 1)[-1], validate=True)
            with Image.open(io.BytesIO(raw)) as original:
                with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                    inp.temp_files.append(tmp.name)
                    original.convert("RGB").save(tmp, format="PNG")
            inp.images.append(inp.temp_files[-1])
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        inp.cleanup()
        raise ValueError("invalid image") from exc
    return inp


def respond(payload: dict, check, reply_to: str | None = None) -> dict:
    """One round of the website chat: the reply as a dict. With `reply_to`, the payload's
    `answer` is first stored as the answer to that open discount question."""
    inp = from_payload(payload)
    try:
        error = answer(inp, reply_to, payload.get("answer", "")) if reply_to else None
        reply = ask_again(error, reply_to) if error else handle(inp, check)
        # `discount`: the client sends the form back next time
        return reply.to_dict() | {"result": public_result(reply.result), "discount": inp.discount}
    finally:
        inp.cleanup()
