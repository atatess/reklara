# Project instructions

Use built-in web tools, the native in-app browser, and the Chrome extension for browser work. Use third-party browser controllers only when the user explicitly requests them.

Read [docs/status.md](docs/status.md) for the latest G4 results, open work and team decisions. [README.md](README.md) covers the layout and how to run things.

## Ground rules

- `uyum` is the code name. Use "Reklara" as the product name in user-facing text such as the pitch, UI or demo copy. "Glimmer Gate" is the model name.
- Report results as agreement with the Board's findings, not as accuracy on real ads. The Board descriptions contain the findings. Real-creative evaluation is pending.
- Choose thresholds on the calibration split only, then evaluate on test. Never tune on `data/dataset/test.jsonl` or `runs/full/full/dataset/test.jsonl`.
- Keep each advertiser or campaign inside one split when adding data.
- Don't commit secrets, `.env`, model weights or adapters. Adapters go to Drive or Hugging Face.
- Run `HF_HOME=.hf_cache python -m pytest` before opening a PR. The tests load a tiny random Glimmer checkpoint on CPU.
- Tasks are tracked in Linear. Team key `MET`. Put the issue ID (e.g. `MET-10`) in branch names and PR titles.
- `run_g4.py` and `notebooks/uyum_g4.ipynb` assume the bundle unpacks at `/content/uyum`. Regenerate the notebook with `scripts/03_make_notebook.py` instead of editing it by hand.
