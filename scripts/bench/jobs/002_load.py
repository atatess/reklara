# Install what is missing, load Glimmer once, and print how the chat template lays out reasoning.
import json, subprocess, sys, time
from importlib.metadata import version
from packaging.version import Version

t0 = time.time()
assert NS.get("GPU_OK", True), "GPU too small for Glimmer 30B in BF16; not loading"
pkgs = ["peft", "accelerate", "scikit-learn"]
try:
    new_enough = Version(version("transformers")) >= Version("5.15.0")
except Exception:
    new_enough = False
if not new_enough:
    pkgs.insert(0, "transformers==5.15.0")
subprocess.run([sys.executable, "-m", "pip", "install", "-q", *pkgs], check=True)

import torch
gpu = torch.cuda.get_device_properties(0)
print("torch", torch.__version__, "| transformers", version("transformers"), "| peft", version("peft"))
print(gpu.name, round(gpu.total_memory / 2**30), "GiB", flush=True)

BUNDLE_DIR = use_bundle("{{BUNDLE}}", "{{BUNDLE_SHA}}")
from uyum import model as M
from uyum.dataset import read_jsonl

if "model" not in NS:
    model, processor = M.load()
print(f"model ready after {(time.time() - t0) / 60:.1f} min | VRAM {torch.cuda.memory_allocated() / 2**30:.1f} GB", flush=True)

tok = processor.tokenizer
template = getattr(processor, "chat_template", None) or tok.chat_template
(OUT / "chat_template.jinja").write_text(template if isinstance(template, str) else json.dumps(template), encoding="utf-8")
print("template chars:", len(template))
print("special tokens:", tok.all_special_tokens[:80])
print("generation config:", model.generation_config.to_dict())

calib = [e for e in read_jsonl(BUNDLE_DIR / "data/dataset/calib.jsonl") if e["rule"] == "indirim_fiyat"]
samples = [next(e for e in calib if e["label"] == 1), next(e for e in calib if e["label"] == 0)]
device = next(model.parameters()).device
report = []
for strength in ("low", "medium", "high"):
    for ex in samples:
        text = processor.apply_chat_template(M.messages(ex), add_generation_prompt=True, tokenize=False,
                                             reasoning_strength=strength)
        enc = processor(text=[text], add_special_tokens=False, return_tensors="pt").to(device)
        torch.cuda.synchronize(); t = time.time()
        with torch.inference_mode():
            out = model.generate(**enc, max_new_tokens=700, do_sample=False)
        torch.cuda.synchronize(); dt = time.time() - t
        new = out[0, enc["input_ids"].shape[1]:]
        decoded = tok.decode(new, skip_special_tokens=False)
        report.append({"strength": strength, "label": ex["label"], "prompt_tokens": int(enc["input_ids"].shape[1]),
                       "new_tokens": int(len(new)), "seconds": round(dt, 2), "prompt_tail": text[-400:],
                       "ids_head": new[:40].tolist(), "output": decoded})
        print(f"\n--- strength {strength} | label {ex['label']} | prompt {enc['input_ids'].shape[1]} tok | "
              f"{len(new)} new tok in {dt:.1f}s ({len(new) / dt:.1f} tok/s)")
        print("PROMPT TAIL:", repr(text[-300:]))
        print("OUTPUT:", repr(decoded[:1500]))
(OUT / "001_template_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
print("answer prefix ids:", tok.encode(M.ANSWER_PREFIX, add_special_tokens=False),
      "| yes/no ids:", M.answer_token_ids(processor))
