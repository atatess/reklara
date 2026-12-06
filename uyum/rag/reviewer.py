"""Muse Ember behind `/check`: verdict, calibrated confidence, the deciding question and a re-checked fix (MET-47).

Drop-in for `uyum.serve.Checker`, so the channel adapter (MET-29) and the Instagram DM channel (MET-30) work
unchanged:

    from uyum.serve import make_app
    from uyum.rag.reviewer import EmberReviewer
    app = make_app(EmberReviewer().warm(), api_key=...)

Per rule:
1. Verdict: one Ember call (low effort, law block in the system prompt), as recommended in MET-46.
2. Confidence: Ember's stated probability, calibrated per rule on calibration decisions, and a triage band
   (`uyum.rag.confidence`): publish ("no finding"), escalate ("check this") or fix ("fix").
3. For anything that is not "no finding": a second call with the five closest Board decisions and the closest
   cleared one. It explains the risk, cites the decisions that match, names the article, asks the one fact
   that would settle the case, and rewrites the caption.
4. The rewrite goes through the verdict again before it is shown (`fix.recheck`).

The seller's answer to the question comes back as `evidence[rule]` on the next call and is given to Ember as the
seller's statement. That makes the check a conversation without any state on our side.

A discount ad with the Article 14 form (`discount`) is decided by the form's rule checks, as in `uyum.serve`.
"""
from __future__ import annotations

import re
import time
from datetime import date

from uyum import discount as D
from uyum import fixtext
from uyum import routing
from uyum.policy import overall
from uyum.rules import RULES, in_order

from . import confidence as C
from . import llm, prompt, retrieve
from .checker import Checker

DEFAULT_RULES = ["ortulu_reklam", "indirim_fiyat", "sunum", "ispat"]  # as uyum.serve: "genel" only when asked
BACKEND = "muse-ember low + law block + fact-pattern retrieval"
NO_ANSWER = "Model yanıtı okunamadı; uzman incelemesi gerekir."
# The question for a "check this" rule (MET-63): one fact, addressed as "sen" like the page's discount
# questions (web/assets/js/app/copy.js). Disclosure and discounts always ask this text, since one known fact
# settles them; the discount one is the page's own `price_before` question. For the other rules the review's
# post-specific question is used when it passes `_one_fact`, else this one. Under a brand deal the discount rule
# asks nothing: the prices and their history are the brand's, so the post is judged from the ad alone.
QUESTION = {
    "indirim_fiyat": "İndirimden hemen önce bu ürünü kaça satıyordun?",
    "ortulu_reklam": "Bu paylaşım için bir markadan ücret, hediye ürün ya da indirim kodu aldın mı?",
    "ispat": "Paylaşımdaki iddiayı destekleyen bir belgen var mı (test raporu, sertifika ya da satış verisi)?",
    "sunum": "Görseldeki dipnot yazıları telefonda rahat okunuyor mu?",
    "genel": "Paylaşımda tüketiciyi yanıltabilecek bir eksik ya da abartı olmadığından emin misin?",
}
FIXED_QUESTION = {"indirim_fiyat", "ortulu_reklam"}
# "siz" endings ("paylaşır mısınız", "hesabınızdan") and pronouns ("bu ürün sizin mi"), interrogatives, to keep
# model questions to one fact.
_SIZ = re.compile(r"[ıiuü]n[ıiuü]z|\b(?:siz|sizin|size|sizi)\b", re.I)
_ASKS = re.compile(r"\b(?:ne|neydi|nedir|neler|nelerdir|nerede|hangi|hangisi|kaç|kaça|nasıl|neden|ne zaman"
                   r"|m[ıiuü]|m[ıiuü]s[ıiuü]n|m[ıiuü]yd[ıiuü])\b", re.I)
_TWO = re.compile(r"\s(?:ve|ile|veya)\s", re.I)
MAX_TEXT_CHARS = 10_000  # all the seller's text together; an Instagram caption is at most 2,200
_ARTICLE = re.compile(r"^(Madde|md\.?)\s*\d", re.I)
DISCLOSURE = "ortulu_reklam"
SPONSORSHIP_QUESTION = ("Bu paylaşım kendi hesabınızdan kendi ürünleriniz için mi yapıldı, "
                        "yoksa bir ücretli işbirliği kapsamında mı?")
_HANDLE = r"(?<![\w@])@\w[\w.]*"   # an account tag, the cue a post most often carries
_THIRD_PARTY = re.compile(
    _HANDLE + r"|\biş\s*birliğ\w*|\bsponsor\w*|\bücretli\s+(?:ortaklık\w*|tanıtım\w*)|"
    r"\bindirim\s+kod\w*|\bpromosyon\s+kod\w*|\bkupon\s+kod\w*|\bkomisyon\w*|\baffiliate\b|"
    r"\bhediye\s+(?:ürün\w*|olarak\s+(?:aldı\w*|gönder\w*))|\bücretsiz\s+(?:gönder\w*|davet\w*)|"
    r"\bdavet\s+için\s+teşekkür\w*|\bmarka(?:\s+tarafından)?\s+ürün\w*\s+gönder\w*|"
    r"\bticari\s+ilişki\w*\s+kapsam\w*|\bmarkası(?:nın|ndan|yla)?\b|#(?:ad|collab)\b"
)
# A negation a few words after the keyword still cancels the cue ("Sponsorlu içerik değil", "Bu bir iş birliği
# değil"), inside one sentence only: "Sponsor: @marka. Kargo yok" and "İş birliği yaptık! Stok yok" keep theirs.
# The words in between never cross `.`, `!`, `?` or a newline, and the span itself is removed, so the keyword in
# it does not reach `_THIRD_PARTY`.
_SPACE = r"[^\S\r\n]+"      # whitespace that does not end a sentence
_WORD = r"[^\s.!?\r\n]+"    # one word: stops at a sentence end
_NO_RELATION = re.compile(
    rf"\b(?:iş\s*birliğ\w*|sponsor\w*|ticari\s+ilişki\w*|ücretli)\b"
    rf"(?:{_SPACE}{_WORD}){{0,3}}{_SPACE}"
    rf"(?:bulunmamaktadır|bulunmuyor\w*|değil\w*|yok\w*|içermez\w*|içermiyor\w*)\b")
# A post that names its own contact address ("sipariş için DM @dükkanım") names no third party: the @handle is
# the shop's, not a brand's, when one of these phrases sits at most three words before it. Lowercase input only.
_CONTACT = re.compile(
    r"(?:^|[^\w@])(?:dm(?:'?den)?|sipariş(?:ler)?|iletişim|bilgi\s+için|takip\s+et|takipte\s+kal|profil|link)"
    r"[^\w\s]{0,4}(?:\s+[\w'’-]+){0,3}\s*$")
_HANDLE_RE = re.compile(_HANDLE)


def _without_contact_handles(text: str) -> str:
    """`text` with the @handles a contact phrase points at removed. Every other handle stays."""
    return _HANDLE_RE.sub(lambda m: "" if _CONTACT.search(text, 0, m.start()) else m.group(0), text)


def disclosure_cue(text: str, brand: str = "", seller_statement: str = "",
                   sponsorship_confirmed: bool | None = None) -> bool:
    """A reason to assess disclosure. The cue itself does not establish a violation."""
    observed = _NO_RELATION.sub("", D._lower(text + "\n" + seller_statement))
    return bool(sponsorship_confirmed is True or brand.strip()
                or _THIRD_PARTY.search(_without_contact_handles(observed)))


def _disclosure_question(result: dict) -> None:
    result.update(question_kind="sponsorship_context", question=SPONSORSHIP_QUESTION,
                  review_reason=SPONSORSHIP_QUESTION)


_ISBIRLIGI = re.compile(r"(?<![#\w])([İi])şbirli(ğ|k)", re.I)


def spell(text: str) -> str:
    """TDK spelling for text shown to the seller: "iş birliği", as in the rule title. Hashtags stay."""
    return _ISBIRLIGI.sub(lambda m: f"{m.group(1)}ş birli{m.group(2)}", text)


def _one_fact(question: str) -> bool:
    """A model-written question we show as is: one question mark at the end, one thing asked, "sen" form."""
    q = re.sub(r"\([^)]*\)", "", question).strip()   # examples in brackets do not count
    # An enumerated list asks once, at the end ("ücret, hediye ürün ya da indirim kodu aldın mı?"); a comma
    # that comes before the question has been asked joins two clauses ("Fiyatı neydi, tarihleri neler?").
    lead = q.rstrip("?").split(",")[:-1]
    return (q.endswith("?") and q.count("?") == 1 and not _SIZ.search(q)
            and len(_ASKS.findall(q)) <= 1 and not _TWO.search(q)
            and not any(_ASKS.search(c) for c in lead))


def rule_question(rule: str, written: str, sponsored: bool = False) -> str:
    """What to ask the seller about a "check this" rule: the fixed text, or the review's question if it is fit.

    A post made under a brand deal (`sponsored`) is asked nothing about the price: the prices and their history
    are the brand's, and the poster may not know them.
    """
    if sponsored and rule == "indirim_fiyat":
        return ""
    written = spell(written.strip())
    if rule in FIXED_QUESTION or not _one_fact(written):
        return QUESTION.get(rule, "")
    return written


class EmberReviewer:
    parallel = 4  # checks at once (see `uyum.serve.gated`): the model is hosted, and every check is paid

    def __init__(self, checker: Checker | None = None, confidence: C.Confidence | None = None,
                 review: bool = True, recheck: bool = True):
        self.checker = checker or Checker()
        self.confidence = confidence or C.Confidence()
        self.review_enabled, self.recheck_enabled = review, recheck
        self.rules = list(DEFAULT_RULES)
        self.cfg = {r: {} for r in RULES if r in self.confidence}  # what make_app validates against
        self._cases = None

    def warm(self):
        """Load the retrieval index and embedding model now, not on the first seller's message (~100 s cold)."""
        _ = self.checker.index
        from . import search
        search.embed(["ısınma"], "query: ")
        return self

    # -- the /check contract ------------------------------------------------------------------------------
    def check(self, text: str = "", image: str | None = None, medium: str = "", description: str = "",
              rules: list[str] | None = None, evidence: dict[str, str] | None = None,
              sponsorship_confirmed: bool | None = None, discount: D.DiscountForm | dict | None = None,
              ocr_text: str | None = None, brand: str = "", ad_date: str | None = None, instagram_post: dict | None = None) -> dict:
        t0, cost = time.time(), 0.0
        selected = rules is not None
        rules = rules if selected else self.rules
        if not rules or any(r not in RULES or r not in self.cfg for r in rules):
            raise ValueError("Select one or more configured rules")
        evidence = {k: v.strip() for k, v in (evidence or {}).items() if v and v.strip()}
        if isinstance(discount, dict):
            discount = D.DiscountForm.from_dict(discount)
        written = "\n".join(x.strip() for x in (text, ocr_text or "") if x.strip())
        record = instagram_post["record"] if instagram_post is not None else None
        visible = [o["quote"] for o in (record or {}).get("observations", [])
                   if o["source"] == "visible" and o.get("verified")]
        # These are the displayed prices. Only seller records can establish price history.
        shown_prices = _displayed_prices((record or {}).get("observations", []))
        campaign = dict(vars(discount)) if discount else {}
        campaign.update(shown_prices)
        buyer_text = "\n".join(dict.fromkeys(filter(None, [written, *visible])))
        has_media = bool(image or (record or {}).get("coverage"))
        complete = bool(written) and (not has_media or ocr_text is not None)
        brand = brand.strip()
        if sum(map(len, (written, medium, description, brand, *evidence.values()))) > MAX_TEXT_CHARS:
            raise ValueError(f"Metin çok uzun: en fazla {MAX_TEXT_CHARS} karakter gönderilebilir.")
        ad_date = ad_date or date.today().isoformat()
        if sponsorship_confirmed is True:
            evidence.setdefault(DISCLOSURE, "Bu paylaşım bir markayla ticari ilişki kapsamında yapıldı.")
        disclosure_text = "\n".join((written, description))
        known_cue = disclosure_cue(disclosure_text, brand, evidence.get(DISCLOSURE, ""), sponsorship_confirmed)
        has_disclosure_answer = sponsorship_confirmed is not None or DISCLOSURE in evidence

        results, skipped, ask = {}, [], []
        for rule in dict.fromkeys(rules):
            if not selected:
                reason = routing.skip_reason(rule, buyer_text, complete, has_media, sponsorship_confirmed,
                                             rule in evidence, rule == "indirim_fiyat" and discount is not None)
                if reason:
                    skipped.append({"rule": rule, "reason": reason})
                    continue
            card = RULES[rule]
            result = {"rule": rule, "title": card["title"], "articles": [],
                      "card_articles": [f"Madde {a}" for a in card["card_articles"]],
                      "evidence": card["evidence"], "decision": "escalate", "p_violation": None}
            results[rule] = result
            if rule == "indirim_fiyat" and buyer_text and (discount is not None or
                    (visible and (D.percents(buyer_text) or "indirim" in buyer_text.lower()))):
                report = D.check(buyer_text, campaign)
                if record is not None:
                    if (any(c["id"] == "reference_price" and c["ok"] is False for c in report["checks"])
                            and campaign.get("discounted_price") is not None):
                        # The claimed percentage must use the seller's actual ten-day reference too.
                        reference = D.check(buyer_text, dict(campaign, price_before=campaign["lowest_price_10d"]))
                        pct = next((c for c in reference["checks"] if c["id"] == "percent_not_overstated"), None)
                        if pct:
                            report["checks"] = [pct if c["id"] == pct["id"] else c for c in report["checks"]]
                    # Unseen slides cannot establish an omission; missing private facts are questions.
                    for check in report["checks"]:
                        if record.get("gaps") and check["ok"] is False and check["id"] in (
                                "price_before_stated", "dates_stated", "stock_quantity_stated", "exclusions_disclosed"):
                            check.update(ok=None, message="Görülen bölümden doğrulanamadı.")
                    if D.date_mentions(buyer_text) >= 2:
                        report["missing"] = [m for m in report["missing"] if m not in ("start_date", "end_date")]
                    result["support"] = [o for o in record["observations"] if o.get("verified") and
                                         o["source"] == "visible"]
                    if not any(c["ok"] is False for c in report["checks"]):
                        report["decision"] = "escalate" if report["missing"] or record.get("gaps") else "publish"
                    if "lowest_price_10d" in report["missing"]:
                        result["note"] = "Bu kanaldaki son 10 günün en düşük fiyatı doğrulanmadı."
                failed = [c["article"] for c in report["checks"] if c["ok"] is False]
                result.update(decision=report["decision"], discount=report,
                              articles=[f"Madde {a}" for a in dict.fromkeys(failed)])
                # The template appends the missing lines to the caption it is given. An image-only ad has
                # no typed caption, so it is fixed from the text read in the image rather than from nothing.
                original = text if text.strip() else written
                if report["decision"] == "fix" and (fix := fixtext.discount_fix(original, discount)):
                    result["fix"] = fix
                continue
            ask.append(rule)

        if ask and not (has_media or written or description.strip()):
            for rule in ask:
                results[rule]["review_reason"] = "Reklam metnini veya görselini iletin."
            ask = []
        post = self._post(written, image, medium, description, evidence)
        if brand:
            post["brand"] = brand
        if DISCLOSURE in ask and not known_cue:
            post["find_third_party_cue"] = True
        if DISCLOSURE in ask and DISCLOSURE in evidence and sponsorship_confirmed is None:
            # The DM answer arrives as free text, not as a yes or no: Ember reads it in the verdict call (MET-69).
            post["read_relationship"] = True
        if record is not None:
            post.update(post_record=record, question=instagram_post.get("question", ""),
                        media_parts=instagram_post.get("parts", []))
        if ask:
            v = self.checker.verdict(post, ask, ad_date)
            if v.get("error"):          # no answer at all is a failed check, not a finding to show
                raise llm.ModelError(v["error"])
            cost += _cost(v)
            for rule in ask:
                result = results[rule]
                got = v["rules"].get(rule)
                grounded = known_cue
                said = (got or {}).get("relationship") if post.get("read_relationship") else None
                if rule == DISCLOSURE and not known_cue:
                    cue = (got or {}).get("third_party_cue", "")
                    # Text citations must be a literal excerpt. The visual prompt asks for a visible detail,
                    # which any post with media can show: an Instagram record has media but no `image` path.
                    grounded = cue and (has_media or cue.casefold() in post["description"].casefold() or
                                        cue.casefold() in buyer_text.casefold())
                    if not grounded and not has_disclosure_answer:
                        _disclosure_question(result)
                        continue
                    if not grounded and post.get("read_relationship") and said == "evet":
                        grounded = True           # the seller's own words name a deal: a real covert ad
                if not got:
                    result["review_reason"] = NO_ANSWER
                    result["confidence"] = self.confidence.score(rule, None)
                    continue
                conf = self.confidence.score(rule, got["p"])
                if rule == DISCLOSURE and not grounded and conf["decision"] == "fix":
                    if sponsorship_confirmed is False or said == "hayir":
                        # The seller has answered and nothing in the answer points to a deal, so the answer
                        # decides (MET-60): the rule closes here instead of waiting at "Kontrol et" with
                        # nothing to ask. A DM answer only decides when Ember read a clear "no" in it.
                        cleared = self.confidence.score(rule, 0)   # the rule as cleared; its band is not the table's
                        cleared.update(decision="publish", band=C.BANDS["publish"])
                        result.update(p_violation=cleared["p_violation"], decision="publish", confidence=cleared,
                                      reason="Paylaşımın kendi ürünlerin için olduğunu belirttin; "
                                             "ticari ilişkiye işaret eden bir unsur görmedim.")
                    else:
                        # Ember read no clear "no" in the free-text answer ("belirsiz", or no field at all):
                        # ask the one fact again rather than clear the rule (MET-69).
                        _disclosure_question(result)
                    continue
                result.update(p_violation=conf["p_violation"], decision=conf["decision"],
                              confidence=conf, reason=spell(got["reason"]))
                if record is not None:
                    rows = record.get("observations", [])
                    indices = got.get("evidence_ids")
                    result["support"] = [rows[i] for i in indices if type(i) is int and 0 <= i < len(rows)][:4] if isinstance(indices, list) else []
                if rule == "indirim_fiyat":  # judged from the ad alone: the price history was not seen
                    result["note"] = D.UNVERIFIED_PRICE
                if conf["decision"] == "fix":
                    result["articles"] = result["card_articles"]

        risky = {r: res for r, res in results.items() if res["decision"] != "publish" and "confidence" in res
                 and res["p_violation"] is not None}
        if risky and self.review_enabled:
            cost += self._review(post, risky, ad_date, image, brand, sponsored=sponsorship_confirmed is True)

        out = {"decision": overall(r["decision"] for r in results.values()) if results else "escalate",
               "rules": in_order(list(results.values())), "scope": list(results), "skipped": skipped,
               "latency_ms": int((time.time() - t0) * 1000), "backend": BACKEND, "cost_usd": round(cost, 5)}
        if record is not None and record.get("gaps") and out["decision"] == "publish":
            out["decision"] = "escalate"
        if not results:
            out["review_reason"] = "Hiçbir kural bu reklama uygulanamadı; uzman incelemesi gerekir."
        return out

    # -- steps ----------------------------------------------------------------------------------------------
    @staticmethod
    def _post(written, image, medium, description, evidence):
        said = " ".join(f"Satıcının beyanı ({prompt.TITLES.get(r, r)}): {t}" for r, t in evidence.items())
        return {"medium": medium or "Instagram", "caption": written, "image": image,
                "description": " ".join(x for x in (description.strip(), said) if x)}

    def _review(self, post, risky, ad_date, image, brand, sponsored: bool = False) -> float:
        """Explain, cite, ask and rewrite in one call; then re-check the rewrite. Returns the cost."""
        recs = retrieve.whole_post(self.checker.index, post)
        recs += retrieve.closest_cleared(self.checker.index, post, exclude={d["id"] for d in recs})
        context, cited = retrieve.records_block(recs, compliant=True)
        findings = {r: (res["confidence"]["band"], res.get("reason", "")) for r, res in risky.items()}
        res = llm.chat(prompt.review_messages(post, findings, context, law=self.checker.law, ad_date=ad_date),
                       model=self.checker.model, effort=self.checker.effort, key=self.checker.key, max_tokens=8000,
                       timeout=self.checker.timeout, retries=self.checker.retries)
        cost = _cost(res)
        obj = llm.json_object(res.get("text"))
        if not isinstance(obj, dict):
            return cost
        rows = {str(r.get("kural", "")).strip("` "): r for r in obj.get("kurallar") or [] if isinstance(r, dict)}
        nums = [int(x) for x in obj.get("emsal") or [] if str(x).isdigit()]
        precedents = [cited[i - 1] for i in dict.fromkeys(nums) if 1 <= i <= len(cited) and cited[i - 1]["violation"]]
        for rule, result in risky.items():
            row = rows.get(rule, {})
            explanation, question = spell(str(row.get("aciklama") or "").strip()), str(row.get("soru") or "").strip()
            articles = [a.strip() for a in row.get("madde") or [] if isinstance(a, str) and _ARTICLE.match(a.strip())]
            if sponsored and rule == "indirim_fiyat":  # the prices are the brand's: no band asks about them
                question = ""
            result.update(explanation=explanation, question=spell(question), edit=str(row.get("duzenleme") or "").strip())
            if result["decision"] == "escalate":
                if "post_record" in post:  # a record has no fixed fallback question (MET-30)
                    result["question"] = question = question if question and _one_fact(question) else ""
                else:
                    result["question"] = question = rule_question(rule, question, sponsored)
                result["review_reason"] = question or explanation or "Uzman incelemesi önerilir."
            if articles and result["decision"] == "fix":
                result["articles"] = list(dict.fromkeys(articles))
            sims = [self._similar(d) for d in precedents if rule in d.get("families", [])]
            if sims:
                result["similar_decisions"] = sims[:3]
        caption = str(obj.get("duzeltilmis_metin") or "").strip()
        fixable = [r for r, res in risky.items() if res["decision"] == "fix"]
        if caption and fixable and caption != (post["caption"] or "").strip():
            fix = {"caption": caption, "changes": [risky[r].get("explanation", "") for r in fixable if
                                                   risky[r].get("explanation")], "source": "model"}
            if self.recheck_enabled:
                again = dict(post, caption=caption)
                v = self.checker.verdict(again, fixable, ad_date)
                cost += _cost(v)
                scores = {r: self.confidence.score(r, v["rules"].get(r, {}).get("p")) for r in fixable}
                decision = overall(s["decision"] for s in scores.values())
                fix["recheck"] = {"decision": decision, "passes": decision == "publish",
                                  "p_violation": max((s["p_violation"] or 0) for s in scores.values()),
                                  "failed": [f"{RULES[r]['title']}: {scores[r]['band']}." for r in fixable
                                             if scores[r]["decision"] != "publish"]}
            for r in fixable:
                risky[r]["fix"] = fix
        return cost

    def _similar(self, record: dict) -> dict:
        from uyum import similar as S
        if self._cases is None:
            import json
            path = S.CASES_PATH
            cases = {}
            if path.exists():
                for line in path.read_text(encoding="utf-8").splitlines():
                    c = json.loads(line)
                    cases.setdefault(c["case_id"], c)  # ids can repeat; keep the first
            self._cases = cases  # assigned once full: requests run concurrently
        case = self._cases.get(record["id"])
        line = S._line(case) if case else f"Benzer karar: {record.get('respondent', '')}, {record.get('date', '')}"
        return {"case_id": record["id"], "date": record.get("date"), "articles": record.get("articles", []),
                "summary": record.get("pattern", ""), "fix": record.get("fix", ""), "line": line}


def _displayed_prices(observations):
    amounts = {}
    for obs in observations:
        if obs.get("source") != "visible" or not obs.get("verified"):
            continue
        text = obs["quote"].casefold()
        prices = D.money(text)
        field = obs.get("field")
        if len(prices) == 2 and "yerine" in text:
            pairs = zip(("price_before", "discounted_price"), prices)
        elif len(prices) == 1:
            if re.search(r"\b(önce|önceki|eski|indirimsiz|öncesi)\b", text):
                field = "price_before"
            elif re.search(r"\b(şimdi|yeni fiyat|indirimli fiyat)\b", text):
                field = "discounted_price"
            pairs = [(field, prices[0])]
        else:
            continue
        for key, value in pairs:
            if key in ("price_before", "discounted_price"):
                amounts.setdefault(key, set()).add(value)
    return {key: next(iter(values)) for key, values in amounts.items() if len(values) == 1}


def _cost(res: dict) -> float:
    return float((res.get("usage") or {}).get("cost") or res.get("cost") or 0.0)
