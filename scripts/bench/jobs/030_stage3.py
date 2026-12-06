# Stage 3. Draft posts (T3) and a Board sample (T2): verdict margins per routed rule, replies, and timing.
#   Verdicts: base (A1), base + retrieved decisions (C2), V1 (A3), V2 (A5), base with thinking (A2).
#   Replies:  A7 base, C3 base + retrieved decisions, B1 base with thinking, C4 both.
#             B1L and B1M are B1 with less thinking (low strength capped at 160 tokens, medium capped at 256),
#             added after B1's first results.
#   Single-rule replies let any gate-then-reply cascade be put together afterwards.
import json, random, shutil, time
from pathlib import Path

import numpy as np
import torch

BUNDLE_DIR = use_bundle("{{BUNDLE}}", "{{BUNDLE_SHA}}")
import benchlib as B
from uyum import model as M

if "model" not in NS:
    model, processor = M.load()
D, BD = BUNDLE_DIR / "data", BUNDLE_DIR / ("bench_data" if (BUNDLE_DIR / "bench_data").exists() else "scripts/bench/data")
DRY = bool(NS.get("DRY"))
CAP, MAX_ANSWER = NS.get("S3_CAP", 512), NS.get("S3_MAX_ANSWER", 600)
REPLY_ARMS = NS.get("S3_ARMS", ["A7", "C3", "B1"])        # C4 runs only if thinking survives Stage 2
SPEC = {"A7": (False, False), "B1": (True, False), "C3": (False, True), "C4": (True, True),   # thinking, retrieved decisions
        "B1L": (True, False), "B1M": (True, False)}
THINK = {"B1L": {"reasoning": "low", "cap": 160}, "B1M": {"reasoning": "medium", "cap": 256}}      # default: medium, CAP
think_args = lambda arm: {"reasoning": THINK.get(arm, {}).get("reasoning"), "cap": THINK.get(arm, {}).get("cap", CAP)}
GEN_BATCH, SCORE_BATCH = NS.get("S3_BATCH", 8), 4
TIMING_FILE = NS.get("S3_TIMING_FILE", "s3_timing.json")
PARTS = NS.get("S3_PARTS", ["verdicts", "replies", "single", "board", "timing"])   # "think" (A2 on draft posts) runs as its own job
ADAPTERS = NS.get("ADAPTERS") or {"v1": RUN.parent / "full-1204/adapter", "v2": RUN.parent / "board-v2-20261204-162706/full/adapter"}
if not hasattr(model, "disable_adapter"):
    local = Path(NS.get("ADAPTER_CACHE", "/content/adapters"))
    for name, src in ADAPTERS.items():
        (local / name).mkdir(parents=True, exist_ok=True)
        for f in ("adapter_config.json", "adapter_model.safetensors"):
            shutil.copy(src / f, local / name / f)
    model = B.load_adapters(model, {name: local / name for name in ADAPTERS})

T3 = B.read_jsonl(BD / "t3.jsonl")
if DRY:
    T3 = T3[:4] + T3[30:32] + T3[-2:]
cases = B.case_index(B.read_jsonl(D / "cases.jsonl"))
retriever = B.Retriever(B.decisions(B.read_jsonl(D / "dataset/train.jsonl"), cases))


def retrieve(text):
    near = retriever.context(text)
    return {"block": B.context_block(near), "ids": [n["id"] for n in near], "sims": [round(n["sim"], 4) for n in near],
            "cleared": [n["y"].get("genel") == 0 for n in near]}


def dump(name, rows):
    with open(OUT / name, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


ctx = {it["id"]: retrieve(f"{it['medium']}\n{it['caption']}\n{it['image_text']}") for it in T3}   # image text stands in for an OCR pass
(OUT / "s3_context.json").write_text(json.dumps({k: {x: v[x] for x in ("ids", "sims", "cleared")} for k, v in ctx.items()}), encoding="utf-8")
post = lambda it: {"medium": it["medium"], "description": it["description"], "caption": it["caption"], "image": str(BD / it["image"])}
example = lambda it, rule, context=None: {"id": f"{it['id']}:{rule}", "rule": rule, "medium": it["medium"], "ad_description": it["description"],
                                          "ad_text": it["caption"], "image": str(BD / it["image"]), "context": context}

# ---- 1. verdict margins on T3
rows = [example(it, r) for it in T3 for r in it["routed"]]
rows_ctx = [example(it, r, ctx[it["id"]]["block"]) for it in T3 for r in it["routed"]]
verdicts = {"ids": [r["id"] for r in rows]}
if "verdicts" in PARTS:
    with B.arm(model, "base"):
        base_margin, base_feats, _ = B.score(model, processor, rows, batch_size=SCORE_BATCH, layers=[NS.get("PROBE_LAYER", 31)], label="t3 base")
        verdicts["base"] = base_margin.tolist()
        np.save(OUT / "s3_feats_base_L31.npy", next(iter(base_feats.values())).astype(np.float16))   # for the probe
        verdicts["base_ctx"] = B.score(model, processor, rows_ctx, batch_size=SCORE_BATCH, label="t3 base+ctx")[0].tolist()
    for name in ADAPTERS:
        with B.arm(model, name):
            verdicts[name] = B.score(model, processor, rows, batch_size=SCORE_BATCH, label=f"t3 {name}")[0].tolist()
    (OUT / "s3_verdicts.json").write_text(json.dumps(verdicts), encoding="utf-8")
else:
    verdicts = json.loads((OUT / "s3_verdicts.json").read_text(encoding="utf-8"))
    assert verdicts["ids"] == [r["id"] for r in rows]
for name in (NS.get("S3_THINK_ARMS", ["base"]) if "think" in PARTS else []):      # verdict after thinking: base, v1 or v2
    with B.arm(model, name):
        thought = B.think(model, processor, rows, cap=CAP, batch_size=GEN_BATCH, label=f"t3 think {name}")
    verdicts[f"{name}_think"] = [t["margin"] for t in thought]
    dump("s3_think.jsonl" if name == "base" else f"s3_think_{name}.jsonl", [{"id": r["id"], **t} for r, t in zip(rows, thought)])
    (OUT / "s3_verdicts.json").write_text(json.dumps(verdicts), encoding="utf-8")
if "general" in PARTS:      # the general rule on every post: does the scorer think anything at all is wrong?
    grows = [example(it, "genel") for it in T3]
    general = {"ids": [r["id"] for r in grows]}
    for name in ["base"] + list(ADAPTERS):
        with B.arm(model, name):
            general[name] = B.score(model, processor, grows, batch_size=SCORE_BATCH, label=f"t3 general {name}")[0].tolist()
    (OUT / "s3_general.json").write_text(json.dumps(general), encoding="utf-8")
print("verdicts done", {k: len(v) for k, v in verdicts.items()}, flush=True)

# ---- 2. replies on T3
for arm in (REPLY_ARMS if "replies" in PARTS else []):
    thinking, with_ctx = SPEC[arm]
    jobs = [{"post": post(it), "rules": it["routed"], "context": ctx[it["id"]]["block"] if with_ctx else None} for it in T3]
    with B.arm(model, "base"):
        res = B.reply(model, processor, jobs, thinking=thinking, max_answer=MAX_ANSWER, batch_size=GEN_BATCH, label=arm, **think_args(arm))
    dump(f"s3_reply_{arm}.jsonl", [{"id": it["id"], "rules": it["routed"], **r} for it, r in zip(T3, res)])
    print(arm, "valid JSON:", sum(B.parse_reply(r["text"]) is not None for r in res), "of", len(res),
          "| mean answer tokens", round(float(np.mean([r["answer_tokens"] for r in res])), 1), flush=True)
if "single" in PARTS:
    singles = [(it, rule) for it in T3 for rule in it["routed"]]
    with B.arm(model, "base"):
        res = B.reply(model, processor, [{"post": post(it), "rules": [rule], "context": None} for it, rule in singles],
                      max_answer=MAX_ANSWER, batch_size=GEN_BATCH, label="single-rule")
    dump("s3_reply_single.jsonl", [{"id": it["id"], "rules": [rule], **r} for (it, rule), r in zip(singles, res)])

# ---- 3. replies on Board decisions, the ad's own words (T2 calibration): 30 cleared and 30 with a served-rule violation
t2 = B.t2_rows([r for r in B.read_jsonl(D / "dataset/calib.jsonl") if r["rule"] in B.RULES5], cases)
by_decision = {}
for r in t2:
    by_decision.setdefault(r["decision_id"], {})[r["rule"]] = r
rng = random.Random(0)
cleared = sorted(d for d, rs in by_decision.items() if rs["genel"]["label"] == 0)
violating = sorted(d for d, rs in by_decision.items() if any(rs[rule]["label"] == 1 for rule in B.SERVED))
board = cleared[:30] + rng.sample(violating, min(30, len(violating)))
if DRY:
    board = board[:2] + board[-2:]
board_ctx = {d: retrieve(B.query_text(by_decision[d]["genel"])) for d in board}
board_post = lambda d: {"medium": by_decision[d]["genel"].get("medium"), "description": by_decision[d]["genel"].get("ad_description"),
                        "caption": by_decision[d]["genel"].get("ad_text"), "image": None}
BOARD_ARMS = NS.get("S3_BOARD_ARMS") or [a for a in REPLY_ARMS if not SPEC[a][0]]         # default: the arms without thinking
for arm in (BOARD_ARMS if "board" in PARTS else []):
    jobs = [{"post": board_post(d), "rules": B.SERVED, "context": board_ctx[d]["block"] if SPEC[arm][1] else None} for d in board]
    with B.arm(model, "base"):
        res = B.reply(model, processor, jobs, thinking=SPEC[arm][0], max_answer=MAX_ANSWER, batch_size=GEN_BATCH, label=f"board {arm}", **think_args(arm))
    dump(f"s3_board_{arm}.jsonl", [{"id": d, "rules": B.SERVED, "labels": {rule: by_decision[d][rule]["label"] for rule in B.RULES5},
                                    "retrieved": board_ctx[d]["ids"], **r} for d, r in zip(board, res)])

# ---- 4. timing, one request at a time: 1 warm-up post and 10 posts (4 before, 3 after, 3 clean)
if "timing" in PARTS:
    rng = random.Random(0)
    pick = lambda version, n: rng.sample([it for it in T3 if it["version"] == version], min(n, sum(it["version"] == version for it in T3)))
    timed = [T3[0]] + pick("before", 4) + pick("after", 3) + pick("clean", 3)
    timing = {"posts": [it["id"] for it in timed[1:]], "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"}
    for name in (["base"] + list(ADAPTERS) if NS.get("S3_TIME_VERDICTS", True) else []):
        with B.arm(model, name):
            t = B.time_checks(model, processor, [[example(it, r) for r in it["routed"]] for it in timed], warm=1)
        timing[f"verdict_{name}"] = dict(B.summarize_timing(t), raw=t)
        print(f"timing verdict_{name}:", B.summarize_timing(t), flush=True)
    with B.arm(model, "base"):
        if NS.get("S3_TIME_VERDICTS", True):
            t = B.time_checks(model, processor, [[example(it, r, ctx[it["id"]]["block"]) for r in it["routed"]] for it in timed], warm=1)
            timing["verdict_base_ctx"] = dict(B.summarize_timing(t), raw=t)
        for arm in REPLY_ARMS + (["single"] if NS.get("S3_TIME_VERDICTS", True) else []):
            thinking, with_ctx = SPEC.get(arm, (False, False))
            per_post = []
            for n, it in enumerate(timed):
                groups = [[r] for r in it["routed"]] if arm == "single" else [it["routed"]]
                parts = [B.reply(model, processor, [{"post": post(it), "rules": g, "context": ctx[it["id"]]["block"] if with_ctx else None}],
                                 thinking=thinking, max_answer=MAX_ANSWER, batch_size=1, **think_args(arm))[0] for g in groups]
                if n:
                    per_post.append({"id": it["id"], "seconds": sum(p["seconds"] for p in parts),
                                     "first_answer_seconds": parts[0]["first_answer_seconds"], "prompt_tokens": sum(p["prompt_tokens"] for p in parts),
                                     "think_tokens": sum(p["think_tokens"] for p in parts), "answer_tokens": sum(p["answer_tokens"] for p in parts),
                                     "parts": [p["seconds"] for p in parts]})
            s = np.array([p["seconds"] for p in per_post])
            timing[f"reply_{arm}"] = {"p50": round(float(np.median(s)), 2), "p95": round(float(np.percentile(s, 95)), 2),
                                      "first_answer_p50": round(float(np.median([p["first_answer_seconds"] for p in per_post])), 2),
                                      "prompt_tokens": round(float(np.mean([p["prompt_tokens"] for p in per_post]))),
                                      "think_tokens": round(float(np.mean([p["think_tokens"] for p in per_post])), 1),
                                      "answer_tokens": round(float(np.mean([p["answer_tokens"] for p in per_post])), 1), "raw": per_post}
            print(f"timing reply_{arm}:", {k: v for k, v in timing[f"reply_{arm}"].items() if k != "raw"}, flush=True)
            (OUT / TIMING_FILE).write_text(json.dumps(timing, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / TIMING_FILE).write_text(json.dumps(timing, ensure_ascii=False, indent=1), encoding="utf-8")
print("stage 3 done", flush=True)
