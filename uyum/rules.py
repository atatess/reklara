"""Rule families: which articles of the advertising regulation belong together,
and the rule card each decision call is scored against.

Article text comes verbatim from data/regulation/articles.json (mevzuat.gov.tr).
`summary` is our own plain-language gloss: have a lawyer or mentor check it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ARTICLES_PATH = Path(__file__).resolve().parents[1] / "data/regulation/articles.json"

# evidence: "creative" = usually decidable from the ad itself.
#           "records"  = usually needs facts outside the ad (price history, proof files).
RULES: dict[str, dict] = {
    "genel": {
        "title": "Yönetmeliğe genel uygunluk",
        "articles": [],  # label comes from the Board's overall verdict
        "card_articles": ["7"],
        "summary": "Reklam, Reklam Kurulu'nun inceleyeceği herhangi bir hükmü ihlal ediyor mu?",
        "evidence": "records",
    },
    "ortulu_reklam": {
        "title": "Örtülü reklam ve sosyal medya etkileyicisi açıklaması",
        "articles": ["22", "23", "23/A"],
        "card_articles": ["22", "23/A", "6"],
        "summary": "Reklam olduğu açıkça belirtilmeyen tanıtımlar; influencer paylaşımlarında "
                   "'Reklam' / 'Tanıtım' ibaresi ve reklam verenin adının eksik olması.",
        "evidence": "creative",
    },
    "indirim_fiyat": {
        "title": "Fiyat bilgisi ve indirimli satış reklamları",
        "articles": ["13", "14"],
        "card_articles": ["14", "13"],
        "summary": "İndirim oranı, indirim öncesi fiyat, kampanya süresi ve stok bilgisinin "
                   "eksik ya da yanıltıcı verilmesi; 'varan' indirimler; yanıltıcı fiyat sunumu.",
        "evidence": "records",
    },
    "ispat": {
        "title": "Kanıtlanması gereken iddialar ve karşılaştırmalı reklam",
        "articles": ["8", "9"],
        "card_articles": ["9", "8"],
        "summary": "'En iyi', '1 numara', '%100', 'klinik olarak kanıtlanmış' gibi iddiaların "
                   "belgeyle ispatlanamaması; rakiplerle haksız karşılaştırma.",
        "evidence": "records",
    },
    "sunum": {
        "title": "Ana vaat, istisnalar, dipnot ve alt yazı sunumu",
        "articles": ["18", "19", "20", "21"],
        "card_articles": ["18", "19"],
        "summary": "Ana vaadin istisnalarının okunamayacak kadar küçük, kısa süreli ya da "
                   "ana vaatle çelişen dipnot / alt yazıda verilmesi.",
        "evidence": "creative",
    },
    "haksiz_uygulama": {
        "title": "Haksız ticari uygulamalar",
        "articles": ["28", "28/A", "28/B", "28/C", "29", "30", "31"],
        "card_articles": ["28", "29", "30"],
        "summary": "Aldatıcı eylem ve ihmaller, saldırgan uygulamalar, sahte tüketici "
                   "değerlendirmeleri ve yanıltıcı sıralama.",
        "evidence": "records",
    },
}

# The order rules are shown and asked in, most at stake first (MET-63): on a discount ad the price facts
# of Article 14 decide, then disclosure, claims, presentation, the general rule. Fixed, so the same post
# always gets the same first question.
RULE_ORDER = ("indirim_fiyat", "ortulu_reklam", "ispat", "sunum", "genel", "haksiz_uygulama")


def in_order(results: list[dict]) -> list[dict]:
    """Per-rule results sorted by `RULE_ORDER` (unknown rules last, in their own order)."""
    rank = {r: i for i, r in enumerate(RULE_ORDER)}
    return sorted(results, key=lambda r: rank.get(r["rule"], len(rank)))


CARD_CHAR_LIMIT = 3200


def base_article(ref: str) -> str:
    """'23/A-2-a' -> '23/A', '7/5-c' -> '7', '14/1' -> '14'."""
    m = re.match(r"(\d+)(/[A-ZÇĞİÖŞÜ])?", ref)
    return (m.group(1) + (m.group(2) or "")) if m else ref


def rule_label(case: dict, rule: str) -> int | None:
    """1 = the Board found this rule breached, 0 = it did not, None = unusable."""
    if case["label"] not in ("violation", "clear"):
        return None
    if rule == "genel":
        return int(case["label"] == "violation")
    if case["label"] == "clear":
        return 0
    if not case["articles"]:
        return None  # violation without parsed articles: family unknown
    cited = {base_article(a) for a in case["articles"]}
    return int(bool(cited & set(RULES[rule]["articles"])))


_articles_cache: dict | None = None


def rule_card(rule: str) -> str:
    """The text block shown to the model for one rule."""
    global _articles_cache
    if _articles_cache is None:
        _articles_cache = json.loads(ARTICLES_PATH.read_text(encoding="utf-8"))
    r = RULES[rule]
    parts = []
    budget = CARD_CHAR_LIMIT
    for no in r["card_articles"]:
        text = _articles_cache[no]["text"]
        if len(text) > budget:
            text = text[:budget].rsplit(" ", 1)[0] + " …"
        parts.append(f"Madde {no}: {text}")
        budget -= len(text)
        if budget < 200:
            break
    return f"{r['title']}\nÖzet: {r['summary']}\n" + "\n".join(parts)
