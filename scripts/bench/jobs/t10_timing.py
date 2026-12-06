# Timing only, for the serving GPU. Same requests as the stage jobs: one at a time, warm model.
#   verdicts on Board text (30 ads, 3 served rules), thinking verdicts (5 ads), draft posts with an image
#   (10 posts, 2 routed rules): verdicts and replies.
import json, random, shutil, subprocess, sys, time
from pathlib import Path

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "peft", "accelerate", "scikit-learn"], check=True)
import numpy as np
import torch

BUNDLE_DIR = use_bundle("{{BUNDLE}}", "{{BUNDLE_SHA}}")
import benchlib as B
from uyum import model as M

if "model" not in NS:
    t0 = time.time()
    model, processor = M.load()
    print(f"model ready after {(time.time() - t0) / 60:.1f} min", flush=True)
D, BD = BUNDLE_DIR / "data", BUNDLE_DIR / ("bench_data" if (BUNDLE_DIR / "bench_data").exists() else "scripts/bench/data")
TAG = NS.get("TIMING_TAG") or (torch.cuda.get_device_name(0).replace(" ", "_") if torch.cuda.is_available() else "cpu")
CAP, MAX_ANSWER = NS.get("S3_CAP", 512), NS.get("S3_MAX_ANSWER", 600)
ADAPTERS = NS.get("ADAPTERS") or {"v1": RUN.parent / "full-1204/adapter", "v2": RUN.parent / "board-v2-20261204-162706/full/adapter"}
if not hasattr(model, "disable_adapter"):
    local = Path(NS.get("ADAPTER_CACHE", "/content/adapters"))
    for name, src in ADAPTERS.items():
        (local / name).mkdir(parents=True, exist_ok=True)
        for f in ("adapter_config.json", "adapter_model.safetensors"):
            shutil.copy(src / f, local / name / f)
    model = B.load_adapters(model, {name: local / name for name in ADAPTERS})
timing = {"gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"}
save = lambda: (OUT / f"timing_{TAG}.json").write_text(json.dumps(timing, ensure_ascii=False, indent=1), encoding="utf-8")

# ---- Board text, the ad's own words: the ads Stage 1 timed
cases = B.case_index(B.read_jsonl(D / "cases.jsonl"))
retriever = B.Retriever(B.decisions(B.read_jsonl(D / "dataset/train.jsonl"), cases))
t2 = B.t2_rows([r for r in B.read_jsonl(D / "dataset/calib.jsonl") if r["rule"] in B.RULES5], cases)
by_decision = {}
for r in t2:
    by_decision.setdefault(r["decision_id"], {})[r["rule"]] = r
picked = random.Random(0).sample(sorted(by_decision), min(33, len(by_decision)))
if NS.get("DRY"):
    picked = picked[:5]
ads = [[by_decision[d][rule] for rule in B.SERVED] for d in picked]
ads_ctx = [[dict(r, context=B.context_block(retriever.context(B.query_text(r)))) for r in ad] for ad in ads]
for name, adapter, rows in (("A1_base", "base", ads), ("C2_base_ctx", "base", ads_ctx), ("A3_v1", "v1", ads), ("A5_v2", "v2", ads)):
    with B.arm(model, adapter):
        t = B.time_checks(model, processor, rows)
    timing[name] = dict(B.summarize_timing(t), raw=t)
    print(f"timing {name}:", B.summarize_timing(t), flush=True)
    save()
with B.arm(model, "base"):
    t = B.time_think(model, processor, ads[:6], warm=1, cap=CAP)
s = B.summarize_timing(t)
s["think_tokens_mean"] = round(float(np.mean([c["think_tokens"] for c in t["checks"]])), 1)
s["tokens_per_second"] = round(sum(c["think_tokens"] for c in t["checks"]) / sum(c["seconds"] for c in t["checks"]), 1)
timing["A2_base_think"] = dict(s, raw=t)
print("timing A2_base_think:", s, flush=True)
save()

# ---- draft posts with an image: the posts Stage 3 timed
T3 = B.read_jsonl(BD / "t3.jsonl")
rng = random.Random(0)
pick = lambda version, n: rng.sample([it for it in T3 if it["version"] == version], n)
timed = [T3[0]] + pick("before", 4) + pick("after", 3) + pick("clean", 3)
if NS.get("DRY"):
    timed = timed[:3]
ctx = {it["id"]: B.context_block(retriever.context(f"{it['medium']}\n{it['caption']}\n{it['image_text']}")) for it in timed}
post = lambda it: {"medium": it["medium"], "description": it["description"], "caption": it["caption"], "image": str(BD / it["image"])}
example = lambda it, rule, context=None: {"rule": rule, "medium": it["medium"], "ad_description": it["description"], "ad_text": it["caption"],
                                          "image": str(BD / it["image"]), "context": context}
timing["posts"] = [it["id"] for it in timed[1:]]
for name in ("base", "v1", "v2"):
    with B.arm(model, name):
        t = B.time_checks(model, processor, [[example(it, r) for r in it["routed"]] for it in timed], warm=1)
    timing[f"verdict_{name}"] = dict(B.summarize_timing(t), raw=t)
    print(f"timing verdict_{name}:", B.summarize_timing(t), flush=True)
with B.arm(model, "base"):
    t = B.time_checks(model, processor, [[example(it, r, ctx[it["id"]]) for r in it["routed"]] for it in timed], warm=1)
    timing["verdict_base_ctx"] = dict(B.summarize_timing(t), raw=t)
    for arm, thinking, with_ctx in (("A7", False, False), ("C3", False, True), ("B1", True, False), ("single", False, False)):
        per_post = []
        for n, it in enumerate(timed):
            groups = [[r] for r in it["routed"]] if arm == "single" else [it["routed"]]
            parts = [B.reply(model, processor, [{"post": post(it), "rules": g, "context": ctx[it["id"]] if with_ctx else None}],
                             thinking=thinking, cap=CAP, max_answer=MAX_ANSWER, batch_size=1)[0] for g in groups]
            if n:
                per_post.append({"id": it["id"], "seconds": sum(p["seconds"] for p in parts), "first_answer_seconds": parts[0]["first_answer_seconds"],
                                 "prompt_tokens": sum(p["prompt_tokens"] for p in parts), "think_tokens": sum(p["think_tokens"] for p in parts),
                                 "answer_tokens": sum(p["answer_tokens"] for p in parts), "parts": [p["seconds"] for p in parts]})
        sec = np.array([p["seconds"] for p in per_post])
        timing[f"reply_{arm}"] = {"p50": round(float(np.median(sec)), 2), "p95": round(float(np.percentile(sec, 95)), 2),
                                  "first_answer_p50": round(float(np.median([p["first_answer_seconds"] for p in per_post])), 2),
                                  "prompt_tokens": round(float(np.mean([p["prompt_tokens"] for p in per_post]))),
                                  "think_tokens": round(float(np.mean([p["think_tokens"] for p in per_post])), 1),
                                  "answer_tokens": round(float(np.mean([p["answer_tokens"] for p in per_post])), 1), "raw": per_post}
        print(f"timing reply_{arm}:", {k: v for k, v in timing[f"reply_{arm}"].items() if k != "raw"}, flush=True)
        save()
save()
print("timing done", flush=True)
