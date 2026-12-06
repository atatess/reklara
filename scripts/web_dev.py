"""Run the Reklara web app locally (MET-10).

    python scripts/web_dev.py                 # pages + the discount checks (no model, no key)
    python scripts/web_dev.py --ember         # pages + Muse Ember behind the same routes (needs the OpenRouter key)

Open http://127.0.0.1:8765/. Without `--ember` only discount posts get a real answer from the server
(the Article 14 form needs no model); the page's own examples and the preview states in docs/web.md
work either way.
On the VPS the same two calls, `webui.mount_api` and `webui.mount_pages`, go into the one process of
docs/backend.md.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def discount_only_checker():
    """`Checker` with no model: it decides discount posts from the Article 14 form (see docs/demo-chat.md)."""
    from uyum import serve

    cfg = {"platt": [1, 0], "thresholds": {"t_publish": .1, "t_fix": .9}}
    checker = serve.Checker(None, None, {"rules": {"indirim_fiyat": cfg}})

    def check(**kwargs):
        kwargs["rules"] = ["indirim_fiyat"]
        return checker.check(**kwargs)

    return check


def build(ember: bool = False):
    from fastapi import FastAPI

    from uyum import webui

    app = FastAPI(title="Reklara")
    if ember:
        from uyum.rag.reviewer import EmberReviewer
        check = EmberReviewer().warm().check
    else:
        check = discount_only_checker()

    @app.get("/health")
    def health():
        return {"ok": True, "checker": "ember" if ember else "discount-only"}

    @app.get("/_hata/500", include_in_schema=False)
    def boom():
        """Development only: fail on purpose, to look at the 500 page."""
        raise RuntimeError("web_dev: asked for the 500 page")

    webui.mount_api(app, check)
    webui.mount_pages(app)
    return app


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--ember", action="store_true", help="use Muse Ember (hosted) for every rule")
    a = ap.parse_args()
    import uvicorn

    uvicorn.run(build(a.ember), host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
