# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "marimo",
#     "numpy",
#     "scikit-learn",
#     "pillow",
#     "torch",
#     "torchvision",
#     "transformers==5.24.0",
#     "peft>=0.22.0",
#     "accelerate",
# ]
# ///
"""Score both full-run LoRA adapters on the test set, BF16, native context window (molab, RTX PRO 6000)."""

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import hashlib
    import json
    import os
    import shutil
    import sys
    import time
    import zipfile
    from pathlib import Path

    import marimo as mo
    import numpy as np
    import torch

    TINY = os.environ.get("UYUM_TEST_MODEL")  # a tiny random checkpoint, only for testing this file on CPU
    MODEL_ID = TINY or "meta-models/Muse-Glimmer-30B"
    V2_SHA256 = os.environ.get("UYUM_V2_SHA256", "14121ef695ec6aca31f89c4998942392ae9694f57335738b58c9d91131519cf7")
    if not TINY:
        assert torch.cuda.is_available(), "No GPU: attach the RTX PRO 6000 from the notebook's specs button"
        _gb = torch.cuda.get_device_properties(0).total_memory / 2**30
        print(torch.cuda.get_device_name(0), f"{_gb:.0f} GB | torch {torch.__version__}")
        assert _gb >= 70, "BF16 needs about 60 GB of VRAM"
    return (
        MODEL_ID,
        Path,
        TINY,
        V2_SHA256,
        hashlib,
        json,
        mo,
        np,
        os,
        shutil,
        sys,
        time,
        torch,
        zipfile,
    )


@app.cell
def _(mo):
    mo.md("""
    # Muse Glimmer 30B with both LoRA adapters, BF16, native context window

    Upload these three files with the file browser (left sidebar), next to this notebook:

    | File | What it is |
    | --- | --- |
    | `uyum_bundle_pr12.zip` | code and `board-citations-v2` data |
    | `adapter_v2.zip` | newer adapter, run `board-v2-20261204-162706`, step 1200 |
    | `uyum_adapter.zip` | first adapter, run `full-1204` (Drive `uyum_runs/full-1204`) |

    Nothing is truncated. The base model was already scored, so only the adapters are scored here:
    both on the test set first (AUROC is printed after each), then both on calibration.
    """)


@app.cell
def _(Path, V2_SHA256, hashlib, mo, os, zipfile):
    _roots = [Path(p) for p in (os.environ.get("UYUM_FILES"), mo.notebook_dir(), Path.cwd()) if p]
    WORK = Path(os.environ.get("UYUM_WORK", Path.cwd() / "uyum_work"))
    WORK.mkdir(parents=True, exist_ok=True)

    def _find(pattern):
        return next((z for r in _roots for z in sorted(r.glob(pattern))), None)

    _zips = {"bundle": _find("uyum_bundle_pr12*.zip"), "v2": _find("adapter_v2*.zip"), "full-1204": _find("uyum_adapter*.zip")}
    mo.stop(
        any(z is None for z in _zips.values()),
        mo.md(f"**Upload the missing file(s), then rerun this cell:** {[k for k, z in _zips.items() if z is None]}"),
    )
    for _name, _z in _zips.items():
        zipfile.ZipFile(_z).extractall(WORK / _name)

    def _sha(path):
        with open(path, "rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()

    ADAPTERS = {}
    for _name in ("v2", "full-1204"):
        _dirs = [h.parent for h in (WORK / _name).rglob("adapter_config.json")]
        _dirs.sort(key=lambda d: (d.name != "adapter", len(d.parts)))  # the best checkpoint is saved as "adapter"
        assert _dirs, f"no adapter_config.json inside {_zips[_name].name}"
        ADAPTERS[_name] = {"dir": _dirs[0], "sha256": _sha(_dirs[0] / "adapter_model.safetensors")}
        print(_name, _dirs[0], ADAPTERS[_name]["sha256"][:16])
    assert ADAPTERS["v2"]["sha256"] == V2_SHA256, "adapter_v2.zip is not the step-1200 board-v2 adapter"
    assert ADAPTERS["full-1204"]["sha256"] != V2_SHA256, "uyum_adapter.zip holds the same weights as adapter_v2.zip"
    return ADAPTERS, WORK


@app.cell
def _(TINY, WORK, json, os, sys):
    PROJECT = WORK / "bundle"
    sys.path.insert(0, str(PROJECT))
    from uyum import metrics, pipeline, prompt, rules as R, model as M
    from uyum.dataset import read_jsonl

    # Lift every character clip (ad text 2500, description 600, rule card 3200).
    prompt._clip = lambda s, n: (s or "").strip()
    R.CARD_CHAR_LIMIT = 10**9

    release = json.loads((PROJECT / "data/dataset/release.json").read_text(encoding="utf-8"))
    assert release["version"] == "board-citations-v2"
    data = {k: read_jsonl(PROJECT / f"data/dataset/{k}.jsonl") for k in ("test", "calib")}
    for _k, _rows in data.items():
        assert len(_rows) == release["splits"][_k]["rows"]
    if TINY:  # a few rows of every rule and label
        _n = int(os.environ.get("UYUM_LIMIT", "10"))
        for _k, _rows in data.items():
            _seen = {}
            data[_k] = [e for e in _rows if _seen.setdefault((e["rule"], e["label"]), []).append(1)
                        or len(_seen[(e["rule"], e["label"])]) <= _n]
    print({k: len(v) for k, v in data.items()})
    return M, data, metrics, pipeline, release


@app.cell
def _(M, MODEL_ID, TINY, data, np, time, torch):
    _t0 = time.time()
    base_model, processor = M.load(MODEL_ID, four_bit=False)
    CTX = base_model.config.text_config.max_position_embeddings
    _dtypes = {str(p.dtype) for p in base_model.parameters()}
    print(f"loaded in {(time.time() - _t0) / 60:.1f} min | {_dtypes} | native context window {CTX:,} tokens")
    assert _dtypes == {"torch.bfloat16"}

    LEN = {k: np.array([len(i) for i in processor.tokenizer([M.render(processor, e) for e in rows], add_special_tokens=False)["input_ids"]])
           for k, rows in data.items()}
    length_stats = {k: {"min": int(v.min()), "median": int(np.median(v)), "max": int(v.max())} for k, v in LEN.items()}
    print("prompt tokens:", length_stats)
    if not TINY:
        assert max(s["max"] for s in length_stats.values()) < CTX

    # Smoke test on the longest test prompt with the base model: the next token must be EVET / HAYIR.
    _longest = data["test"][int(LEN["test"].argmax())]
    _enc = processor(text=[M.render(processor, _longest)], add_special_tokens=False, return_tensors="pt").to(next(base_model.parameters()).device)
    with torch.inference_mode():
        _p = torch.softmax(base_model(**_enc, logits_to_keep=1, use_cache=False).logits[0, -1].float(), -1)
    _yes, _no = M.answer_token_ids(processor)
    print("P(EVET)+P(HAYIR) =", round(float(_p[_yes] + _p[_no]), 4))
    if not TINY:
        assert float(_p[_yes] + _p[_no]) > 0.5, "check the prompt format"

    probe_rows = data["test"][:8]
    probe_base = M.score(base_model, processor, probe_rows, batch_size=4, max_length=None if TINY else CTX, progress=False)
    return (
        CTX,
        LEN,
        base_model,
        length_stats,
        probe_base,
        probe_rows,
        processor,
    )


@app.cell
def _(
    ADAPTERS,
    CTX,
    M,
    TINY,
    base_model,
    np,
    probe_base,
    probe_rows,
    processor,
):
    from peft import PeftModel

    peft_model = PeftModel.from_pretrained(base_model, str(ADAPTERS["v2"]["dir"]), adapter_name="v2")
    peft_model.load_adapter(str(ADAPTERS["full-1204"]["dir"]), adapter_name="full-1204")
    peft_model.eval()
    _seen = {"base": probe_base}
    for _name in ADAPTERS:
        peft_model.set_adapter(_name)
        _trained = [n for n, w in peft_model.named_parameters() if f"lora_B.{_name}." in n and w.abs().sum() > 0]
        assert _trained, f"{_name}: no trained weights loaded"
        _m = M.score(peft_model, processor, probe_rows, batch_size=4, max_length=None if TINY else CTX, progress=False)
        for _other, _om in _seen.items():
            assert not np.array_equal(_m, _om), f"{_name} gives the same margins as {_other}"
        _seen[_name] = _m
        print(_name, len(_trained), "trained LoRA matrices")
    return (peft_model,)


@app.cell
def _(
    ADAPTERS,
    CTX,
    LEN,
    M,
    TINY,
    WORK,
    data,
    metrics,
    np,
    peft_model,
    processor,
    time,
    torch,
):
    OUT = WORK / "results"
    OUT.mkdir(exist_ok=True)
    BATCH_TOKENS, MAX_BATCH = 48_000, 32  # padded tokens per forward pass

    def score_split(name, split):
        """Resumable: margins are saved every ~200 rows, keyed by the adapter's checksum."""
        rows, n = data[split], LEN[split]
        path = OUT / f"{name}_{split}_{ADAPTERS[name]['sha256'][:12]}.npz"
        margin = np.full(len(rows), np.nan, dtype=np.float32)
        if path.exists():
            saved = np.load(path)
            assert saved["id"].tolist() == [e["id"] for e in rows], f"{path.name} belongs to different data"
            margin = saved["margin"].copy()
        peft_model.set_adapter(name)
        todo = [int(i) for i in np.argsort(n) if np.isnan(margin[i])]
        budget, t0, done, last = BATCH_TOKENS, time.time(), 0, 0
        while todo:
            batch = []
            for i in todo[:MAX_BATCH]:  # ascending length, so n[i] is the padded width
                if batch and n[i] * (len(batch) + 1) > budget:
                    break
                batch.append(i)
            try:
                m = M.score(peft_model, processor, [rows[i] for i in batch], batch_size=len(batch),
                            max_length=None if TINY else CTX, progress=False)
            except torch.cuda.OutOfMemoryError:
                if len(batch) == 1:
                    raise
                budget = int(n[batch].max()) * max(1, len(batch) // 2)
                torch.cuda.empty_cache()
                print("OOM, token budget now", budget)
                continue
            margin[batch] = m
            todo = todo[len(batch):]
            done += len(batch)
            if done - last >= 200 or not todo:
                last = done
                np.savez(path, margin=margin, id=np.array([e["id"] for e in rows]))
                rate = done / max(time.time() - t0, 1e-6)
                print(f"{name} {split}: {len(rows) - len(todo)}/{len(rows)}  {rate:.1f} ex/s  eta {len(todo) / rate / 60:.1f} min", flush=True)
        assert not np.isnan(margin).any()
        return margin

    margins = {name: {} for name in ADAPTERS}
    for _split in ("test", "calib"):  # test first: AUROC needs nothing else, if the sandbox is reclaimed
        for _name in ADAPTERS:
            margins[_name][_split] = score_split(_name, _split)
            if _split == "test":
                _rule = np.array([e["rule"] for e in data["test"]])
                _y = np.array([e["label"] for e in data["test"]])
                print(f"AUROC {_name}:", {str(r): round(metrics.auroc(_y[_rule == r], margins[_name]["test"][_rule == r]), 3)
                                          for r in np.unique(_rule)}, flush=True)
    return OUT, margins


@app.cell
def _(
    ADAPTERS,
    CTX,
    MODEL_ID,
    OUT,
    WORK,
    data,
    json,
    length_stats,
    margins,
    metrics,
    mo,
    np,
    pipeline,
    release,
    shutil,
):
    BASE_AUROC = {"genel": 0.708, "haksiz_uygulama": 0.663, "indirim_fiyat": 0.927, "ispat": 0.583,
                  "ortulu_reklam": 0.933, "sunum": 0.618}  # runs/native-context/base/results.json
    FIVE = ["genel", "ortulu_reklam", "indirim_fiyat", "ispat", "sunum"]  # the rules the adapters were trained on

    def _prf(y, pred):
        tp, fp, fn = int((pred & (y == 1)).sum()), int((pred & (y == 0)).sum()), int((~pred & (y == 1)).sum())
        p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
        return {"precision": p, "recall": r, "f1": 2 * p * r / max(p + r, 1e-12)}

    _test = data["test"]
    _y = np.array([e["label"] for e in _test])
    _rule = np.array([e["rule"] for e in _test])
    result = {"model": MODEL_ID, "dataset": release["version"], "dtype": "bfloat16", "context_window": CTX,
              "truncation": "none", "prompt_tokens": length_stats, "adapters": {}}
    reports = {}
    for _name, _m in margins.items():
        _cfg = pipeline.calibrate(_m["calib"], data["calib"], 0.05, 0.10)
        _rep = pipeline.evaluate(_m["test"], _test, _cfg)
        _p = pipeline.probabilities(_m["test"], _test, _cfg)
        for _r, _v in _rep.items():
            _k = _rule == _r
            _v.update(_prf(_y[_k], _p[_k] >= 0.5))
            _v["accuracy_raw"] = float(((_m["test"][_k] > 0) == (_y[_k] == 1)).mean())
            _v["majority_baseline"] = float(max(_y[_k].mean(), 1 - _y[_k].mean()))
        _k5 = np.isin(_rule, FIVE)
        reports[_name] = _rep
        result["adapters"][_name] = {
            "sha256": ADAPTERS[_name]["sha256"],
            "macro_auroc_5_rules": float(np.mean([_rep[r]["auroc"] for r in FIVE])),
            "macro_auroc_6_rules": float(np.mean([v["auroc"] for v in _rep.values()])),
            "accuracy@0.5_5_rules": float(((_p[_k5] >= 0.5) == (_y[_k5] == 1)).mean()),
            "ece_5_rules": metrics.ece(_y[_k5], _p[_k5]),
            "per_rule": _rep,
        }
        pipeline.save_config(OUT / f"decision_config_{_name}.json", _cfg, {"method": "lora", "adapter": _name, "model": MODEL_ID})
        with open(OUT / f"test_predictions_{_name}.jsonl", "w", encoding="utf-8") as _f:
            for _e, _mg, _pr in zip(_test, _m["test"], _p):
                _f.write(json.dumps({"id": _e["id"], "rule": _e["rule"], "label": _e["label"], "margin": round(float(_mg), 4),
                                     "p_violation": round(float(_pr), 4),
                                     "decision": str(metrics.triage([_pr], _cfg[_e["rule"]]["thresholds"])[0])},
                                    ensure_ascii=False) + "\n")
    (OUT / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    for _cols in (("n", "violation_rate", "auroc", "f1", "ece"),
                  ("n", "violations_caught", "violations_missed", "compliant_held", "sent_to_review")):
        print(pipeline.table(reports, cols=_cols), "\n")
    print("RESULT_JSON " + json.dumps({k: {a: b for a, b in v.items() if a != "per_rule"} for k, v in result["adapters"].items()}))

    _lines = ["| Rule | Base | " + " | ".join(reports) + " |", "| --- | ---: |" + " ---: |" * len(reports)]
    for _r in sorted(BASE_AUROC):
        _lines.append(f"| `{_r}` | {BASE_AUROC[_r]:.3f} | " + " | ".join(f"{reports[n][_r]['auroc']:.3f}" for n in reports) + " |")
    _zip = shutil.make_archive(str(WORK / "uyum_native_lora_results"), "zip", OUT)
    with open(_zip, "rb") as _f:
        _bytes = _f.read()
    mo.vstack([mo.md("## Test AUROC\n\n" + "\n".join(_lines)),
               mo.download(data=_bytes, filename="uyum_native_lora_results.zip", label="Download results")])


if __name__ == "__main__":
    app.run()
