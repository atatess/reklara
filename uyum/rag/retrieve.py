"""Claim-first retrieval with compliant counterparts (MET-46, parts 3 and 4).

1. The model lists the claims in the post, each with the rule family it touches and a search query in the
   Board's vocabulary (one cheap call).
2. For each claim: the closest violation in that rule family, and the closest decision the Board cleared.
3. Each violation carries its compliant version (the `fix` field from facts.py), so the context shows what
   passes next to what fails. Without this, 93% of the index is violations.
"""
from __future__ import annotations

import base64
from pathlib import Path

from uyum.rag import keys, llm
from uyum.rag.facts import FAMILIES

CLAIMS_SYSTEM = (
    "Bir sosyal medya paylaşımını reklam mevzuatına göre incelemeden önce içindeki iddiaları ve öğeleri listeliyorsun. "
    "Fiyat, indirim, süre, stok, en iyi/1 numara gibi üstünlük iddiaları, sağlık ya da çevre iddiaları, kullanıcı "
    "yorumları, marka etiketi ve iş birliği ifadeleri, dipnot ve küçük yazılar gibi öğeleri yaz. Her biri için "
    "ilgili kural ailesini ve Reklam Kurulu kararlarında aranacak genel bir arama cümlesi yaz (marka adı kullanma). "
    "Yalnızca şu JSON'u ver:\n"
    '{"iddialar": [{"metin": "paylaşımdaki ifade ya da öğe", "kural": "' + "|".join(FAMILIES) + '", '
    '"sorgu": "olgu kalıbı biçiminde arama cümlesi, en fazla 25 kelime"}]}  En fazla 4 öğe.'
)


def post_text(item: dict) -> str:
    parts = [f"Mecra: {item.get('medium') or '-'}"]
    if item.get("description"):
        parts.append(f"Tanım: {item['description']}")
    if item.get("caption"):
        parts.append(f"İçerik: {item['caption']}")
    for obs in (item.get("post_record") or {}).get("observations", []):
        parts.append(f"{obs['location']}: {obs['quote']}")
    return "\n".join(parts)


def _image_part(path):
    b64 = base64.b64encode(Path(path).read_bytes()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}


def claims(item: dict, effort="low", key=None) -> tuple[list[dict], dict]:
    """The claims in a post. Returns (claims, raw call result)."""
    content = [_image_part(item["image"])] if item.get("image") else []
    content.append({"type": "text", "text": post_text(item)})
    res = llm.chat([{"role": "system", "content": CLAIMS_SYSTEM}, {"role": "user", "content": content}],
                   effort=effort, key=key, max_tokens=4000)
    obj = llm.json_object(res.get("text")) or {}
    out = []
    for c in (obj.get("iddialar") or [])[:4] if isinstance(obj, dict) else []:
        if isinstance(c, dict) and (c.get("sorgu") or c.get("metin")):
            rule = str(c.get("kural") or "").strip("` ")
            out.append({"text": str(c.get("metin") or ""), "rule": rule if rule in FAMILIES else None,
                        "query": str(c.get("sorgu") or c.get("metin"))})
    return out, res


def for_claims(index, claim_list, respondent="", compliant=True, method="hybrid"):
    """[(claim, violation record, cleared record or None)] from a fact-pattern Index."""
    other = lambda d: not (respondent and keys.shared(d.get("respondent", ""), respondent))
    out, seen = [], set()
    for c in claim_list:
        q = f"{c['query']}\n{c['text']}"
        fam = c["rule"]
        viol = index.search(q, k=1, method=method,
                            keep=lambda d: d["violation"] and d["id"] not in seen and other(d)
                            and (fam is None or fam in d["families"]))
        ok = index.search(q, k=1, method=method,
                          keep=lambda d: not d["violation"] and d["id"] not in seen and other(d)) if compliant else []
        v, o = (viol[0][0] if viol else None), (ok[0][0] if ok else None)
        seen |= {d["id"] for d in (v, o) if d}
        if v or o:
            out.append((c, v, o))
    return out


def whole_post(index, item, k=5, respondent="", method="hybrid"):
    """The k closest decisions to the whole post (part 2 and 5 without claims)."""
    other = lambda d: not (respondent and keys.shared(d.get("respondent", ""), respondent))
    return [d for d, _ in index.search(post_text(item), k=k, method=method, keep=other)]


def closest_cleared(index, item, k=1, exclude=(), respondent="", method="hybrid"):
    """The k closest decisions the Board cleared (part 4: what passes, next to what fails)."""
    other = lambda d: not (respondent and keys.shared(d.get("respondent", ""), respondent))
    return [d for d, _ in index.search(post_text(item), k=k, method=method,
                                       keep=lambda d: not d["violation"] and d["id"] not in exclude and other(d))]


def _arts(d):
    return ", ".join(d["articles"][:6]) or "-"


def _record(d, n, compliant):
    old = " (1 Temmuz 2026 değişikliğinden önce)" if d["date"] < "2026-07-01" else ""
    if d["violation"]:
        lines = [f"[{n}] Kurul kararı {d['date']}{old}: İHLAL (Madde {_arts(d)})",
                 f"    Olgu: {d['pattern']}", f"    Belirleyici: {d['decisive']}"]
        if compliant and d.get("fix"):
            lines.append(f"    Uygun hâli: {d['fix']}")
    else:
        lines = [f"[{n}] Kurul kararı {d['date']}{old}: İHLAL YOK",
                 f"    Olgu: {d['pattern']}", f"    Belirleyici: {d['decisive']}"]
    return "\n".join(lines)


HEADER = ("BENZER KURUL KARARLARI\nAşağıdakiler geçmiş Reklam Kurulu kararlarının özetleridir ve yalnızca bağlam "
          "içindir. Değerlendirilecek paylaşım bunlardan biri değildir; kendi içeriğine göre karar ver.")


def claims_block(matches, compliant=True) -> tuple[str, list[dict]]:
    """Context text and the numbered decisions it cites, in order."""
    lines, cited = [HEADER], []
    for c, v, o in matches:
        lines.append(f"\nPaylaşımdaki öğe: \"{c['text']}\"" + (f" (kural: {c['rule']})" if c["rule"] else ""))
        for d in (v, o if compliant else None):
            if d:
                cited.append(d)
                lines.append(_record(d, len(cited), compliant))
    return "\n".join(lines), cited


def records_block(records, compliant=False) -> tuple[str, list[dict]]:
    lines = [HEADER] + [_record(d, n, compliant) for n, d in enumerate(records, 1)]
    return "\n".join(lines), list(records)
