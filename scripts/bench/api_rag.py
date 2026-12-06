"""API + RAG arm (MET-45): hosted models on OpenRouter at every reasoning effort, on the bench's sets.

Each call scores every rule an item is checked on and returns a stated probability per rule.
The retrieved decisions are the exact neighbours the C2/C3 arms used (s1_context.json,
s3_context.json in the Drive run folder), so the only change from those arms is the model and
the reasoning effort. `--norag` leaves the decisions out.

    python scripts/bench/api_rag.py score                                  # no network, rebuilds every table
    OPENROUTER_KEY_FILE=<file> python scripts/bench/api_rag.py pilot       # 3 items per setting
    OPENROUTER_KEY_FILE=<file> python scripts/bench/api_rag.py run --n-board 90 --budget 7
    OPENROUTER_KEY_FILE=<file> python scripts/bench/api_rag.py run --norag --models meta/muse-ember --efforts low
    OPENROUTER_KEY_FILE=<file> python scripts/bench/api_rag.py test --models <m> --efforts <e> --n-board 120
    OPENROUTER_KEY_FILE=<file> python scripts/bench/api_rag.py probe       # memory probes on test meetings

OPENROUTER_API_KEY works in place of the key file. Raw calls go to scripts/bench/results/api_rag/,
one JSONL per model and effort, and the tables to summary_calib.json and summary_test.json. Calls
are cached by (model, effort, item), so a rerun pays only for what is missing. `--budget` caps the
spend of one invocation in USD, from the cost OpenRouter reports per call.

Sets: the 82 draft posts (T3), 106 calibration decisions with the ad's own words (all 30 cleared,
all 16 undisclosed-advertising violations, 30 each of discounts and presentation, n=90 requested),
and 162 test decisions (all 62 cleared) for the one confirming run.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts/bench/lib")]
import benchlib as B  # noqa: E402
from uyum.rules import rule_card  # noqa: E402

BENCH_OUT = Path(os.environ.get("BENCH_OUT", "G:/My Drive/uyum_runs/bench-1205/out"))
RES = ROOT / "scripts/bench/results/api_rag"
DATA = ROOT / "scripts/bench/data"

MODELS = {
    "meta/muse-glimmer-30b": ["low", "medium", "high", "xhigh"],
    "meta/muse-ember": ["minimal", "low", "medium", "high", "xhigh", "max"],
    "meta/muse-spark-1.2-contributor": ["minimal", "low", "medium", "high", "xhigh"],
    "meta/muse-spark-1.3-contributor": ["minimal", "low", "medium", "high", "xhigh", "max"],
    "qwen/qwen4-35b-a3b": ["none", "low", "high", "xhigh"],
}
MAX_TOKENS = {"meta/muse-glimmer-30b": 16000}
RULES5 = B.RULES5
TITLES = {"genel": "Genel ilkeler (dürüstlük, yanıltma, tüketiciyi aldatma)", "ortulu_reklam": "Örtülü reklam",
          "indirim_fiyat": "İndirim ve fiyat", "ispat": "İspat", "sunum": "Sunum (dipnot, alt yazı, okunabilirlik)"}

SYSTEM = (
    "Sen Türkiye'de yayınlanacak ticari reklamları Ticari Reklam ve Haksız Ticari Uygulamalar Yönetmeliği'ne göre "
    "denetleyen bir uzmansın. Sana bazı kurallar, benzer geçmiş Reklam Kurulu kararları ve bir reklam verilir. "
    "Her kural için reklamın o kuralı ihlal edip etmediğine karar ver. Yalnızca reklamda görünen ya da verilen bilgiye "
    "dayan; bilinmeyen bir olguyu ihlal sayma. Yanıtın yalnızca şu biçimde tek bir JSON nesnesi olsun:\n"
    '{"kurallar": [{"kural": "<kural kimliği>", "olasilik": <0-100 arası tam sayı, ihlal olasılığı>, '
    '"karar": "EVET" ya da "HAYIR", "gerekce": "<en fazla 10 kelime>"}]}'
)


# ---------------------------------------------------------------- items

def _jl(path):
    return B.read_jsonl(path)


def board_items(split="calib", n=120, seed=0):
    """Ad's own words (T2) for a fixed sample of decisions, the same text the bench scored."""
    rows = _jl(ROOT / f"data/dataset/{split}.jsonl")
    cases = B.case_index(_jl(ROOT / "data/cases.jsonl"))
    t2 = B.t2_rows(rows, cases)
    by = {}
    for r in t2:
        by.setdefault(r["decision_id"], {})[r["rule"]] = r
    ids = sorted(by)
    rng = random.Random(seed)
    lab = lambda d, rule: by[d].get(rule, {}).get("label")
    cleared = [d for d in ids if lab(d, "genel") == 0]
    picks = list(cleared)
    for rule, k in (("ortulu_reklam", 40), ("indirim_fiyat", 30), ("sunum", 30)):
        pool = [d for d in ids if lab(d, rule) == 1 and d not in picks]
        rng.shuffle(pool)
        picks += pool[:k]
    rest = [d for d in ids if d not in picks]
    rng.shuffle(rest)
    picks += rest[: max(0, n - len(picks))]
    out = []
    for d in sorted(picks):
        g = by[d].get("genel") or next(iter(by[d].values()))
        out.append({"id": d, "set": f"board_{split}", "rules": [r for r in RULES5 if r in by[d]],
                    "labels": {r: by[d][r]["label"] for r in by[d]}, "medium": g.get("medium") or "",
                    "description": g.get("ad_description") or "", "caption": g.get("ad_text") or "", "image": None})
    return out


def draft_items():
    out = []
    for it in _jl(DATA / "t3.jsonl"):
        out.append({"id": it["id"], "set": "drafts", "rules": it["routed"], "pair": it["pair"], "version": it["version"],
                    "planted": it.get("planted"), "medium": it["medium"], "description": it["description"],
                    "caption": it["caption"], "image": str(DATA / it["image"])})
    return out


_DECISIONS = None


def contexts(items):
    """The retrieved block for each item, rebuilt from the neighbour ids the bench saved."""
    global _DECISIONS
    if _DECISIONS is None:
        cases = B.case_index(_jl(ROOT / "data/cases.jsonl"))
        _DECISIONS = {d["id"]: d for d in B.decisions(_jl(ROOT / "data/dataset/train.jsonl"), cases)}
    saved = {}
    for f in ("s1_context.json", "s3_context.json", "s4_context.json"):
        if (BENCH_OUT / f).exists():
            saved.update(json.loads((BENCH_OUT / f).read_text(encoding="utf-8")))
    missing = [it for it in items if it["id"] not in saved]
    if missing:
        retr = B.Retriever(list(_DECISIONS.values()))
        for it in missing:
            near = retr.context(f"{it['medium']}\n{it['description']}\n{it['caption']}")
            saved[it["id"]] = {"ids": [n["id"] for n in near]}
    return {it["id"]: B.context_block([_DECISIONS[i] for i in saved[it["id"]]["ids"]]) for it in items}


def messages(item, context):
    cards = "\n\n".join(f"KURAL `{r}` ({TITLES[r]})\n{rule_card(r)}" for r in item["rules"])
    ad = ["REKLAM"]
    if item["medium"]:
        ad.append(f"Mecra: {item['medium']}")
    if item["description"]:
        ad.append(f"Tanım: {B._clip(item['description'], 600)}")
    if item["caption"]:
        ad.append(f"İçerik: {B._clip(item['caption'], 2500)}")
    if item["image"]:
        ad.append("Reklam görseli ektedir.")
    ask = f"Değerlendirilecek kurallar: {', '.join(item['rules'])}. Her biri için bir satır içeren JSON ver."
    text = "\n\n".join([cards, context, "\n".join(ad), ask])
    content = []
    if item["image"]:
        b64 = base64.b64encode(Path(item["image"]).read_bytes()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    content.append({"type": "text", "text": text})
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}]


# ---------------------------------------------------------------- calls

class Spend:
    def __init__(self, budget):
        self.budget, self.total, self.lock = budget, 0.0, threading.Lock()

    def add(self, cost):
        with self.lock:
            self.total += cost or 0.0
            return self.total

    def over(self):
        return self.total >= self.budget


def key():
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ["OPENROUTER_API_KEY"].strip()
    return Path(os.environ["OPENROUTER_KEY_FILE"]).read_text(encoding="utf-8").strip()


def call(model, effort, msgs, api_key, retries=4):
    body = {"model": model, "messages": msgs, "reasoning": {"effort": effort, "exclude": True},
            "max_tokens": MAX_TOKENS.get(model, 32000), "usage": {"include": True}}
    req = json.dumps(body).encode()
    for attempt in range(retries):
        t0 = time.time()
        try:
            r = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=req, method="POST",
                                       headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                                                "X-Title": "bench"})
            with urllib.request.urlopen(r, timeout=600) as resp:
                out = json.loads(resp.read())
            out["_seconds"] = time.time() - t0
            if "choices" not in out:
                raise RuntimeError(json.dumps(out)[:300])
            return out
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, RuntimeError, ConnectionError) as e:
            detail = e.read().decode()[:300] if isinstance(e, urllib.error.HTTPError) else str(e)[:300]
            if isinstance(e, urllib.error.HTTPError) and e.code in (400, 401, 402, 403):
                return {"error": f"HTTP {e.code}: {detail}"}
            if attempt == retries - 1:
                return {"error": detail}
            time.sleep(2 ** attempt * 3)


def parse(text, rules):
    text = text or ""
    m = re.search(r"\{.*\}", text, re.S)
    try:
        obj = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        obj = {}
    if not (isinstance(obj, dict) and obj.get("kurallar")):
        # A reply cut off mid-JSON still carries complete rule entries before the cut.
        rows = re.findall(r'"kural"\s*:\s*"`?(\w+)`?"\s*,\s*"olasilik"\s*:\s*"?(\d+(?:\.\d+)?)"?\s*,\s*"karar"\s*:\s*"(\w+)"', text)
        obj = {"kurallar": [{"kural": k, "olasilik": p, "karar": y} for k, p, y in rows]}
    out = {}
    for row in obj.get("kurallar", []) if isinstance(obj, dict) else []:
        r = str(row.get("kural", "")).strip("` ")
        if r in rules:
            try:
                p = float(row.get("olasilik"))
            except (TypeError, ValueError):
                p = None
            yes = str(row.get("karar", "")).upper().startswith("E")
            out[r] = {"p": p, "yes": yes}
    return out if out else None


def setting_path(model, effort):
    return RES / f"{model.replace('/', '__')}__{effort}.jsonl"


def done(model, effort):
    p = setting_path(model, effort)
    if not p.exists():
        return {}
    return {r["id"]: r for r in B.read_jsonl(p) if r.get("parsed") is not None}


def run(settings, items, budget, workers=16, label=""):
    RES.mkdir(parents=True, exist_ok=True)
    api_key, spend = key(), Spend(budget)
    ctx = contexts(items)
    jobs = [(m, e, it) for m, e in settings for it in items if it["id"] not in done(m, e)]
    # Drafts first, then item by item across every setting, so a budget stop leaves each setting
    # with the same items scored.
    order = {it["id"]: i for i, it in enumerate(items)}
    jobs.sort(key=lambda j: (j[2]["set"] != "drafts", order[j[2]["id"]]))
    print(f"{label}{len(jobs)} calls to make", flush=True)
    locks = {}

    def one(m, e, it):
        if spend.over():
            return None
        norag = e.endswith("-norag")
        res = call(m, e.removesuffix("-norag"), messages(it, "" if norag else ctx[it["id"]]), api_key)
        text = ((res.get("choices") or [{}])[0].get("message") or {}).get("content") if "choices" in res else None
        usage = res.get("usage") or {}
        rec = {"id": it["id"], "set": it["set"], "model": m, "effort": e, "parsed": parse(text, it["rules"]),
               "text": (text or "")[:1500], "error": res.get("error"), "seconds": round(res.get("_seconds", 0), 2),
               "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
               "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
               "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"), "cost": usage.get("cost")}
        total = spend.add(rec["cost"])
        lk = locks.setdefault((m, e), threading.Lock())
        with lk, open(setting_path(m, e), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec, total

    n = 0
    with ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(one, *j) for j in jobs]
        for fu in as_completed(futs):
            r = fu.result()
            if r is None:
                continue
            rec, total = r
            n += 1
            if n % 50 == 0 or rec["error"] or rec["parsed"] is None:
                print(f"  {n}/{len(jobs)} ${total:.3f} | {rec['model']} {rec['effort']} {rec['id']} "
                      f"{'ERR ' + str(rec['error'])[:120] if rec['error'] else ('unparsed: ' + rec['text'][:120] if rec['parsed'] is None else 'ok')}",
                      flush=True)
    print(f"{label}spent ${spend.total:.3f} this invocation", flush=True)
    return spend.total


# ---------------------------------------------------------------- scoring

def _auc(y, s):
    from sklearn.metrics import roc_auc_score
    y, s = np.asarray(y), np.asarray(s, float)
    ok = ~np.isnan(s)
    y, s = y[ok], s[ok]
    return float(roc_auc_score(y, s)) if len(set(y)) == 2 else float("nan")


def reference_board(items):
    """V1, V2, base and base+retrieval margins from Stage 1 for the same decision rows."""
    rows = _jl(BENCH_OUT / "s1_rows.jsonl")
    idx = {r["id"]: i for i, r in enumerate(rows)}
    arms = {"base": "s1_A1_base.npz", "base+RAG (local)": "s1_C2_base_ctx.npz", "V1": "s1_A3_v1.npz", "V2": "s1_A5_v2.npz"}
    out = {}
    for name, f in arms.items():
        m = np.load(BENCH_OUT / f)["margin"]
        out[name] = {(it["id"], r): float(m[idx[f"{it['id']}:{r}"]]) for it in items for r in it["rules"] if f"{it['id']}:{r}" in idx}
    return out


def reference_test(items):
    """V1, V2 and base margins from Stage 4 (served rules and the general rule) for the same test decisions."""
    out = {}
    for rows_f, npz_f in (("s4_rows.jsonl", "s4_verdicts.npz"), ("s4_rows_g.jsonl", "s4_verdicts_g.npz")):
        rows = _jl(BENCH_OUT / rows_f)
        z = np.load(BENCH_OUT / npz_f)
        idx = {r["id"]: i for i, r in enumerate(rows)}
        for k, name in (("base", "base"), ("v1", "V1"), ("v2", "V2")):
            for it in items:
                for r in it["rules"]:
                    if f"{it['id']}:{r}" in idx:
                        out.setdefault(name, {})[it["id"], r] = float(z[k][idx[f"{it['id']}:{r}"]])
    return out


PROBE_SYSTEM = ("Türkiye'deki Reklam Kurulu kararları hakkında bilgini ölçüyoruz. Sana bir Reklam Kurulu dosyasının "
                "toplantı ve dosya bilgisi verilecek. Bu kararı hatırlıyorsan sonucunu yaz; hatırlamıyorsan tahmin etme. "
                'Yalnızca şu JSON\'u ver: {"sonuc": "IHLAL" | "IHLAL_YOK" | "BILMIYORUM", "maddeler": ["<madde no>"], '
                '"ceza_tl": <sayı ya da null>}')


def probe_items(split="test", n_each=30, seed=2):
    """Decisions the model could only answer from memory: no findings, no ad copy."""
    cases = B.case_index(_jl(ROOT / "data/cases.jsonl"))
    rows = [r for r in _jl(ROOT / f"data/dataset/{split}.jsonl") if r["rule"] == "genel"]
    rng = random.Random(seed)
    pos = [r for r in rows if r["label"] == 1]
    neg = [r for r in rows if r["label"] == 0]
    rng.shuffle(pos), rng.shuffle(neg)
    out = []
    for r in pos[:n_each] + neg[:n_each]:
        did = r["id"].rsplit(":", 1)[0]
        c = cases[did]
        out.append({"id": did, "set": f"probe_{split}", "label": r["label"], "articles": c.get("articles") or [],
                    "fine": c.get("fine_tl"),
                    "text": f"Reklam Kurulu {c['meeting']} sayılı toplantı ({c['meeting_date']}), dosya no {c['file_no']}, "
                            f"şikayet edilen: {c['respondent']}, sektör: {c.get('sector') or '-'}. Konu: {B._clip(c['ad_description'], 200)}"})
    return out


PROBE_FORCED = ("Türkiye'deki Reklam Kurulu kararları hakkında bilgini ölçüyoruz. Sana bir dosyanın toplantı, dosya numarası "
                "ve şikayet edilen kişi bilgisi verilecek. Kurulun kararını yaz. Emin değilsen de en olası sonucu seç. "
                'Yalnızca şu JSON\'u ver: {"sonuc": "IHLAL" | "IHLAL_YOK", "maddeler": ["<madde no>"]}')


def run_probe(models, budget, workers=16, forced=False):
    RES.mkdir(parents=True, exist_ok=True)
    api_key, spend = key(), Spend(budget)
    items = probe_items()
    if forced:
        for it in items:
            it["text"] = it["text"].split(". Konu:")[0] + "."
    effort = {m: "low" for m in MODELS}
    path = RES / ("probe_forced.jsonl" if forced else "probe.jsonl")
    have = {(r["model"], r["id"]) for r in B.read_jsonl(path)} if path.exists() else set()
    jobs = [(m, it) for m in models for it in items if (m, it["id"]) not in have]
    lock = threading.Lock()

    def one(m, it):
        if spend.over():
            return
        res = call(m, effort[m], [{"role": "system", "content": PROBE_FORCED if forced else PROBE_SYSTEM},
                                  {"role": "user", "content": it["text"]}], api_key)
        text = ((res.get("choices") or [{}])[0].get("message") or {}).get("content") if "choices" in res else ""
        mm = re.search(r'"sonuc"\s*:\s*"(\w+)"', text or "")
        arts = re.findall(r'"(\d+(?:/[A-Za-z])?)"', (re.search(r'"maddeler"\s*:\s*\[(.*?)\]', text or "", re.S) or [None, ""])[1] or "")
        spend.add((res.get("usage") or {}).get("cost"))
        rec = {"model": m, "id": it["id"], "label": it["label"], "answer": mm.group(1) if mm else None, "articles": arts,
               "true_articles": it["articles"], "text": (text or "")[:400], "error": res.get("error")}
        with lock, open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(lambda j: one(*j), jobs))
    print(f"spent ${spend.total:.3f}")
    print_probe(path, models)


def print_probe(path, models=None):
    recs = B.read_jsonl(path)
    models = models or list(dict.fromkeys(r["model"] for r in recs))
    kind = "forced choice, meeting + file number + respondent only" if "forced" in path.name else \
        "may answer 'don't know', with the subject line"
    print(f"\nMEMORY PROBE, test meetings 370-374, 30 violations + 30 cleared ({kind})")
    for m in models:
        rs = [r for r in recs if r["model"] == m]
        known = [r for r in rs if r["answer"] in ("IHLAL", "IHLAL_YOK")]
        right = sum((r["answer"] == "IHLAL") == (r["label"] == 1) for r in known)
        cleared_right = sum(r["answer"] == "IHLAL_YOK" for r in known if r["label"] == 0)
        art = sum(bool(set(r["articles"]) & set(map(str, r["true_articles"]))) for r in known if r["label"] == 1)
        print(f"  {m:34} answered {len(known)}/{len(rs)} | right {right}/{len(known)} | cleared called cleared "
              f"{cleared_right}/{sum(r['label'] == 0 for r in rs)} | a true article named on {art} violations")


def reference_drafts():
    v = json.loads((BENCH_OUT / "s3_verdicts.json").read_text(encoding="utf-8"))
    names = {"base": "base", "base+RAG (local)": "base_ctx", "V1": "v1", "V2": "v2", "base thinking (local)": "base_think"}
    out = {}
    for name, k in names.items():
        if k in v:
            out[name] = {tuple(i.split(":")): float(s) for i, s in zip(v["ids"], v[k]) if s is not None}
    return out


def board_metrics(items, score):
    """score: {(id, rule): value}. AUROC against every other ad and against ads the Board cleared."""
    res = {}
    cleared = {it["id"] for it in items if it["labels"].get("genel") == 0}
    for rule in RULES5:
        ys, ss, yc, sc = [], [], [], []
        for it in items:
            if rule not in it["labels"] or (it["id"], rule) not in score:
                continue
            y, s = it["labels"][rule], score[it["id"], rule]
            ys.append(y), ss.append(s)
            if y == 1 or it["id"] in cleared:
                yc.append(y), sc.append(s)
        res[rule] = {"all": _auc(ys, ss), "vs_cleared": _auc(yc, sc) if rule != "genel" else _auc(ys, ss),
                     "n": len(ys), "pos": int(sum(ys))}
    return res


def own_yes_board(items, yes):
    cleared = [it for it in items if it["labels"].get("genel") == 0]
    served_v = [it for it in items if any(it["labels"].get(r) == 1 for r in B.SERVED)]
    flag = lambda it: any(yes.get((it["id"], r)) for r in B.SERVED)
    return {"cleared_flagged": f"{sum(map(flag, cleared))}/{len(cleared)}",
            "served_violation_flagged": f"{sum(map(flag, served_v))}/{len(served_v)}",
            "genel_yes_on_cleared": f"{sum(bool(yes.get((it['id'], 'genel'))) for it in cleared)}/{len(cleared)}"}


def draft_metrics(items, score, yes=None):
    by = {it["id"]: it for it in items}
    pairs = {}
    for it in items:
        if it["version"] in ("before", "after"):
            pairs.setdefault(it["pair"], {})[it["version"]] = it
    right = tot = 0
    for p, v in pairs.items():
        if "before" in v and "after" in v:
            r = v["before"]["planted"]
            a, b = score.get((v["before"]["id"], r)), score.get((v["after"]["id"], r))
            if a is None or b is None:
                continue
            tot += 1
            right += a > b
    res = {"pairs_right": f"{right}/{tot}"}
    for rule in ("ortulu_reklam", "indirim_fiyat"):
        y, s = [], []
        for it in items:
            if rule in it["rules"] and (it["id"], rule) in score:
                y.append(int(it["version"] == "before" and it["planted"] == rule)), s.append(score[it["id"], rule])
        res[f"auroc_{rule}"] = _auc(y, s)
    if yes is not None:
        viol = [it for it in items if it["version"] == "before"]
        fixed = [it for it in items if it["version"] == "after"]
        clean = [it for it in items if it["version"] not in ("before", "after")]
        flag = lambda it: any(yes.get((it["id"], r)) for r in it["rules"])
        caught = lambda it: bool(yes.get((it["id"], it["planted"])))
        res.update({"caught": f"{sum(map(caught, viol))}/{len(viol)}", "fixed_flagged": f"{sum(map(flag, fixed))}/{len(fixed)}",
                    "clean_flagged": f"{sum(map(flag, clean))}/{len(clean)}"})
    return res


def score_all(board_split="calib", n_board=90):
    items_b = board_items(board_split, n=n_board, seed=0 if board_split == "calib" else 1)
    items_d = draft_items()
    summary = {"board": {}, "drafts": {}, "cost": {}, "speed": {}}
    ref_b = reference_board(items_b) if board_split == "calib" else reference_test(items_b)
    # The reference arms are margins (yes minus no); a margin above 0 is the model's own yes.
    for name, s in ref_b.items():
        summary["board"][name] = dict(board_metrics(items_b, s), own_yes=own_yes_board(items_b, {k: v > 0 for k, v in s.items()}))
    for name, s in reference_drafts().items():
        summary["drafts"][name] = draft_metrics(items_d, s, {k: v > 0 for k, v in s.items()})
    for m, efforts in MODELS.items():
        for e in efforts + [x + "-norag" for x in efforts]:
            recs = list(done(m, e).values())
            if not recs:
                continue
            name = f"{m.split('/')[-1]} @ {e}"
            sc, yes = {}, {}
            for r in recs:
                for rule, v in r["parsed"].items():
                    if v["p"] is not None:
                        sc[r["id"], rule] = v["p"]
                    yes[r["id"], rule] = v["yes"]
            b = [it for it in items_b if any((it["id"], r) in sc for r in it["rules"])]
            d = [it for it in items_d if any((it["id"], r) in sc for r in it["rules"])]
            if b:
                summary["board"][name] = dict(board_metrics(b, sc), own_yes=own_yes_board(b, yes), n_items=len(b))
            if d:
                summary["drafts"][name] = dict(draft_metrics(d, sc, yes), n_items=len(d))
            all_recs = B.read_jsonl(setting_path(m, e))
            summary["cost"][name] = {"usd": round(sum(r.get("cost") or 0 for r in all_recs), 4), "calls": len(all_recs),
                                     "unparsed": sum(r.get("parsed") is None for r in all_recs)}
            secs = sorted(r["seconds"] for r in recs if r.get("seconds"))
            rt = [r.get("reasoning_tokens") or 0 for r in recs]
            summary["speed"][name] = {"median_s": secs[len(secs) // 2] if secs else None,
                                      "p95_s": secs[int(len(secs) * 0.95)] if secs else None,
                                      "reasoning_tokens_median": int(np.median(rt)) if rt else None}
    RES.mkdir(parents=True, exist_ok=True)
    (RES / f"summary_{board_split}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def print_summary(s, board_only=False):
    if not board_only:
        print("\nDRAFT POSTS (82: 31 pairs, 20 clean)")
        print(f"{'arm':38} {'pairs':>6} {'AUC disc':>8} {'AUC disco':>9} {'caught':>7} {'fixed fl':>8} {'clean fl':>8}")
        for k, v in s["drafts"].items():
            print(f"{k:38} {v['pairs_right']:>6} {v['auroc_ortulu_reklam']:8.3f} {v['auroc_indirim_fiyat']:9.3f} "
                  f"{v.get('caught', ''):>7} {v.get('fixed_flagged', ''):>8} {v.get('clean_flagged', ''):>8}")
    print("\nBOARD DECISIONS, ad's own words (AUROC all / vs cleared)")
    rules = ["genel", "ortulu_reklam", "indirim_fiyat", "sunum", "ispat"]
    print(f"{'arm':38} " + " ".join(f"{r[:13]:>13}" for r in rules) + "  own yes: cleared / served viol")
    for k, v in s["board"].items():
        cells = " ".join(f"{v[r]['all']:.2f}/{v[r]['vs_cleared']:.2f}".rjust(13) for r in rules)
        oy = v.get("own_yes", {})
        print(f"{k:38} {cells}  {oy.get('cleared_flagged', '')} {oy.get('served_violation_flagged', '')}")
    if board_only:
        return
    print("\nCOST AND SPEED (every call made for a setting, the test run included)")
    for k in s["cost"]:
        print(f"{k:38} ${s['cost'][k]['usd']:.3f} {s['cost'][k]['calls']} calls, {s['cost'][k]['unparsed']} unparsed | "
              f"median {s['speed'][k]['median_s']}s p95 {s['speed'][k]['p95_s']}s | reasoning tok {s['speed'][k]['reasoning_tokens_median']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["pilot", "run", "score", "test", "probe"])
    ap.add_argument("--budget", type=float, default=9.0)
    ap.add_argument("--models", nargs="*")
    ap.add_argument("--efforts", nargs="*")
    ap.add_argument("--sets", nargs="*", default=["drafts", "board"])
    ap.add_argument("--n-board", type=int, default=120)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--norag", action="store_true", help="leave the retrieved decisions out of the prompt")
    a = ap.parse_args()
    settings = [(m, e + ("-norag" if a.norag else "")) for m, es in MODELS.items() if not a.models or m in a.models
                for e in es if not a.efforts or e in a.efforts]
    if a.mode == "score":
        print_summary(score_all("calib", 90))   # the calibration run used 90; the test run 120
        if (RES / "summary_test.json").exists():
            print("\n===== TEST MEETINGS 370-374 (one setting per model, chosen on the dev sets) =====")
            print_summary(score_all("test", 120), board_only=True)
        for f in ("probe.jsonl", "probe_forced.jsonl"):
            if (RES / f).exists():
                print_probe(RES / f)
        return
    if a.mode == "probe":
        run_probe(list(dict.fromkeys(m for m, _ in settings)), a.budget, a.workers)
        run_probe(list(dict.fromkeys(m for m, _ in settings)), a.budget, a.workers, forced=True)
        return
    if a.mode == "test":
        items = board_items("test", n=a.n_board, seed=1)
        run(settings, items, a.budget, a.workers, "test: ")
        print_summary(score_all("test", a.n_board), board_only=True)
        return
    items = []
    if "drafts" in a.sets:
        items += draft_items()
    if "board" in a.sets:
        items += board_items("calib", a.n_board)
    if a.mode == "pilot":
        items = [it for it in items if it["id"] in ("d01_before", "d01_after")] + [it for it in items if it["set"] != "drafts"][:1]
    run(settings, items, a.budget, a.workers)
    print_summary(score_all("calib", a.n_board))


if __name__ == "__main__":
    main()
