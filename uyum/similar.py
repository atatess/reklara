"""The closest past Board decision for a verdict (MET-21).

A keyword search (BM25) over `data/cases.jsonl`, limited to decisions where the Board found the
same rule family breached. It makes a verdict concrete: "Benzer karar: Sebra Home, 363. toplantı,
durdurma". No model is involved, so a result can always be explained by the words it shares with
the ad. Individuals are not named (see `display_name`).
"""

from __future__ import annotations

import json
import math
import re
import warnings
from collections import Counter, defaultdict
from pathlib import Path

from .rules import RULES, rule_label

CASES_PATH = Path(__file__).resolve().parents[1] / "data/cases.jsonl"
SANCTIONS_TR = {"stop": "durdurma", "fine": "idari para cezası", "access_block": "erişim engeli"}
STEM_LEN = 5  # Turkish adds suffixes: "indirim", "indirimde", "indirimli" share one stem
K1, B = 1.5, 0.75


def tokens(text: str) -> list[str]:
    """Lowercase the Turkish way and cut each word to its first STEM_LEN letters."""
    text = text.replace("İ", "i").replace("I", "ı").lower()
    return [w[:STEM_LEN] for w in re.findall(r"\w+", text) if len(w) > 1]


def _flat(text: str) -> str:
    return " ".join(text.split())


# Individuals are not named in what we show. The Board writes a person as "Ad SOYAD", sometimes
# with the business in brackets: "Büşra Temuçin (Büşra Kuaför)".
_LEGAL = re.compile(r"(?<!\w)(?:a\.?\s?ş\.?|anonim|limited|ltd\.?|şti\.?|şirketi|koll\.?|kooperatif\w*|"
                    r"vakf\w*|dernek\w*|holding)(?!\w)", re.IGNORECASE)
_BRACKET = re.compile(r"\(([^()]{2,})\)")
_SURNAME = re.compile(r"(?<!\w)[A-ZÇĞİÖŞÜ]{2,}(?!\w)")
_ACCOUNT = re.compile(r"https?://\S+|www\.\S+|@\w+")


def display_name(respondent: str) -> str:
    """The respondent as shown to a seller: companies as written, individuals not named.

    Limit: a person's name inside a trade name ("Vasfi Bilgiç Sebra Home İnşaat") can't be told
    apart from the trade name, so it stays.
    """
    name = _flat(respondent)
    if not name:
        return "Belirsiz"
    if _ACCOUNT.search(name):
        return "Bir sosyal medya hesabı"
    if _LEGAL.search(name):
        return name
    if brackets := _BRACKET.search(name):
        return brackets.group(1).strip()
    return "Şahıs işletmesi" if _SURNAME.search(name) else name


def _summary(case: dict, limit: int = 160) -> str:
    text = _ACCOUNT.sub("[hesap]", _flat(case["ad_description"]))
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + " …"


def _format_fine(fine_tl: float) -> str:
    return f"{fine_tl:,.0f}".replace(",", ".") + " TL"


def _line(case: dict) -> str:
    parts = [SANCTIONS_TR[s] for s in case["sanctions"] if s in SANCTIONS_TR]
    line = f"Benzer karar: {display_name(case['respondent'])}, {case['meeting']}. toplantı"
    if parts:
        line += ", " + ", ".join(parts)
    if case["fine_tl"]:
        line += f" ({_format_fine(case['fine_tl'])})"
    return line


class Index:
    """BM25 over the Board's violation decisions.

    The rows are kept by position, not by `case_id`: some ids repeat in cases.jsonl with different
    content, and those are different decisions.
    """

    def __init__(self, cases: list[dict]):
        self.cases = [c for c in cases if c["label"] == "violation"]
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.lengths: list[int] = []
        for i, case in enumerate(self.cases):
            doc = " ".join([case["ad_description"], *case["ad_quotes"], case["findings"]])
            counts = Counter(tokens(doc))
            self.lengths.append(sum(counts.values()))
            for term, tf in counts.items():
                self.postings[term].append((i, tf))
        self.avg_length = sum(self.lengths) / max(len(self.lengths), 1)

    def search(self, query: str, rule: str | None = None, k: int = 3) -> list[dict]:
        n = len(self.cases)
        scores: dict[int, float] = defaultdict(float)
        for term in set(tokens(query)):
            posting = self.postings.get(term)
            if not posting:
                continue
            idf = math.log(1 + (n - len(posting) + 0.5) / (len(posting) + 0.5))
            for i, tf in posting:
                norm = tf + K1 * (1 - B + B * self.lengths[i] / self.avg_length)
                scores[i] += idf * tf * (K1 + 1) / norm
        hits = []
        for i, score in sorted(scores.items(), key=lambda item: -item[1]):
            case = self.cases[i]
            if rule is not None and rule_label(case, rule) != 1:
                continue
            hits.append({
                "case_id": case["case_id"],
                "respondent": display_name(case["respondent"]),
                "meeting": case["meeting"],
                "meeting_date": case["meeting_date"],
                "sanctions": [SANCTIONS_TR[s] for s in case["sanctions"] if s in SANCTIONS_TR],
                "fine_tl": case["fine_tl"],
                "summary": _summary(case),
                "line": _line(case),
                "score": round(score, 2),
            })
            if len(hits) == k:
                break
        return hits


_index: Index | None = None


def load_index(path: Path = CASES_PATH) -> Index | None:
    """Build the index once. None when cases.jsonl is not there, e.g. a bundle without data."""
    global _index
    if _index is None:
        if not path.exists():
            warnings.warn(f"{path} not found: similar Board decisions are switched off")
            return None
        with path.open(encoding="utf-8") as f:
            _index = Index([json.loads(line) for line in f if line.strip()])
    return _index


def closest(query: str, rule: str, k: int = 3) -> list[dict]:
    """Top k past violations of this rule family that read most like `query`."""
    if rule not in RULES or not query.strip():
        return []
    index = load_index()
    return index.search(query, rule, k) if index else []
