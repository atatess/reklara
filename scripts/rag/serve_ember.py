"""Serve `/check` with Muse Ember instead of the Glimmer adapter (MET-47). CPU only; the model is on OpenRouter.

    OPENROUTER_KEY_FILE=... UYUM_KEY=... python scripts/rag/serve_ember.py --port 8000

The DM channel (MET-30) and the channel adapter (MET-29) call it exactly as they call the Glimmer server:
`POST /check` with `text`, `image_b64`, `medium`, `description`, `rules`, `evidence`, ... and the `x-uyum-key`
header when `UYUM_KEY` is set. The reply has the same fields plus, per rule, `confidence` (calibrated
probability and band), `question`, `explanation` and, for a fix, `fix` with a re-checked caption.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    if not os.environ.get("UYUM_KEY"):
        sys.exit("Set UYUM_KEY: every /check call is paid, so the server does not start without a key.")
    import uvicorn

    from uyum.rag.reviewer import EmberReviewer
    from uyum.serve import make_app

    reviewer = EmberReviewer().warm()
    uvicorn.run(make_app(reviewer, api_key=os.environ.get("UYUM_KEY")), host=a.host, port=a.port)


if __name__ == "__main__":
    main()
