"""`Checker` wraps the model for the product; `make_app` exposes it over HTTP.

    POST /check  {"text": "...", "ocr_text": "...", "image_b64": "...", "medium": "Instagram"}

Without `rules`, only the rules that apply to the ad are routed (see `uyum.routing`); the
rest are listed under `skipped`. `ocr_text` is the writing in the image ("" if none).
Send `sponsorship_confirmed: false` for a brand's own ad, so the disclosure rule is skipped.

For discount ads, send the campaign form as `discount` (see `uyum.discount.DiscountForm`).
`indirim_fiyat` is then decided by the Article 14 checks. Without the form the model judges
what the ad shows.

A "fix" on a discount or influencer-disclosure rule also carries `fix`: a corrected caption from a
template and the result of checking it again (see `uyum.fixtext`). Pass `brand` for the handle in
"#reklam @brand".

Every rule that is not "publish" also carries `similar_decisions`: up to three past Board decisions
on the same rule family, closest first (see `uyum.similar`).
"""


import base64
import io
import json
import tempfile
import threading
from pathlib import Path
import time

from . import discount as D
from . import fixtext as F
from . import metrics
from . import model as M
from . import routing
from . import similar as S
from .rag.llm import ModelError
from .rules import RULES
from .policy import overall

EVIDENCE_REQUEST = {
    "indirim_fiyat": "Kampanya tarihlerini ve ilgili satış kanalının tarihli fiyat kayıtlarını iletin.",
    "ispat": "İddiayı destekleyen tarihli kanıtları iletin.",
    "ortulu_reklam": "Gönderinin ticari ilişki ve sponsorluk bağlamını iletin.",
    "sunum": "Reklamın yayımlanacağı boyuttaki görselini iletin.",
}
UNVERIFIED_PRICE = D.UNVERIFIED_PRICE


class Checker:
    def __init__(self, model, processor, config: dict | str, rules: list[str] | None = None):
        if isinstance(config, str):
            with open(config, encoding="utf-8") as f:
                config = json.load(f)
        self.model, self.processor = model, processor
        self.cfg = config["rules"]
        self.rules = rules or [r for r in self.cfg if r in RULES and r != "genel"]

    def check(self, text: str = "", image: str | None = None, medium: str = "",
              description: str = "", rules: list[str] | None = None,
              evidence: dict[str, str] | None = None, sponsorship_confirmed: bool | None = None,
              discount: D.DiscountForm | dict | None = None, ocr_text: str | None = None,
              brand: str = "") -> dict:
        selected = rules is not None  # an explicit selection is routed as asked
        rules = rules if selected else self.rules
        if not rules or any(r not in RULES or r not in self.cfg for r in rules):
            raise ValueError("Select one or more configured rules")
        evidence = evidence or {}
        if isinstance(discount, dict):
            discount = D.DiscountForm.from_dict(discount)
        written = "\n".join(x.strip() for x in (text, ocr_text or "") if x.strip())
        complete = bool(written) and (not image or ocr_text is not None)
        examples, results, skipped = [], {}, []
        t0 = time.time()
        for rule in dict.fromkeys(rules):
            card = RULES[rule]
            record = evidence.get(rule, "").strip()
            if not selected:
                reason = routing.skip_reason(rule, written, complete, bool(image), sponsorship_confirmed,
                                             bool(record), rule == "indirim_fiyat" and discount is not None)
                if reason:
                    skipped.append({"rule": rule, "reason": reason})
                    continue
            result = {"rule": rule, "title": card["title"], "articles": [],
                      "card_articles": [f"Madde {a}" for a in card["card_articles"]],
                      "evidence": card["evidence"], "decision": "escalate", "p_violation": None}
            results[rule] = result
            if rule == "indirim_fiyat" and discount is not None:
                if not written:
                    result["review_reason"] = "Reklamdaki tüm yazıları (görseldekiler dahil) metin olarak iletin."
                    continue
                report = D.check(written, discount)
                failed = [c["article"] for c in report["checks"] if c["ok"] is False]
                result.update(decision=report["decision"], discount=report,
                              articles=[f"Madde {a}" for a in dict.fromkeys(failed)])
                continue
            # The model judges what a discount ad shows; other records need a person.
            if card["evidence"] == "records" and rule != "indirim_fiyat":
                result["review_reason"] = ("Sunulan kayıtlar uzman incelemesi gerektirir." if record else
                                           EVIDENCE_REQUEST.get(rule, "İlgili kayıtları iletin."))
                continue
            if (rule == "ortulu_reklam" and (sponsorship_confirmed is not True or not record)) or (rule == "sunum" and not image):
                result["review_reason"] = EVIDENCE_REQUEST[rule]
                continue
            if not image and not written:
                result["review_reason"] = "Reklam metnini veya görselini iletin."
                continue
            examples.append({"rule": rule, "ad_text": text, "ocr_text": (ocr_text or "").strip(),
                             "image": image, "medium": medium,
                             "ad_description": (record + " " + description).strip()})
        if examples:
            margins = M.score(self.model, self.processor, examples, batch_size=1, max_length=6144, progress=False)
            for ex, margin in zip(examples, margins, strict=True):
                rule = ex["rule"]
                c = self.cfg[rule]
                p = float(metrics.apply_platt(margin, c["platt"]))
                result = results[rule]
                result.update(p_violation=round(p, 4), decision=str(metrics.triage([p], c["thresholds"])[0]))
                if result["decision"] == "fix":
                    result["articles"] = result["card_articles"]
                if rule == "indirim_fiyat":
                    result["note"] = UNVERIFIED_PRICE
        self._add_fixes(results, text, image, medium, description, evidence, discount, brand)
        # The closest past Board decision makes a verdict concrete. A publish verdict gets none:
        # a "similar violation" next to a clean ad would mislead.
        excluded = " ".join(discount.excluded) if discount is not None else ""
        for rule, result in results.items():
            if result["decision"] != "publish":
                query = " ".join([written, description, evidence.get(rule, ""), excluded])
                result["similar_decisions"] = S.closest(query, rule, k=3)
        out = {"decision": overall(r["decision"] for r in results.values()) if results else "escalate",
               "rules": list(results.values()), "scope": list(results), "skipped": skipped,
               "latency_ms": int((time.time() - t0) * 1000)}
        if not results:
            out["review_reason"] = "Hiçbir kural bu reklama uygulanamadı; uzman incelemesi gerekir."
        return out

    def _add_fixes(self, results, text, image, medium, description, evidence, discount, brand):
        """A "fix" verdict on a discount or disclosure rule gets `fix`: the corrected caption, what
        changed, and the result of checking that caption again (see `uyum.fixtext`)."""
        for rule, result in results.items():
            if result["decision"] != "fix":
                continue
            if rule == "indirim_fiyat" and discount is not None:
                fix = F.discount_fix(text, discount)
            elif rule == "ortulu_reklam":
                fix = F.disclosure_fix(text, brand)
                if fix:
                    record = evidence.get(rule, "").strip()
                    example = {"rule": rule, "ad_text": fix["caption"], "image": image, "medium": medium,
                               "ad_description": (record + " " + description).strip()}
                    margin = M.score(self.model, self.processor, [example], batch_size=1,
                                     max_length=6144, progress=False)[0]
                    c = self.cfg[rule]
                    p = float(metrics.apply_platt(margin, c["platt"]))
                    decision = str(metrics.triage([p], c["thresholds"])[0])
                    fix["recheck"] = {"decision": decision, "p_violation": round(p, 4),
                                      "passes": decision == "publish"}
            else:
                fix = None
            if fix:
                result["fix"] = fix



def gated(checker):
    """`checker.check` behind the checker's one gate, shared by `/check` and in-process callers.

    A local model scores one request at a time. A checker with a hosted model sets `parallel`
    to the number of paid checks that may run at once.
    """
    gate = checker.__dict__.setdefault("_gate", threading.BoundedSemaphore(getattr(checker, "parallel", 1)))

    def check(*args, **kwargs):
        with gate:
            return checker.check(*args, **kwargs)

    return check


def check_payload(run, ad: dict) -> dict:
    """One check from the `/check` fields, for the route and for in-process callers.

    `image_b64` becomes a temporary PNG. `run` is `gated(checker)`.
    """
    image = None
    try:
        if ad.get("image_b64") is not None:
            from PIL import Image
            try:
                raw = base64.b64decode(ad["image_b64"].split(",", 1)[-1], validate=True)
                with Image.open(io.BytesIO(raw)) as original:
                    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                        image = tmp.name
                        original.convert("RGB").save(tmp, format="PNG")
            except (ValueError, OSError, Image.DecompressionBombError) as exc:
                raise ValueError("invalid image") from exc
        extra = {}
        if ad.get("instagram_post") is not None:
            post = ad["instagram_post"]
            for part in post.get("parts", []):
                kind = part.get("type")
                if kind == "text" and isinstance(part.get("text"), str):
                    continue
                mime = {"image_url": "image/jpeg", "video_url": "video/mp4"}.get(kind)
                value = part.get(kind)
                if (not mime or not isinstance(value, dict) or
                        not str(value.get("url", "")).startswith(f"data:{mime};base64,")):
                    raise ValueError("invalid Instagram media")
            extra["instagram_post"] = post
        return run(ad.get("text") or "", image, ad.get("medium") or "", ad.get("description") or "",
                   ad.get("rules"), ad.get("evidence"), ad.get("sponsorship_confirmed"), ad.get("discount"),
                   ad.get("ocr_text"), ad.get("brand") or "", **extra)
    finally:
        if image:
            Path(image).unlink(missing_ok=True)


def make_app(checker: Checker, api_key: str | None = None):
    """api_key, if set, must arrive in the `x-uyum-key` header (the tunnel URL is public)."""
    from datetime import date
    from typing import Literal

    from fastapi import FastAPI, Header, HTTPException
    from pydantic import BaseModel, ConfigDict, Field

    class Discount(BaseModel):
        model_config = ConfigDict(extra="forbid")
        price_before: float | None = None
        lowest_price_10d: float | None = None
        discounted_price: float | None = None
        discount_percent: float | None = None
        start_date: date | None = None
        end_date: date | None = None
        channel: str = ""
        excluded: list[str] = []
        limited_stock: bool = False
        stock_quantity: int | None = None
        perishable_or_service: bool = False

    class Observation(BaseModel):
        asset: int = Field(ge=1, le=20)
        source: Literal["visible", "speech", "transcript"]
        quote: str = Field(max_length=2000)
        second: float | None = Field(default=None, ge=0, le=90)
        location: str = Field(max_length=120)
        verified: bool = False
        field: Literal["price_before", "discounted_price"] | None = None

    class Coverage(BaseModel):
        asset: int = Field(ge=1, le=20)
        mode: str = Field(max_length=40)
        origin: str = Field(max_length=40)
        seconds: list[float] | None = Field(default=None, max_length=6)
        duration: float = Field(ge=0, le=90)
        audio: str | None = Field(default=None, max_length=40)

    class PostRecord(BaseModel):
        observations: list[Observation] = Field(max_length=100)
        coverage: list[Coverage] = Field(max_length=20)
        gaps: list[str] = Field(max_length=100)
        relationship: str = Field(default="", max_length=800)

    class InstagramPost(BaseModel):
        question: str = Field(default="", max_length=10000)
        parts: list[dict] = Field(default_factory=list, max_length=64)
        record: PostRecord

    class Ad(BaseModel):
        text: str = ""
        ocr_text: str | None = None
        instagram_post: InstagramPost | None = None
        image_b64: str | None = None
        medium: str = ""
        description: str = ""
        rules: list[str] | None = None
        evidence: dict[str, str] | None = None
        sponsorship_confirmed: bool | None = None
        discount: Discount | None = None
        brand: str = ""

    run = gated(checker)
    app = FastAPI(title="Uyum decision model")

    @app.get("/health")
    def health():
        return {"ok": True, "rules": checker.rules}

    @app.post("/check")
    def check(ad: Ad, x_uyum_key: str | None = Header(default=None)):
        if api_key and x_uyum_key != api_key:
            raise HTTPException(status_code=401, detail="bad or missing x-uyum-key")
        if ad.rules is not None and (not ad.rules or any(r not in checker.cfg or r not in RULES for r in ad.rules)):
            raise HTTPException(status_code=400, detail="unknown or empty rule selection")
        if ad.instagram_post is not None and isinstance(checker, Checker):
            raise HTTPException(status_code=400, detail="Instagram post review requires the Ember reviewer")
        fields = ad.model_dump()
        try:
            return check_payload(run, fields)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except ModelError as exc:
            raise HTTPException(status_code=502, detail="the model did not answer") from exc

    return app
