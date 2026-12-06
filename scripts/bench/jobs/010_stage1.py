# Stage 1. Verdicts on the ad's own words (T2, calibration meetings 365-369):
#   A1 base, A3 V1, A5 V2, C2 base with retrieved decisions, and layer-31 features for the probe (B2).
# Timing: one request at a time, 3 warm-up ads discarded, 30 ads, the three served rules per ad.
import json, random, shutil, time
from pathlib import Path

import numpy as np
import torch

BUNDLE_DIR = use_bundle("{{BUNDLE}}", "{{BUNDLE_SHA}}")
import benchlib as B
from uyum import model as M

if "model" not in NS:
    model, processor = M.load()
D = BUNDLE_DIR / "data"
cases = B.case_index(B.read_jsonl(D / "cases.jsonl"))
train = B.decisions(B.read_jsonl(D / "dataset/train.jsonl"), cases)
calib_rows = [r for r in B.read_jsonl(D / "dataset/calib.jsonl") if r["rule"] in B.RULES5]
t2 = B.t2_rows(calib_rows, cases)
if NS.get("DRY"):   # local dry run on the tiny checkpoint
    keep = set(sorted({r["decision_id"] for r in t2})[:40])
    t2 = [r for r in t2 if r["decision_id"] in keep]
LAYER = NS.get("PROBE_LAYER", 31)
ADAPTERS = NS.get("ADAPTERS") or {"v1": RUN.parent / "full-1204/adapter", "v2": RUN.parent / "board-v2-20261204-162706/full/adapter"}
retriever = B.Retriever(train)
contexts = {}
for row in t2:
    if row["decision_id"] not in contexts:
        near = retriever.context(B.query_text(row))
        contexts[row["decision_id"]] = {"block": B.context_block(near), "ids": [n["id"] for n in near],
                                        "sims": [round(n["sim"], 4) for n in near],
                                        "cleared": [n["y"].get("genel") == 0 for n in near]}
t2c = [dict(r, context=contexts[r["decision_id"]]["block"]) for r in t2]
print(f"T2 calibration: {len(t2)} rows from {len(contexts)} decisions | index {len(train)} train decisions", flush=True)
(OUT / "s1_rows.jsonl").write_text("\n".join(json.dumps(
    {k: r.get(k) for k in ("id", "decision_id", "rule", "label", "medium", "meeting")}, ensure_ascii=False) for r in t2), encoding="utf-8")
(OUT / "s1_context.json").write_text(json.dumps({k: {x: v[x] for x in ("ids", "sims", "cleared")} for k, v in contexts.items()}), encoding="utf-8")

by_decision = {}
for r in t2:
    by_decision.setdefault(r["decision_id"], {})[r["rule"]] = r
picked = random.Random(0).sample(sorted(by_decision), 33)
ads_plain = [[by_decision[d][rule] for rule in B.SERVED] for d in picked]
ads_ctx = [[dict(r, context=contexts[d]["block"]) for r in ad] for d, ad in zip(picked, ads_plain)]
sanity_rows = calib_rows[:80]
timing, stats, sanity = {}, {}, {}


def save(name, **arrays):
    np.savez(OUT / f"{name}.npz.tmp", **arrays)
    (OUT / f"{name}.npz.tmp.npz").replace(OUT / f"{name}.npz")


def run_arm(name, adapter, rows, ads, layers=None):
    with B.arm(model, adapter):
        t = B.time_checks(model, processor, ads)
        timing[name] = B.summarize_timing(t)
        timing[name + "_raw"] = t
        print(f"timing {name}: {timing[name]}", flush=True)
        margins, feats, stats[name] = B.score(model, processor, rows, batch_size=8, layers=layers, label=name)
        if adapter != "base" or name == "A1_base":
            sanity[adapter] = B.score(model, processor, sanity_rows, batch_size=8, label=f"{adapter} sanity")[0]
    save(f"s1_{name}", margin=margins, **{f"L{k}": v.astype(np.float16) for k, v in feats.items()})
    print(f"{name}: {stats[name]}", flush=True)
    return margins


scores = {}
plain_base = not hasattr(model, "disable_adapter")
scores["base"] = run_arm("A1_base", "base", t2, ads_plain, layers=[LAYER])
scores["base+ctx"] = run_arm("C2_base_ctx", "base", t2c, ads_ctx)
B.auroc_table(t2, scores)

if plain_base:
    local = Path(NS.get("ADAPTER_CACHE", "/content/adapters"))
    for name, src in ADAPTERS.items():
        (local / name).mkdir(parents=True, exist_ok=True)
        for f in ("adapter_config.json", "adapter_model.safetensors"):
            shutil.copy(src / f, local / name / f)
        print(name, json.loads((local / name / "adapter_config.json").read_text()).get("r"),
              (local / name / "adapter_model.safetensors").stat().st_size, flush=True)
    model = B.load_adapters(model, {"v1": local / "v1", "v2": local / "v2"})
scores["V1"] = run_arm("A3_v1", "v1", t2, ads_plain)
scores["V2"] = run_arm("A5_v2", "v2", t2, ads_plain)
with B.arm(model, "base"):   # the wrapped model with adapters off must reproduce the plain base
    again = B.score(model, processor, sanity_rows, batch_size=8, label="base via wrapper")[0]
print("base via wrapper, max abs difference:", float(np.abs(again - sanity["base"]).max()))
save("s1_sanity", **{k: v for k, v in sanity.items()}, base_wrapped=again)

table = B.auroc_table(t2, scores)
(OUT / "s1_summary.json").write_text(json.dumps({"auroc": table, "timing": {k: v for k, v in timing.items() if not k.endswith("_raw")},
                                                  "timing_raw": {k: v for k, v in timing.items() if k.endswith("_raw")},
                                                  "stats": stats, "timed_decisions": picked,
                                                  "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"}, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in timing.items() if not k.endswith("_raw")}, indent=1))
