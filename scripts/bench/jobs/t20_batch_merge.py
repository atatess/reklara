# Timing only: what running a post's two rule checks together saves, and what a merged adapter changes.
#   1. Verdicts for a post's two routed rules: one request at a time against one batch of two (base and V1).
#   2. Thinking verdicts the same way (base). Stage 3 only estimated these from token counts.
#   3. Two single-rule replies as one batch of two (base). Stage 3 timed them one after the other on the same posts.
#   4. V1 merged into the weights: verdict time, and margins against the unmerged adapter on every draft-post check.
#      The base weights are copied to CPU memory first and put back exactly afterwards.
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
BD = BUNDLE_DIR / ("bench_data" if (BUNDLE_DIR / "bench_data").exists() else "scripts/bench/data")
DRY = bool(NS.get("DRY"))
CAP, MAX_ANSWER = NS.get("S3_CAP", 512), NS.get("S3_MAX_ANSWER", 600)
ADAPTERS = NS.get("ADAPTERS") or {"v1": RUN.parent / "full-1204/adapter", "v2": RUN.parent / "board-v2-20261204-162706/full/adapter"}
if not hasattr(model, "disable_adapter"):
    local = Path(NS.get("ADAPTER_CACHE", "/content/adapters"))
    for name, src in ADAPTERS.items():
        (local / name).mkdir(parents=True, exist_ok=True)
        for f in ("adapter_config.json", "adapter_model.safetensors"):
            shutil.copy(src / f, local / name / f)
    model = B.load_adapters(model, {name: local / name for name in ADAPTERS})

cuda = torch.cuda.is_available()
sync = torch.cuda.synchronize if cuda else (lambda: None)
device = next(model.parameters()).device
YES, NO = M.answer_token_ids(processor)
result = {"gpu": torch.cuda.get_device_name(0) if cuda else "cpu"}
save = lambda: (OUT / "t20_batch_merge.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
p50 = lambda xs: round(float(np.median(xs)), 3)
p95 = lambda xs: round(float(np.percentile(xs, 95)), 3)

# ---- the posts Stage 3 timed (same seed and order); the first one is the warm-up
T3 = B.read_jsonl(BD / "t3.jsonl")
rng = random.Random(0)
pick = lambda version, n: rng.sample([it for it in T3 if it["version"] == version], n)
timed = [T3[0]] + pick("before", 4) + pick("after", 3) + pick("clean", 3)
if DRY:
    timed = timed[:3]
post = lambda it: {"medium": it["medium"], "description": it["description"], "caption": it["caption"], "image": str(BD / it["image"])}
example = lambda it, rule: {"rule": rule, "medium": it["medium"], "ad_description": it["description"], "ad_text": it["caption"],
                            "image": str(BD / it["image"]), "context": None}
ads = [[example(it, r) for r in it["routed"]] for it in timed]
result["posts"] = [it["id"] for it in timed[1:]]


def together(ads, warm=1):
    """All routed rules of a post as one batch, timed from prompt building to the margins on the CPU."""
    rows = []
    with torch.inference_mode():
        for n, ad in enumerate(ads):
            sync()
            t = time.perf_counter()
            enc = B._encode(processor, ad, "low", device)
            out = model(**enc, logits_to_keep=1, use_cache=False)
            last = out.logits[:, -1, :].float()
            margins = (last[:, YES] - last[:, NO]).cpu().tolist()
            sync()
            dt = time.perf_counter() - t
            if n >= warm:
                rows.append({"seconds": dt, "margins": margins, "prompt_tokens": int(enc["input_ids"].shape[1])})
    return rows


# ---- 1. verdicts
for name in ("base", "v1"):
    with B.arm(model, name):
        one = B.time_checks(model, processor, ads, warm=1)
        two = together(ads, warm=1)
    flat = [c["margin"] for c in one["checks"]]
    gaps = [abs(a - b) for a, b in zip(flat, [m for r in two for m in r["margins"]])]
    result[f"verdict_{name}"] = {"one_at_a_time_p50": p50(one["per_ad_seconds"]), "one_at_a_time_p95": p95(one["per_ad_seconds"]),
                                 "together_p50": p50([r["seconds"] for r in two]), "together_p95": p95([r["seconds"] for r in two]),
                                 "margin_gap_max": round(max(gaps), 4), "one_at_a_time_raw": one, "together_raw": two}
    print(f"verdict {name}:", {k: v for k, v in result[f"verdict_{name}"].items() if not k.endswith("raw")}, flush=True)
    save()

# ---- 2. thinking verdicts, base
think_ads = ads[:2] if DRY else ads[:5]
with B.arm(model, "base"):
    one = B.time_think(model, processor, think_ads, warm=1, cap=CAP)
    two = []
    for n, ad in enumerate(think_ads):
        sync()
        t = time.perf_counter()
        r = B.think(model, processor, ad, "medium", CAP, batch_size=len(ad))
        sync()
        dt = time.perf_counter() - t
        if n >= 1:
            two.append({"seconds": dt, "think_tokens": [x["think_tokens"] for x in r], "margins": [x["margin"] for x in r]})
tokens, seconds = sum(c["think_tokens"] for c in one["checks"]), sum(c["seconds"] for c in one["checks"])
result["think_base"] = {"posts": len(two), "one_at_a_time_p50": p50(one["per_ad_seconds"]), "one_at_a_time_max": round(max(one["per_ad_seconds"]), 3),
                        "check_p50": p50([c["seconds"] for c in one["checks"]]),
                        "together_p50": p50([r["seconds"] for r in two]), "together_max": round(max(r["seconds"] for r in two), 3),
                        "think_tokens_mean": round(tokens / len(one["checks"]), 1), "tokens_per_second_one_request": round(tokens / seconds, 1),
                        "tokens_per_second_together": round(sum(sum(r["think_tokens"]) for r in two) / sum(r["seconds"] for r in two), 1),
                        "one_at_a_time_raw": one, "together_raw": two}
print("think base:", {k: v for k, v in result["think_base"].items() if not k.endswith("raw")}, flush=True)
save()

# ---- 3. two single-rule replies as one batch, base, no thinking
rows = []
with B.arm(model, "base"):
    for n, it in enumerate(timed):
        jobs = [{"post": post(it), "rules": [r], "context": None} for r in it["routed"]]
        parts = B.reply(model, processor, jobs, thinking=False, cap=CAP, max_answer=MAX_ANSWER, batch_size=len(jobs))
        if n:
            rows.append({"id": it["id"], "seconds": parts[0]["seconds"], "first_answer_seconds": parts[0]["first_answer_seconds"],
                         "answer_tokens": [p["answer_tokens"] for p in parts], "prompt_tokens": [p["prompt_tokens"] for p in parts]})
result["reply_single_together"] = {"p50": p50([r["seconds"] for r in rows]), "p95": p95([r["seconds"] for r in rows]),
                                   "first_answer_p50": p50([r["first_answer_seconds"] for r in rows if r["first_answer_seconds"]] or [0]),
                                   "answer_tokens_mean": round(float(np.mean([sum(r["answer_tokens"]) for r in rows])), 1), "raw": rows}
print("reply, two single-rule replies together:", {k: v for k, v in result["reply_single_together"].items() if k != "raw"}, flush=True)
save()

# ---- 4. V1 merged into the weights
from peft.tuners.lora import LoraLayer

layers = [m for m in model.modules() if isinstance(m, LoraLayer)]
size_gb = sum(m.get_base_layer().weight.numel() * m.get_base_layer().weight.element_size() for m in layers) / 2**30
try:
    import psutil
    free_gb = psutil.virtual_memory().available / 2**30
except ImportError:
    free_gb = float("inf") if DRY else 0.0
print(f"merge test: {len(layers)} adapted layers, {size_gb:.1f} GB of base weights to copy, {free_gb:.0f} GB of memory free", flush=True)
if size_gb + (0 if DRY else 20) > free_gb:
    result["merged_v1"] = {"skipped": f"not enough memory to copy the base weights ({size_gb:.1f} GB needed, {free_gb:.0f} GB free)"}
else:
    checks = [(it["id"], r, example(it, r)) for it in T3 for r in it["routed"]]
    if DRY:
        checks = checks[:6]
    examples = [c[2] for c in checks]
    with B.arm(model, "base"):
        base_before = B.score(model, processor, examples, batch_size=8, label="base before the merge")[0]
    with B.arm(model, "v1"):
        unmerged = B.score(model, processor, examples, batch_size=8, label="v1 unmerged")[0]
        t0 = time.time()
        backup = [m.get_base_layer().weight.detach().to("cpu", copy=True) for m in layers]
        print(f"  base weights copied in {time.time() - t0:.0f} s", flush=True)
        try:
            model.merge_adapter(adapter_names=["v1"])
            merged = B.score(model, processor, examples, batch_size=8, label="v1 merged")[0]
            t = B.time_checks(model, processor, ads, warm=1)
        finally:
            model.unmerge_adapter()
            with torch.no_grad():
                for m, w in zip(layers, backup):
                    weight = m.get_base_layer().weight
                    weight.copy_(w.to(weight.device))
            del backup
    with B.arm(model, "base"):
        base_after = B.score(model, processor, examples, batch_size=8, label="base after the restore")[0]
    gap = np.abs(merged - unmerged)
    result["merged_v1"] = {"base_weights_gb": round(size_gb, 1), "verdict": B.summarize_timing(t),
                           "margin_gap_max": round(float(gap.max()), 4), "margin_gap_mean": round(float(gap.mean()), 4),
                           "sign_flips": int(((merged > 0) != (unmerged > 0)).sum()),
                           "base_restore_gap_max": round(float(np.abs(base_after - base_before).max()), 6),
                           "ids": [[c[0], c[1]] for c in checks], "base": base_before.tolist(),
                           "v1_unmerged": unmerged.tolist(), "v1_merged": merged.tolist()}
print("merged v1:", {k: v for k, v in result["merged_v1"].items() if k not in ("ids", "base", "v1_unmerged", "v1_merged")}, flush=True)
save()
print("t20 done", flush=True)
