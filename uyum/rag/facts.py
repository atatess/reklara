"""One extraction pass over Board decisions (MET-46, part 2).

Each decision becomes a record of what the ad claimed, the fact pattern in generic words, the articles the
Board cited, the outcome, what decided it, and how a compliant version would differ. The last field gives
a compliant counterpart for every violation (part 4). Search runs over these records, not over the raw
decision, so an ad matches decisions with the same facts rather than the same product.

    python -m uyum.rag.facts --split train      # writes data/rag/facts_train.jsonl, cached per decision
"""
from __future__ import annotations

import argparse
import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from uyum.rag import llm
from uyum.rules import RULES, base_article

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/rag"
FAMILIES = [r for r in RULES if r != "genel"]

SYSTEM = (
    "Türkiye'deki Reklam Kurulu kararlarını bir arama dizini için özetliyorsun. Sana bir kararın reklam tanımı, "
    "reklamdan alıntılar, Kurulun tespitleri ve gerekçesi verilir. Marka, ürün ve şirket adı kullanmadan, başka "
    "reklamlara da uyacak genel ifadelerle yaz. Yalnızca şu JSON nesnesini ver:\n"
    '{"iddialar": ["reklamdaki ana iddia ya da ifade, en fazla 3, her biri en fazla 15 kelime"], '
    '"olgu": "olgu kalıbı: reklamda ne vardı ya da ne eksikti, en fazla 30 kelime", '
    '"konu": ["incelenen kural aileleri, şunlardan: ' + ", ".join(FAMILIES) + '"], '
    '"belirleyici": "kararı belirleyen husus, en fazla 25 kelime", '
    '"uygun_hali": "ihlal varsa reklamın uygun hâli için gereken değişiklik, en fazla 25 kelime; ihlal yoksa boş", '
    '"anahtar": ["arama terimi", "en fazla 8"]}'
)


def family(articles: list[str]) -> list[str]:
    cited = {base_article(a) for a in articles}
    return [r for r in FAMILIES if cited & set(RULES[r]["articles"])]


def _clip(s, n):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


def prompt(d: dict) -> list[dict]:
    outcome = "İHLAL" if d["y"].get("genel") == 1 else "İHLAL YOK"
    arts = ", ".join(d["articles"][:10]) or "-"
    text = "\n".join([
        f"Mecra: {d['medium'] or '-'}", f"Reklam tanımı: {_clip(d['desc'], 400)}",
        "Reklamdan alıntılar: " + (_clip(" | ".join(d["quotes"]), 1200) or "-"),
        f"Kurulun tespitleri: {_clip(d['find'], 1500)}",
        f"Kurul gerekçesi: {_clip(d['ruling'], 1500)}",
        f"Sonuç: {outcome}. Kurulun dayandığı maddeler: {arts}"])
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]


def record(d: dict, obj: dict | None) -> dict:
    obj = obj if isinstance(obj, dict) else {}
    lst = lambda k, n: [str(x) for x in (obj.get(k) or []) if str(x).strip()][:n] if isinstance(obj.get(k), list) else []
    fams = family(d["articles"])
    topics = [t for t in lst("konu", 5) if t in FAMILIES]
    return {"id": d["id"], "meeting": d["meeting"], "date": d["date"], "medium": d["medium"], "desc": d["desc"],
            "violation": d["y"].get("genel") == 1, "articles": d["articles"], "families": fams or topics,
            "labels": d["y"], "claims": lst("iddialar", 3), "pattern": str(obj.get("olgu") or ""),
            "decisive": str(obj.get("belirleyici") or ""), "fix": str(obj.get("uygun_hali") or ""),
            "keywords": lst("anahtar", 8), "parsed": bool(obj)}


def extract(decisions: list[dict], path: Path, effort="low", workers=16, budget=2.0) -> list[dict]:
    """Extract every decision not already in `path`. Appends as it goes, so an interrupted run resumes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    have = {}
    if path.exists():
        have = {r["id"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if r.get("parsed")}
    todo = [d for d in decisions if d["id"] not in have]
    key, lock, spent = llm.api_key(), threading.Lock(), [0.0]
    print(f"{len(have)} cached, {len(todo)} to extract", flush=True)

    def one(d):
        if spent[0] >= budget:
            return None
        res = llm.chat(prompt(d), effort=effort, key=key, max_tokens=4000)
        rec = record(d, llm.json_object(res.get("text")))
        rec["cost"] = (res.get("usage") or {}).get("cost")
        with lock:
            spent[0] += rec["cost"] or 0
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    with ThreadPoolExecutor(workers) as ex:
        for n, fu in enumerate(as_completed([ex.submit(one, d) for d in todo]), 1):
            if n % 250 == 0:
                print(f"  {n}/{len(todo)} ${spent[0]:.3f}", flush=True)
    print(f"spent ${spent[0]:.3f}", flush=True)
    return load(path)


def load(path: Path) -> list[dict]:
    """Latest parsed record per decision."""
    out = {}
    for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
        if r.get("parsed") or r["id"] not in out:
            out[r["id"]] = r
    return list(out.values())


def main():
    import sys

    sys.path.insert(0, str(ROOT / "scripts/bench/lib"))
    import benchlib as B

    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="train")
    ap.add_argument("--effort", default="low")
    ap.add_argument("--budget", type=float, default=2.0)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    cases = B.case_index(B.read_jsonl(ROOT / "data/cases.jsonl"))
    ds = B.decisions(B.read_jsonl(ROOT / f"data/dataset/{a.split}.jsonl"), cases)
    if a.limit:
        ds = ds[: a.limit]
    recs = extract(ds, OUT / f"facts_{a.split}.jsonl", effort=a.effort, budget=a.budget)
    print(f"{sum(r['parsed'] for r in recs)}/{len(recs)} parsed")


if __name__ == "__main__":
    main()
