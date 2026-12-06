"""Check a post with Muse Ember: the verdict without retrieval, then an explanation with cited precedents (MET-46).

On the test meetings, retrieved decisions in the verdict prompt did not beat leaving them out, so the yes or
no comes from the rule cards and the law block alone. Retrieval is used where it held up: finding precedents
that the explanation cites (79% of citations on calibration Board violations were judged the same issue).

    from uyum.rag.checker import Checker
    c = Checker()
    c.check({"medium": "Instagram gönderisi", "caption": "...", "image": "post.jpg"}, rules=["ortulu_reklam", "sunum"])
"""
from __future__ import annotations

from datetime import date

from uyum.rag import facts as F
from uyum.rag import law, llm, prompt, retrieve, search

_RELATIONSHIP = ("evet", "hayir", "belirsiz")  # what Ember may read from the seller's own words


class Checker:
    def __init__(self, model=llm.MODEL, effort="low", law_parts=("regulation", "law", "guidelines"),
                 facts_path=F.OUT / "facts_train.jsonl", key=None, timeout=600, retries=4):
        self.model, self.effort, self.key = model, effort, key
        self.timeout, self.retries = timeout, retries    # per model call; a server wants them short
        self.law = law.law_block(law_parts) if law_parts else ""
        self.facts_path = facts_path
        self._index = None

    @property
    def index(self):
        if self._index is None:
            self._index = search.Index(F.load(self.facts_path), search.fact_text, name=self.facts_path.stem)
        return self._index

    def verdict(self, post: dict, rules: list[str], ad_date: str | None = None) -> dict:
        item = dict(post, rules=rules)
        res = llm.chat(prompt.verdict_messages(item, law=self.law, ad_date=ad_date or date.today().isoformat()),
                       model=self.model, effort=self.effort, key=self.key, timeout=self.timeout,
                       retries=self.retries)
        obj = llm.json_object(res.get("text")) or {}
        out = {}
        for row in obj.get("kurallar", []) if isinstance(obj, dict) else []:
            r = str(row.get("kural", "")).strip("` ")
            if r in rules:
                try:
                    p = float(row.get("olasilik"))
                except (TypeError, ValueError):
                    p = None
                out[r] = {"p": p, "yes": str(row.get("karar", "")).upper().startswith("E"),
                          "reason": row.get("gerekce") or "", "evidence_ids": row.get("evidence_ids") or []}
                cue = row.get("ucuncu_taraf_ipucu")
                if r == "ortulu_reklam" and isinstance(cue, str) and cue.strip():
                    out[r]["third_party_cue"] = cue.strip()
                relation = row.get("ticari_iliski")
                if r == "ortulu_reklam" and isinstance(relation, str):
                    relation = relation.replace("İ", "i").replace("I", "ı").strip().lower().replace("ı", "i")
                    if relation in _RELATIONSHIP:  # anything else is no reading at all
                        out[r]["relationship"] = relation
        return {"rules": out, "error": res.get("error"), "seconds": res.get("seconds"), "usage": res.get("usage") or {}}

    def explain(self, post: dict, flagged: list[str], ad_date: str | None = None, respondent: str = "") -> dict:
        recs = retrieve.whole_post(self.index, post, respondent=respondent)
        recs += retrieve.closest_cleared(self.index, post, exclude={d["id"] for d in recs}, respondent=respondent)
        context, cited = retrieve.records_block(recs, compliant=True)
        res = llm.chat(prompt.explain_messages(dict(post), flagged, context, law=self.law,
                                               ad_date=ad_date or date.today().isoformat()),
                       model=self.model, effort=self.effort, key=self.key, max_tokens=8000)
        obj = llm.json_object(res.get("text")) or {}
        nums = [int(x) for x in obj.get("emsal") or [] if str(x).isdigit()] if isinstance(obj, dict) else []
        precedents = [{"id": cited[i - 1]["id"], "date": cited[i - 1]["date"], "articles": cited[i - 1]["articles"],
                       "pattern": cited[i - 1]["pattern"]} for i in nums if 1 <= i <= len(cited)]
        return {"explanation": obj.get("aciklama") if isinstance(obj, dict) else None,
                "fix": obj.get("duzeltme") if isinstance(obj, dict) else None,
                "precedents": precedents, "error": res.get("error")}

    def check(self, post: dict, rules: list[str], ad_date: str | None = None, respondent: str = "") -> dict:
        v = self.verdict(post, rules, ad_date)
        flagged = [r for r, x in v["rules"].items() if x["yes"]]
        e = self.explain(post, flagged, ad_date, respondent) if flagged else None
        return {"verdict": v, "flagged": flagged, "explanation": e}
