# Pilot: a handful of draft posts through the reply prompt, to read the raw output before the full run.
import json, time

import torch

BUNDLE_DIR = use_bundle("{{BUNDLE}}", "{{BUNDLE_SHA}}")
import benchlib as B
from uyum import model as M

if "model" not in NS:
    model, processor = M.load()
D, BD = BUNDLE_DIR / "data", BUNDLE_DIR / "bench_data"
T3 = {it["id"]: it for it in B.read_jsonl(BD / "t3.jsonl")}
cases = B.case_index(B.read_jsonl(D / "cases.jsonl"))
retriever = B.Retriever(B.decisions(B.read_jsonl(D / "dataset/train.jsonl"), cases))
picked = [T3[i] for i in ("d03_before", "n02_before", "c01", "d13_before", "n01_before", "c11")]
post = lambda it: {"medium": it["medium"], "description": it["description"], "caption": it["caption"], "image": str(BD / it["image"])}
out = []
for arm, thinking, with_ctx in (("A7", False, False), ("C3", False, True), ("B1", True, False)):
    for it in picked:
        ctx = B.context_block(retriever.context(f"{it['medium']}\n{it['caption']}\n{it['image_text']}")) if with_ctx else None
        with B.arm(model, "base"):
            r = B.reply(model, processor, [{"post": post(it), "rules": it["routed"], "context": ctx}], thinking=thinking, batch_size=1)[0]
        out.append({"arm": arm, "id": it["id"], **r})
        print(f"\n=== {arm} {it['id']} | prompt {r['prompt_tokens']} tok | think {r['think_tokens']} | answer {r['answer_tokens']} | "
              f"{r['seconds']:.1f}s, first answer token at {r['first_answer_seconds']:.1f}s | cap hit {r['cap_hit']}")
        if r["think_text"]:
            print("THINK:", r["think_text"][:700].replace("\n", " "))
        print("ANSWER:", r["text"])
        print("PARSED:", B.parse_reply(r["text"]) is not None, flush=True)
(OUT / "015_pilot.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
# the same posts as verdict prompts, to see what an image costs
ex = lambda it, rule: {"rule": rule, "medium": it["medium"], "ad_description": it["description"], "ad_text": it["caption"], "image": str(BD / it["image"])}
with B.arm(model, "base"):
    t = B.time_checks(model, processor, [[ex(it, r) for r in it["routed"]] for it in picked], warm=1)
print("verdict timing with image:", B.summarize_timing(t), [(c["rule"], round(c["margin"], 2), c["prompt_tokens"]) for c in t["checks"]])
