# Base model, native context window

Frozen (not fine-tuned) Muse Glimmer 30B in BF16 on `board-citations-v2`, with no
character or token clipping. Run on 4 December 2026 on a Colab A100 (80 GB).
| Notebook | What it does |
| --- | --- |
| [`uyum_glimmer_native.ipynb`](../../notebooks/uyum_glimmer_native.ipynb) | base model only |
| [`uyum_glimmer_native_lora.ipynb`](../../notebooks/uyum_glimmer_native_lora.ipynb) | newer `board-v2` LoRA adapter only; not run yet |
| [`uyum_glimmer_native_lora_molab.py`](../../notebooks/uyum_glimmer_native_lora_molab.py) | marimo (molab, RTX PRO 6000): both adapters, `full-1204` and `board-v2`; not run on the 30B model yet |
| [`uyum_glimmer_native_executed.ipynb`](uyum_glimmer_native_executed.ipynb) | the base run as it ran, with outputs |

To rerun, build the bundle with `python scripts/03_make_notebook.py`, then upload
`dist/uyum_bundle.zip` under the name `uyum_bundle_pr12.zip` when the notebook asks.

| File in `base/` | Contents |
| --- | --- |
| `results.json` | run settings, overall and per-rule metrics |
| `decision_config_zero-shot.json` | Platt scaling and triage thresholds, fitted on calib only |
| `test_predictions_zero-shot.jsonl` | margin, probability and route for each of the 3,721 test rows |
| `zero-shot_test.npz`, `zero-shot_calib.npz` | raw EVET - HAYIR margins with example IDs |
