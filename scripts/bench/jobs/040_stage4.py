# Stage 4. One confirming run on test meetings 370-374, the ad's own words (T2 test).
# Arms and thresholds were fixed on calibration meetings before this job was written into the queue.
import json, random, shutil
from pathlib import Path

import numpy as np
import torch

BUNDLE_DIR = use_bundle("{{BUNDLE}}", "{{BUNDLE_SHA}}")
import benchlib as B
from uyum import model as M

if "model" not in NS:
    model, processor = M.load()
D = BUNDLE_DIR / "data"
VERDICT_ARMS = NS.get("S4_VERDICT_ARMS", ["base", "base_ctx", "v1", "v2"])
REPLY_ARMS = NS.get("S4_REPLY_ARMS", ["A7"])
RULES_ON = NS.get("S4_RULES", B.SERVED)
TAG = NS.get("S4_TAG", "")                      # suffix on the verdict files, for a second run on other rules
SPEC = {"A7": (False, False), "B1": (True, False), "C3": (False, True), "C4": (True, True),   # thinking, retrieved decisions
        "B1L": (True, False), "B1M": (True, False)}
THINK = {"B1L": {"reasoning": "low", "cap": 160}, "B1M": {"reasoning": "medium", "cap": 256}}      # same settings as Stage 3
ADAPTERS = NS.get("ADAPTERS") or {"v1": RUN.parent / "full-1204/adapter", "v2": RUN.parent / "board-v2-20261204-162706/full/adapter"}
if not hasattr(model, "disable_adapter"):
    local = Path(NS.get("ADAPTER_CACHE", "/content/adapters"))
    for name, src in ADAPTERS.items():
        (local / name).mkdir(parents=True, exist_ok=True)
        for f in ("adapter_config.json", "adapter_model.safetensors"):
            shutil.copy(src / f, local / name / f)
    model = B.load_adapters(model, {name: local / name for name in ADAPTERS})

cases = B.case_index(B.read_jsonl(D / "cases.jsonl"))
retriever = B.Retriever(B.decisions(B.read_jsonl(D / "dataset/train.jsonl"), cases))
SPLIT = "calib" if NS.get("DRY") else "test"      # a dry run never opens the test split
t2_all = B.t2_rows([r for r in B.read_jsonl(D / f"dataset/{SPLIT}.jsonl") if r["rule"] in B.RULES5], cases)
if NS.get("DRY"):
    keep = set(sorted({r["decision_id"] for r in t2_all})[:30])
    t2_all = [r for r in t2_all if r["decision_id"] in keep]
by_decision = {}
for r in t2_all:
    by_decision.setdefault(r["decision_id"], {})[r["rule"]] = r
ctx = {}
for d, rs in by_decision.items():
    near = retriever.context(B.query_text(rs["genel"]))
    ctx[d] = {"block": B.context_block(near), "ids": [n["id"] for n in near]}
t2 = [r for r in t2_all if r["rule"] in RULES_ON]
t2c = [dict(r, context=ctx[r["decision_id"]]["block"]) for r in t2]
print(f"T2 test: {len(t2)} rows from {len(by_decision)} decisions, rules {RULES_ON}", flush=True)
(OUT / f"s4_rows{TAG}.jsonl").write_text("\n".join(json.dumps(
    {k: r.get(k) for k in ("id", "decision_id", "rule", "label", "medium", "meeting")}, ensure_ascii=False) for r in t2), encoding="utf-8")

out = {}
for name in VERDICT_ARMS:
    adapter = name if name in ADAPTERS else "base"
    with B.arm(model, adapter):
        margins, feats, stats = B.score(model, processor, t2c if name == "base_ctx" else t2, batch_size=8,
                                        layers=[NS.get("PROBE_LAYER", 31)] if name == "base" else None, label=f"test {name}")
    out[name] = margins
    if feats:
        np.save(OUT / f"s4_feats_base_L31{TAG}.npy", next(iter(feats.values())).astype(np.float16))
    np.savez(OUT / f"s4_verdicts{TAG}.tmp", **out)
    (OUT / f"s4_verdicts{TAG}.tmp.npz").replace(OUT / f"s4_verdicts{TAG}.npz")
    B.auroc_table(t2, {name: margins})

rng = random.Random(0)
full = {d: rs for d, rs in by_decision.items() if all(rule in rs for rule in ["genel"] + B.SERVED)}    # one test decision has no served-rule rows
cleared = sorted(d for d, rs in full.items() if rs["genel"]["label"] == 0)
violating = sorted(d for d, rs in full.items() if any(rs[rule]["label"] == 1 for rule in B.SERVED))
board = cleared + rng.sample(violating, min(len(cleared), len(violating)))
post = lambda d: {"medium": by_decision[d]["genel"].get("medium"), "description": by_decision[d]["genel"].get("ad_description"),
                  "caption": by_decision[d]["genel"].get("ad_text"), "image": None}
for arm in REPLY_ARMS:
    thinking, with_ctx = SPEC[arm]
    jobs = [{"post": post(d), "rules": B.SERVED, "context": ctx[d]["block"] if with_ctx else None} for d in board]
    with B.arm(model, "base"):
        res = B.reply(model, processor, jobs, thinking=thinking, max_answer=NS.get("S4_MAX_ANSWER", 600), batch_size=8, label=f"test reply {arm}",
                      reasoning=THINK.get(arm, {}).get("reasoning"), cap=THINK.get(arm, {}).get("cap", NS.get("S4_CAP", 512)))
    with open(OUT / f"s4_board_{arm}.jsonl", "w", encoding="utf-8") as f:
        for d, r in zip(board, res):
            f.write(json.dumps({"id": d, "rules": B.SERVED, "labels": {rule: by_decision[d][rule]["label"] for rule in B.RULES5 if rule in by_decision[d]},
                                "retrieved": ctx[d]["ids"], **r}, ensure_ascii=False) + "\n")
print("stage 4 done", flush=True)
