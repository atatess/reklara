"""One input shape and one short Turkish chat reply for every channel (MET-29).

A channel (website, Instagram DM, WhatsApp, app) only translates: it builds a `ChannelInput`
and sends the `Reply` text back. The check itself stays in `uyum.serve.Checker`:

    reply = handle(channel_input, checker.check)

`check` is any function with the signature of `Checker.check`, so a channel can also pass a
client that calls the HTTP endpoint.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date

from ..policy import SEVERITY, overall
from ..rules import in_order
from . import questions as Q

MEDIUM = {"instagram_dm": "Instagram", "whatsapp": "", "web": "", "app": ""}
FOOTER = "Bu bir ön kontroldür, hukuki görüş değildir."
VERDICT = {"publish": "Yayınlayabilirsiniz. Kontrol ettiğimiz kurallarda sorun görmedik.",
           "fix": "Düzeltme gerekiyor.",
           "escalate": "Bir uzmanın bakması gerekiyor."}


@dataclass
class ChannelInput:
    channel: str                                  # "web", "instagram_dm", "whatsapp", "app"
    images: list[str] = field(default_factory=list)   # file paths, one per slide
    caption: str = ""
    video: str | None = None                      # not checked yet: the model reads images only
    ig_post_id: str | None = None                 # the sender's Instagram post, when there is one
    discount: dict | None = None                  # answers to the discount questions so far
    evidence: dict[str, str] | None = None
    sponsorship_confirmed: bool | None = None
    brand: str = ""                               # handle for "#reklam @brand"
    rules: list[str] | None = None
    temp_files: list[str] = field(default_factory=list)   # files the channel made; see cleanup()

    def cleanup(self) -> None:
        for path in self.temp_files:
            try:
                os.unlink(path)
            except OSError:
                pass
        self.temp_files.clear()


@dataclass
class Reply:
    text: str                       # what to send back in the chat
    decision: str | None = None     # publish / fix / escalate. None while a question is open
    question: dict | None = None    # {"field", "text"}: store the next message as its answer
    caption: str | None = None      # the corrected caption, for a fix verdict
    similar: str | None = None      # "Benzer karar: ..."
    result: dict | None = None      # the full check result

    def to_dict(self) -> dict:
        return {"text": self.text, "decision": self.decision, "question": self.question,
                "caption": self.caption, "similar": self.similar, "result": self.result}


def merge_slides(results: list[dict]) -> dict:
    """One check result from the results of every slide: per rule, the most severe decision wins
    (the first slide on a tie). With several slides each rule also says which `slide` decided it."""
    if len(results) == 1:
        return results[0]
    by_rule: dict[str, dict] = {}
    for number, res in enumerate(results, 1):
        for r in res["rules"]:
            current = by_rule.get(r["rule"])
            if current is None or SEVERITY[r["decision"]] > SEVERITY[current["decision"]]:
                by_rule[r["rule"]] = {**r, "slide": number}
    rules = in_order(list(by_rule.values()))
    # A slide where no rule applied still has a verdict of its own, and it counts.
    decision = overall([r["decision"] for r in rules] + [res["decision"] for res in results if not res["rules"]])
    out = {**results[0], "decision": decision, "rules": rules,
           "scope": [r["rule"] for r in rules],
           "latency_ms": sum(res.get("latency_ms", 0) for res in results)}
    if any("cost_usd" in res for res in results):
        out["cost_usd"] = round(sum(res.get("cost_usd", 0) for res in results), 5)
    if any("skipped" in res for res in results):  # skipped means skipped on every slide that lists it
        out["skipped"] = list({s["rule"]: s for res in results for s in res.get("skipped", [])
                               if s["rule"] not in by_rule}.values())
    return out


def _where(rule: dict) -> str:
    return f" ({rule['slide']}. görsel)" if "slide" in rule else ""


def _recheck_line(fix: dict) -> str:
    recheck = fix["recheck"]
    if recheck["passes"]:
        return "Bu metni yeniden kontrol ettik: sorun kalmadı."
    if recheck["decision"] == "escalate":
        return "Bu metni yeniden kontrol ettik ama yine de bir uzmanın bakması gerekiyor."
    problems = " ".join(recheck.get("failed", [])[:2])
    return "Bu metni yeniden kontrol ettik ama hâlâ sorun var." + (f" {problems}" if problems else "")


def format_reply(res: dict, note: str = "") -> Reply:
    """The short chat reply for a check result."""
    decision = res["decision"]
    at_level = [r for r in res["rules"] if r["decision"] == decision]
    blocks = []
    if decision == "publish":
        blocks.append(f"Sonuç: {VERDICT['publish']}")
    elif decision == "fix":
        titles = "; ".join(f"{r['title']}{_where(r)}" for r in at_level)
        blocks.append(f"Sonuç: {VERDICT['fix']} {titles}.")
        articles = list(dict.fromkeys(a for r in at_level for a in r["articles"]))
        if articles:
            blocks[-1] += f" İlgili madde: {', '.join(articles)}."
        problems = [c["message"] for r in at_level if "discount" in r
                    for c in r["discount"]["checks"] if c["ok"] is False]
        if problems and not any("fix" in r for r in at_level):
            blocks.append("\n".join(f"- {p}" for p in problems[:3]))
    else:
        blocks.append(f"Sonuç: {VERDICT['escalate']}")
        reasons = list(dict.fromkeys(r["review_reason"] for r in at_level if r.get("review_reason")))
        if reasons:
            blocks.append("\n".join(reasons))

    fixes = [r for r in at_level if "fix" in r]
    for r in fixes:
        label = f" ({r['title']})" if len(fixes) > 1 else ""
        blocks.append(f"Önerilen metin{label}:\n{r['fix']['caption']}\n{_recheck_line(r['fix'])}")
    if decision == "fix" and (held := [r for r in res["rules"] if r["decision"] == "escalate"]):
        blocks.append("Ayrıca şu konuda uzman görüşü gerekebilir: " + "; ".join(r["title"] for r in held) + ".")

    similar = next((r["similar_decisions"][0]["line"] for r in at_level if r.get("similar_decisions")), None)
    if similar:
        blocks.append(similar)
    if note:
        blocks.append(note)
    blocks.append(FOOTER)
    return Reply(text="\n\n".join(blocks), decision=decision,
                 caption=fixes[0]["fix"]["caption"] if fixes else None, similar=similar, result=res)


def handle(inp: ChannelInput, check, today: date | None = None) -> Reply:
    """Turn a channel input into a check and a chat reply.

    A discount ad whose form is incomplete gets the next question instead of a verdict: store
    the seller's next message with `answer(inp, reply.question["field"], text)` and call `handle`
    again. A post made under a deal with a brand gets no discount questions: the prices and their
    history are the brand's, and the poster (often an influencer with a code) may not know them.
    Its discount is judged from the ad alone, and the result says the price history was not seen.
    """
    if not inp.caption.strip() and not inp.images:
        note = " Video şimdilik kontrol edilmiyor; kapak görselini ve metni gönderin." if inp.video else ""
        return Reply(text="Reklam metnini veya görselini gönderin." + note)
    question, discount = Q.next_question(inp.caption, inp.discount), inp.discount
    if question and inp.sponsorship_confirmed is True:
        question, discount = None, None        # an incomplete form would read as missing facts: drop it
    if question:
        return Reply(text=question["text"], question=question)
    results = [check(text=inp.caption, image=image, medium=MEDIUM.get(inp.channel, ""), rules=inp.rules,
                     evidence=inp.evidence, sponsorship_confirmed=inp.sponsorship_confirmed,
                     discount=discount, brand=inp.brand)
               for image in (inp.images or [None])]
    note = "Videonun içeriği şimdilik kontrol edilmiyor; yalnızca metin ve görseller değerlendirildi." if inp.video else ""
    return format_reply(merge_slides(results), note)


def answer(inp: ChannelInput, question: str, text: str, today: date | None = None) -> str | None:
    """Store the seller's reply to the open `question` (`reply.question["field"]`) in `inp.discount`.
    Returns an error message in Turkish when the reply cannot be read, so the channel can ask the
    same question again, else None."""
    try:
        inp.discount = Q.apply_answer(inp.discount, question, text, today)
    except ValueError as exc:
        return str(exc)
    return None


def ask_again(error: str, question: str) -> Reply:
    q = {"field": question, "text": Q.QUESTIONS[question]}
    return Reply(text=f"{error} {q['text']}", question=q)
