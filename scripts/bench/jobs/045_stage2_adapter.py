# Stage 2, adapter arm. Same protocol and the same rows as 020_stage2.py: reasoning strength medium, at most
# 512 reasoning tokens, margin read at the first answer token. The adapters were trained only at the
# no-thinking answer position, so this runs them outside their training setup. Results are added to s2_summary.json.
import json, random, shutil, time
from pathlib import Path

import numpy as np
import torch

BUNDLE_DIR = use_bundle("{{BUNDLE}}", "{{BUNDLE_SHA}}")
import benchlib as B
from uyum import metrics
from uyum import model as M

if "model" not in NS:
    model, processor = M.load()
D = BUNDLE_DIR / "data"
cases = B.case_index(B.read_jsonl(D / "cases.jsonl"))
t2 = B.t2_rows([r for r in B.read_jsonl(D / "dataset/calib.jsonl") if r["rule"] in B.RULES5], cases)
if NS.get("DRY"):
    keep = set(sorted({r["decision_id"] for r in t2})[:40])
    t2 = [r for r in t2 if r["decision_id"] in keep]
PER_RULE, CAP = NS.get("S2_PER_RULE", 80), NS.get("S2_CAP", 512)
ARMS = NS.get("S2_ADAPTER_ARMS", ["v2"])
N_TIMED = NS.get("S2_TIMED", 5)
RULES_ON = NS.get("S2_RULES", B.SERVED)
ADAPTERS = NS.get("ADAPTERS") or {"v1": RUN.parent / "full-1204/adapter", "v2": RUN.parent / "board-v2-20261204-162706/full/adapter"}
if any(a != "base" for a in ARMS) and not hasattr(model, "disable_adapter"):
    local = Path(NS.get("ADAPTER_CACHE", "/content/adapters"))
    for name, src in ADAPTERS.items():
        (local / name).mkdir(parents=True, exist_ok=True)
        for f in ("adapter_config.json", "adapter_model.safetensors"):
            shutil.copy(src / f, local / name / f)
    model = B.load_adapters(model, {name: local / name for name in ADAPTERS})

rng, sample = random.Random(0), []
for rule in RULES_ON:
    pos = [r for r in t2 if r["rule"] == rule and r["label"] == 1]
    neg = [r for r in t2 if r["rule"] == rule and r["label"] == 0]
    rng.shuffle(pos); rng.shuffle(neg)
    n_pos = min(len(pos), max(PER_RULE // 2, PER_RULE - len(neg)))
    sample += pos[:n_pos] + neg[:PER_RULE - n_pos]
by_decision = {}
for r in t2:
    by_decision.setdefault(r["decision_id"], {})[r["rule"]] = r
picked = random.Random(0).sample(sorted(by_decision), min(33, len(by_decision)))[:N_TIMED + 1]   # Stage 1's first ads
ads = [[by_decision[d][rule] for rule in B.SERVED] for d in picked]
print(f"sample {len(sample)} rows | arms {ARMS} | cap {CAP} | timing {len(ads) - 1} ads", flush=True)

summary = {"cap": CAP, "arms": {}, "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"}
if (OUT / "s2_summary.json").exists():                       # keep the base arm from 020_stage2.py
    old = json.loads((OUT / "s2_summary.json").read_text(encoding="utf-8"))
    assert old["cap"] == CAP, (old["cap"], CAP)
    summary["arms"].update(old["arms"])
for name in ARMS:
    with B.arm(model, name):
        t = B.time_think(model, processor, ads, warm=1, cap=CAP)
        timing = B.summarize_timing(t)
        timing["think_tokens_mean"] = round(float(np.mean([c["think_tokens"] for c in t["checks"]])), 1)
        timing["tokens_per_second"] = round(sum(c["think_tokens"] for c in t["checks"]) / sum(c["seconds"] for c in t["checks"]), 1)
        print(f"timing think_{name}: {timing}", flush=True)
        plain = B.score(model, processor, sample, batch_size=8, label=f"{name} plain")[0]
        t0 = time.time()
        thought = B.think(model, processor, sample, cap=CAP, batch_size=8, label=f"{name} think")
        seconds = time.time() - t0
    with open(OUT / f"s2_{name}.jsonl", "w", encoding="utf-8") as f:
        for r, p, th in zip(sample, plain, thought):
            f.write(json.dumps({"id": r["id"], "rule": r["rule"], "label": r["label"], "plain_margin": float(p), **th}, ensure_ascii=False) + "\n")
    margins = np.array([th["margin"] if th["margin"] is not None else 0.0 for th in thought], dtype=np.float32)
    table = {k: v for k, v in B.auroc_table(sample, {"plain": plain, "think": margins}).items() if k in RULES_ON}
    firsts = {}
    for th in thought:
        firsts[th["first"]] = firsts.get(th["first"], 0) + 1
    summary["arms"][name] = {
        "auroc": table, "timing": timing, "timing_raw": t, "rows": len(sample), "seconds": round(seconds, 1),
        "cap_hits": int(sum(th["cap_hit"] for th in thought)), "early_ends": int(sum(th["early_end"] for th in thought)),
        "no_margin": int(sum(th["margin"] is None for th in thought)),
        "think_tokens_mean": round(float(np.mean([th["think_tokens"] for th in thought])), 1),
        "think_tokens_p95": float(np.percentile([th["think_tokens"] for th in thought], 95)),
        "answer_mass_mean": round(float(np.mean([th["answer_mass"] or 0 for th in thought])), 4),
        "first_tokens": dict(sorted(firsts.items(), key=lambda kv: -kv[1])[:6])}
    print(json.dumps({k: v for k, v in summary["arms"][name].items() if k not in ("timing_raw", "auroc")}, ensure_ascii=False), flush=True)
    (OUT / "s2_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
