"""Write notebooks/uyum_g4.ipynb and dist/uyum_bundle.zip (code + dataset).

    python scripts/03_make_notebook.py

Upload both to Colab: open the notebook, pick the G4 runtime, run all; the
second cell asks for the zip.
"""

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CELLS: list[tuple[str, str]] = []


def md(text):
    CELLS.append(("markdown", text.strip("\n")))


def code(text):
    CELLS.append(("code", text.strip("\n")))


md("""
# Uyum: Glimmer as a decision model (Colab G4)

Turns Muse Glimmer 30B into a single-pass decision model for Turkish ad compliance.
For each (ad, rule) pair the model returns a calibrated **P(violation)** from one forward
pass, with no generated reasoning, and Uyum maps it to **publish / fix / escalate**.

Three stages, each compared on the same held-out Advertising Board meetings:

1. **Zero-shot**: frozen Glimmer, read the EVET / HAYIR logits.
2. **Probe**: logistic regression on a frozen hidden layer.
3. **LoRA**: train the answer token on past Board decisions.

**Before running:** Runtime → Change runtime type → **G4 GPU** (RTX PRO 6000, 96 GB).
Have `uyum_bundle.zip` ready to upload. First run with `MODE = "quick"` (about 20 min
plus the 60 GB model download) to check everything end to end, then switch to `"full"`.
""")

code("""
import os, shutil, subprocess, sys, time, json
from pathlib import Path

IN_COLAB = "google.colab" in sys.modules
if IN_COLAB:
    # Muse Glimmer needs transformers >= 5.15. Colab's own build is kept when it is new enough;
    # otherwise 5.15.0 is installed (do that before anything imports transformers).
    # The 4-bit fallback additionally needs: pip install bitsandbytes
    from importlib.metadata import version
    from packaging.version import Version
    pkgs = ["peft", "accelerate", "scikit-learn", "fastapi", "uvicorn"]
    try:
        new_enough = Version(version("transformers")) >= Version("5.15.0")
    except Exception:
        new_enough = False
    if not new_enough:
        pkgs.insert(0, "transformers==5.15.0")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *pkgs], check=True)

import torch
print("torch", torch.__version__, "| cuda", torch.cuda.is_available())
VRAM_GB = torch.cuda.get_device_properties(0).total_memory / 2**30 if torch.cuda.is_available() else 0
if torch.cuda.is_available():
    print(torch.cuda.get_device_name(0), f"{VRAM_GB:.0f} GB VRAM")
print(f"free disk: {shutil.disk_usage('/').free / 2**30:.0f} GB (BF16 weights need ~60)")
""")

md("""
## 1. Code and data

Upload `uyum_bundle.zip` when asked (or set `REPO_URL` to clone the team repo instead).
""")

code("""
REPO_URL = ""   # e.g. "https://github.com/<team>/uyum.git"; leave empty to upload the zip
PROJECT = Path(os.environ.get("UYUM_PROJECT", "/content/uyum"))

if not (PROJECT / "uyum").exists():
    if REPO_URL:
        subprocess.run(["git", "clone", "--depth", "1", REPO_URL, str(PROJECT)], check=True)
    else:
        from google.colab import files
        import zipfile
        up = files.upload()
        PROJECT.mkdir(parents=True, exist_ok=True)
        zipfile.ZipFile(next(iter(up))).extractall(PROJECT)
sys.path.insert(0, str(PROJECT))

from uyum import metrics, pipeline, model as M
from uyum.dataset import read_jsonl, balanced_sample, grouped_dev_split, load_team_ads
from uyum.rules import RULES
print("rules available:", list(RULES))
""")

md("""
## 2. Settings

`RULES_ON` picks the rule families to train and report. `genel` is the Board's overall
verdict (violation vs cleared) and is the number for the pitch backtest.
""")

code("""
MODE = os.environ.get("UYUM_MODE", "quick")          # "quick" to validate, then "full"
MODEL_ID = os.environ.get("UYUM_MODEL_ID", "meta-models/Muse-Glimmer-30B")
FOUR_BIT = torch.cuda.is_available() and VRAM_GB < 70  # BF16 on the G4; 4-bit fallback on small cards
RULES_ON = ["genel", "ortulu_reklam", "indirim_fiyat", "ispat", "sunum"]

SIZES = {  # cases per split (each case yields one example per rule); train is examples
    "tiny":  dict(calib=10,  test=10,  train=16,   epochs=3, batch=4, eval_batch=4),
    "quick": dict(calib=10**9, test=150, train=400,  epochs=1, batch=4, eval_batch=8),
    "full":  dict(calib=10**9, test=10**9, train=4000, epochs=2, batch=4, eval_batch=8),
}[MODE]
LORA_R, LORA_ALPHA, LR, GRAD_ACCUM = 16, 16, 5e-5, 2
MISS_RATE, HOLD_RATE = 0.05, 0.10   # at most 5% of violations auto-published, 10% of clean ads auto-held
MAX_TOKENS = 2048
SAVE_TO_DRIVE = os.environ.get("UYUM_SAVE_TO_DRIVE", "1" if IN_COLAB else "0") == "1"   # keeps the adapter if the session dies

if SAVE_TO_DRIVE:
    from google.colab import drive
    drive.mount("/content/drive")
    OUT = Path("/content/drive/MyDrive/uyum_runs") / f"{MODE}-{time.strftime('%m%d-%H%M')}"
else:
    OUT = Path(os.environ.get("UYUM_OUT", PROJECT / "runs" / MODE))
OUT.mkdir(parents=True, exist_ok=True)
print("mode", MODE, "| model", MODEL_ID, "| 4-bit", FOUR_BIT, "| out", OUT)
""")

code("""
import random
import numpy as np

def take_cases(rows, n, seed=0):
    rows = [e for e in rows if e["rule"] in RULES_ON]
    ids = sorted({e["case_id"] for e in rows})
    random.Random(seed).shuffle(ids)
    keep = set(ids[:n])
    return [e for e in rows if e["case_id"] in keep]

data = PROJECT / "data/dataset"
calib = take_cases(read_jsonl(data / "calib.jsonl"), SIZES["calib"])
test  = take_cases(read_jsonl(data / "test.jsonl"),  SIZES["test"])
pool = [e for e in read_jsonl(data / "train.jsonl") if e["rule"] in RULES_ON]
pool, dev = grouped_dev_split(pool, max(24, min(300, SIZES["train"] // 5)))
train = balanced_sample(pool, SIZES["train"])
from collections import Counter
print("fit quotas:", sorted(Counter((e["rule"], e["label"]) for e in train).items()))
y_test = [e["label"] for e in test]
print(f"fit {len(train)} | grouped dev {len(dev)} | calib {len(calib)} | test {len(test)}")
print("test meetings:", sorted({e["meeting_date"] for e in test}))
""")

md("""
## 3. Load Glimmer

BF16 weights are about 60 GB, so the first load is mostly download time.
""")

code("""
t0 = time.time()
model, processor = M.load(MODEL_ID, four_bit=FOUR_BIT, device_map="auto" if torch.cuda.is_available() else "cpu")
if not torch.cuda.is_available():
    model = model.float()
N_LAYERS = model.config.text_config.num_hidden_layers
LAYERS = sorted({max(1, round(N_LAYERS * f)) for f in (0.4, 0.6, 0.8, 1.0)})
print(f"loaded in {(time.time() - t0) / 60:.1f} min | {N_LAYERS} layers | probe layers {LAYERS}")
if torch.cuda.is_available():
    print(f"VRAM in use: {torch.cuda.memory_allocated() / 2**30:.1f} GB")
""")

md("""
### Smoke test

The prompt ends at `<|start|>assistant to=user<|message|>`, so the very next token is the
answer. The top tokens should be `EV` (EVET) and `H` (HAYIR). If they are not, stop and
check the prompt before spending GPU time.
""")

code("""
ex = train[0]
text = M.render(processor, ex)
print(text[-600:])
enc = processor(text=[text], add_special_tokens=False, return_tensors="pt").to(next(model.parameters()).device)
print("\\nprompt tokens:", enc["input_ids"].shape[1])
with torch.no_grad():
    logits = model(**enc, logits_to_keep=1).logits[0, -1].float()
top = torch.topk(torch.softmax(logits, -1), 8)
yes_id, no_id = M.answer_token_ids(processor)
print("top next tokens:", [(processor.tokenizer.decode([i]), round(p, 3)) for p, i in zip(top.values.tolist(), top.indices.tolist())])
print("answer tokens:", repr(processor.tokenizer.decode([yes_id])), repr(processor.tokenizer.decode([no_id])),
      "| true label:", ex["label"], "| rule:", ex["rule"])
""")

md("""
## 4. Stage 1 and 2: zero-shot readout and hidden-state probe

One pass over calibration, test and the training sample gives both the zero-shot margins
and the features for the probe. Results are cached in `OUT`, so re-running is free.
""")

code("""
from uyum.cache import cached_scores, file_digest
from importlib.metadata import version
from contextlib import nullcontext
from hashlib import sha256
import uuid
base_revision = getattr(model.config, "_commit_hash", None) or uuid.uuid4().hex
score_settings = {"model": MODEL_ID, "revision": base_revision, "four_bit": FOUR_BIT,
                  "model_code": file_digest(PROJECT / "uyum/model.py"),
                  "transformers": version("transformers"), "torch": str(torch.__version__),
                  "processor": processor.to_json_string(), "batch": SIZES["eval_batch"],
                  "tokenizer": sha256(processor.tokenizer.backend_tokenizer.to_str().encode()).hexdigest(),
                  "max_tokens": MAX_TOKENS}
def cached_score(name, examples, layers=None, adapter=None):
    def compute():
        from peft import PeftModel
        with model.disable_adapter() if adapter is None and isinstance(model, PeftModel) else nullcontext():
            res = M.score(model, processor, examples, batch_size=SIZES["eval_batch"], layers=layers, max_length=MAX_TOKENS)
        return res if layers else (res, {})
    return cached_scores(OUT, name, examples, dict(score_settings, layers=layers, adapter=adapter),
                         lambda row: M.render(processor, row), compute)

m_cal, f_cal = cached_score("zeroshot_calib", calib, LAYERS)
m_test, f_test = cached_score("zeroshot_test", test, LAYERS)
_, f_dev = cached_score("zeroshot_dev", dev, LAYERS)
m_train, f_train = cached_score("zeroshot_train", train, LAYERS)

reports, configs = {}, {}
configs["zero-shot"] = pipeline.calibrate(m_cal, calib, MISS_RATE, HOLD_RATE)
reports["zero-shot"] = pipeline.evaluate(m_test, test, configs["zero-shot"])
print(pipeline.table(reports))
""")

code("""
y_train = [e["label"] for e in train]
best = None
for layer in LAYERS:
    clf = M.fit_probe(f_train[layer], y_train)
    auc = metrics.auroc([e["label"] for e in dev], M.probe_margin(clf, f_dev[layer]))
    print(f"layer {layer:>3}: grouped dev AUROC {auc:.3f}")
    if best is None or auc > best[0]:
        best = (auc, layer, clf)
_, PROBE_LAYER, probe = best
configs["probe"] = pipeline.calibrate(M.probe_margin(probe, f_cal[PROBE_LAYER]), calib, MISS_RATE, HOLD_RATE)
reports["probe"] = pipeline.evaluate(M.probe_margin(probe, f_test[PROBE_LAYER]), test, configs["probe"])
print(f"\\nbest probe layer: {PROBE_LAYER}\\n")
print(pipeline.table(reports))
""")

md("""
## 5. Stage 3: LoRA on the answer token

Trains only the language model's attention and MLP projections; the vision encoder stays
frozen. The loss is a two-way cross-entropy between the EVET and HAYIR logits.
""")

code("""
fit, m_fit = train, m_train
# Start from calibrated zero-shot margins: per-rule Platt fit, slope kept in a sane range.
offsets = {}
for rule in RULES_ON:
    pick = [i for i, e in enumerate(fit) if e["rule"] == rule]
    a, b = metrics.fit_platt(m_fit[pick], [fit[i]["label"] for i in pick]) if len(pick) >= 10 else (1.0, 0.0)
    offsets[rule] = (float(min(max(a, 0.25), 4.0)), float(b))
print("offsets", {k: (round(a, 3), round(b, 3)) for k, (a, b) in offsets.items()})

model = M.add_lora(model, r=LORA_R, alpha=LORA_ALPHA)
steps = int(np.ceil(len(fit) / SIZES["batch"]) * SIZES["epochs"])
history = M.train_lora(model, processor, fit, epochs=SIZES["epochs"], batch_size=SIZES["batch"],
                       grad_accum=GRAD_ACCUM if MODE != "tiny" else 1, lr=LR if MODE != "tiny" else 2e-2,
                       max_length=MAX_TOKENS, offsets=offsets, dev=dev or None,
                       eval_fn=lambda step: model.save_pretrained(OUT / "adapter_last"),
                       eval_every=max(2, min(100, steps // 4)))
model.save_pretrained(OUT / "adapter")
if torch.cuda.is_available():
    print(f"peak VRAM: {torch.cuda.max_memory_allocated() / 2**30:.1f} GB")
""")

code("""
adapter_key = {f.name: file_digest(f) for f in (OUT / "adapter").glob("adapter*") if f.is_file()}
l_cal, _ = cached_score("lora_calib", calib, adapter=adapter_key)
l_test, _ = cached_score("lora_test", test, adapter=adapter_key)
configs["lora"] = pipeline.calibrate(l_cal, calib, MISS_RATE, HOLD_RATE)
reports["lora"] = pipeline.evaluate(l_test, test, configs["lora"])
print(pipeline.table(reports))
""")

md("""
## 6. Results

- **auroc**: ranking quality, unaffected by the 89% violation base rate in Board files.
- **ece**: calibration error of P(violation) after Platt scaling on the calibration meetings.
- **violations_caught / missed**: share of real violations sent to *fix* / wrongly *published*.
- **compliant_held**: share of cleared ads wrongly sent to *fix*.
- **sent_to_review**: share escalated to a human.

The general-card backtest and case-level policy replays below describe historical Board filings.
""")

code("""
FINAL = "lora"   # the Checker below serves margin-based methods: "lora" or "zero-shot"
print(pipeline.table(reports))
g = reports[FINAL].get("genel")
if g:
    n_v = sum(e["label"] for e in test if e["rule"] == "genel")
    print(f"\\nBacktest ({FINAL}): of {n_v} ads the Board found in breach at meetings "
          f"{min(e['meeting'] for e in test)}-{max(e['meeting'] for e in test)}, Uyum sent "
          f"{g['violations_caught']:.0%} to fix and published {g['violations_missed']:.0%}; "
          f"it held {g['compliant_held']:.0%} of the cleared ads and escalated {g['sent_to_review']:.0%} of all files.")

pipeline.save_config(OUT / "decision_config.json", configs[FINAL],
                     {"method": FINAL, "model": MODEL_ID, "four_bit": FOUR_BIT, "mode": MODE,
                      "lora": {"r": LORA_R, "alpha": LORA_ALPHA}, "probe_layer": PROBE_LAYER})
from uyum.policy import replay
board_policies = replay(calib, l_cal, test, l_test, configs[FINAL], [r for r in RULES_ON if r != "genel"]) if MODE == "full" else {}
print("Historical Board policy counts:", board_policies)
json.dump({"reports": reports, "board_policies": board_policies, "loss": history, "sizes": SIZES, "rules": RULES_ON},
          open(OUT / "results.json", "w"), indent=1)

import matplotlib.pyplot as plt
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
for name, margin in (("zero-shot", m_test), ("lora", l_test)):
    p = pipeline.probabilities(margin, test, configs[name])
    edges = np.linspace(0, 1, 11)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, 9)
    xs = [p[idx == b].mean() for b in range(10) if (idx == b).any()]
    ys = [np.array(y_test)[idx == b].mean() for b in range(10) if (idx == b).any()]
    ax[0].plot(xs, ys, marker="o", label=name)
ax[0].plot([0, 1], [0, 1], "k--", lw=1); ax[0].set_xlabel("predicted P(violation)"); ax[0].set_ylabel("observed rate")
ax[0].set_title("Calibration on held-out meetings"); ax[0].legend()
ax[1].plot(history, lw=0.6); ax[1].set_title("LoRA training loss"); ax[1].set_xlabel("step")
fig.tight_layout(); fig.savefig(OUT / "results.png", dpi=150)
print("saved to", OUT)
""")

md("""
## 7. The team's own ads (the number that matters for the product)

Compare four inputs on the same labelled development images. Supply native captions
and Turkish OCR in separate columns. For the existing G4 adapter, run the bundled
`scripts/05_creative_ablation.py` directly to skip Board training.
""")

code("""
from uyum.creative import creative_dev, compare_inputs
processor.image_processor.max_image_tokens = 1024
ads_csv = PROJECT / "data/ads/ads.csv"
if ads_csv.exists():
    ads = creative_dev(ads_csv)
    with model.disable_adapter():
        base_inputs = compare_inputs(model, processor, ads)
    adapter_inputs = compare_inputs(model, processor, ads)
    creative_result = {"ids": [r["id"] for r in ads], "labels": [r["label"] for r in ads],
                       "base": base_inputs, "adapter": adapter_inputs, "image_tokens": 1024}
    (OUT / "creative_dev.json").write_text(json.dumps(creative_result, allow_nan=False), encoding="utf-8")
    print({arm: result["rules"] for arm, result in adapter_inputs.items()})
else:
    print("No creative manifest. Skipping the paired image benchmark.")
""")

md("""
## 8. Serve it to the demo app

`checker.check(...)` is the product call. Set `UYUM_SERVE=1` and `UYUM_API_KEY` to expose it at a public
`trycloudflare.com` URL protected by `API_KEY`; the URL dies with the Colab session,
so record the backup demo video while it is up.
""")

code("""
from uyum.serve import Checker, make_app

checker = Checker(model, processor, str(OUT / "decision_config.json"),
                  rules=[r for r in RULES_ON if r != "genel"])
demo = checker.check(
    text="Bu serumu 2 haftadır kullanıyorum, cildim bambaşka oldu! Link profilde 💫 #ciltbakımı @ornekmarka",
    medium="Instagram", description="Influencer gönderisi", rules=["ortulu_reklam"],
    sponsorship_confirmed=True, evidence={"ortulu_reklam": "Demo örneği: marka ile ücretli iş birliği."})
print(json.dumps(demo, ensure_ascii=False, indent=1))
""")

code("""
SERVE = os.environ.get("UYUM_SERVE", "0") == "1"
API_KEY = os.environ.get("UYUM_API_KEY", "").strip()
if SERVE:
    if not API_KEY:
        raise ValueError("Set UYUM_API_KEY before opening the public tunnel")
    import threading, re, uvicorn
    threading.Thread(target=lambda: uvicorn.run(make_app(checker, API_KEY), host="0.0.0.0", port=8000,
                                                log_level="warning"), daemon=True).start()
    if not Path("cloudflared").exists():
        subprocess.run(["wget", "-q", "-O", "cloudflared",
                        "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"], check=True)
        os.chmod("cloudflared", 0o755)
    tunnel = subprocess.Popen(["./cloudflared", "tunnel", "--url", "http://localhost:8000"],
                              stderr=subprocess.PIPE, text=True)
    for line in tunnel.stderr:
        hit = re.search(r"https://[-a-z0-9]+\\.trycloudflare\\.com", line)
        if hit:
            print("POST", hit.group(0) + "/check", "  authenticate with x-uyum-key")
            break
""")

md("""
## 9. Take it with you

The adapter is about 100-200 MB. With `SAVE_TO_DRIVE` on it is already in
`MyDrive/uyum_runs/`; otherwise download the zip below. To run offline on a 24 GB card,
merge the adapter into the BF16 weights and convert to a 4-bit GGUF with llama.cpp, then
read the same two token logprobs. That path is not tested in this notebook.
""")

code("""
if IN_COLAB and not SAVE_TO_DRIVE and os.environ.get("UYUM_DOWNLOAD", "1") == "1":
    from google.colab import files
    shutil.make_archive("/content/uyum_run", "zip", OUT)
    files.download("/content/uyum_run.zip")
""")

md("""
## 10. Keep the runtime

Colab drops a runtime that sits idle, and a G4 may not be available again. This cell
runs until you interrupt it, so the runtime always has a cell executing. The endpoint
from section 8 keeps answering while it runs. Keep this browser tab open. It does not
extend Colab's maximum session length, and the runtime uses compute units the whole time.
""")

code("""
KEEP_ALIVE = os.environ.get("UYUM_KEEP_ALIVE", "1" if IN_COLAB else "0") == "1"
t_start = time.time()
while KEEP_ALIVE:
    time.sleep(600)
    print(f"alive {(time.time() - t_start) / 3600:.1f} h", flush=True)
""")

# ------------------------------------------------------------------- write

nb = {
    "cells": [
        {"cell_type": t, "metadata": {}, "source": s.splitlines(keepends=True),
         **({"outputs": [], "execution_count": None} if t == "code" else {})}
        for t, s in CELLS
    ],
    "metadata": {
        "accelerator": "GPU",
        "colab": {"gpuType": "G4", "machine_shape": "hm", "provenance": []},
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python"},
    },
    "nbformat": 4,
    "nbformat_minor": 5,
}
out = ROOT / "notebooks/uyum_g4.ipynb"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
print("wrote", out)

bundle = ROOT / "dist/uyum_bundle.zip"
bundle.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as z:
    for pattern in ("run_g4.py", "scripts/05_creative_ablation.py", "scripts/06_train_creative.py",
                    "notebooks/uyum_g4.ipynb", "uyum/*.py", "data/dataset/*.jsonl", "data/dataset/release.json", "data/regulation/articles.json",
                    "data/ads/README.md", "data/ads/ads.csv", "data/ads/images/*"):
        for f in sorted(ROOT.glob(pattern)):
            if "example" in f.name:
                continue
            z.write(f, f.relative_to(ROOT))
print("wrote", bundle, f"({bundle.stat().st_size / 2**20:.1f} MB)")
