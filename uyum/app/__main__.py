"""python -m uyum.app [--port 8000]

Settings come from the environment, or a `.env` file in the working directory (never commit it):

    UYUM_KEY             key for `/check`
    OPENROUTER_API_KEY   or OPENROUTER_KEY_FILE: Muse Ember
    IG_VERIFY_TOKEN, IG_ACCESS_TOKEN, IG_APP_SECRET, META_APP_SECRET   see docs/instagram-setup.md
    IG_UNIFIED_ACCOUNT   the Instagram account ID, for Unified Login only
    IG_SENDER_TURNS, IG_SENDER_CHECKS, IG_DAILY_USD   daily DM limits (defaults in uyum/budget.py)
    WHISPER_MODEL        optional path to a whisper.cpp model for video speech
    UYUM_THREADS         torch threads for retrieval (default: all cores but one); set it to the CPU cap
    FORWARDED_ALLOW_IPS  the proxy's address or network (uvicorn), so web rate limits see each visitor
    REKLARA_WEB_CHECKS_PER_HOUR, REKLARA_WEB_CHECKS_PER_DAY, REKLARA_FEEDBACK_FILE   see docs/web.md
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

import httpx

from .. import instagram as ig
from ..instagram_login import InstagramLogin
from ..budget import DAILY_USD, SENDER_CHECKS, SENDER_TURNS, Budget
from ..rag import llm
from ..rag.checker import Checker
from ..rag.reviewer import EmberReviewer
from .server import build


def load_env(path: Path = Path(".env")) -> None:
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


def need(name: str) -> str:
    return os.environ.get(name) or sys.exit(f"Set {name} (environment or .env)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # httpx logs full request URLs at INFO, including signed CDN query strings.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_env()
    api_key, verify, token = need("UYUM_KEY"), need("IG_VERIFY_TOKEN"), need("IG_ACCESS_TOKEN")
    secrets = [os.environ.get("IG_APP_SECRET", ""), os.environ.get("META_APP_SECRET", "")]
    if not any(secrets):
        sys.exit("Set IG_APP_SECRET or META_APP_SECRET")
    try:
        llm.api_key()
    except (KeyError, OSError):
        sys.exit("Set OPENROUTER_API_KEY or OPENROUTER_KEY_FILE")
    account = os.environ.get("IG_UNIFIED_ACCOUNT")
    graph = ig.Graph(token, account=account or "me", unified=bool(account))
    media = httpx.Client(timeout=15, trust_env=False, headers={"Accept-Encoding": "identity"})
    whisper = os.environ.get("WHISPER_MODEL")
    budget = Budget(int(os.environ.get("IG_SENDER_TURNS") or SENDER_TURNS),
                    int(os.environ.get("IG_SENDER_CHECKS") or SENDER_CHECKS),
                    float(os.environ.get("IG_DAILY_USD") or DAILY_USD))
    app = build(EmberReviewer(checker=Checker(timeout=45, retries=2)).warm(), api_key=api_key, verify_token=verify, secrets=secrets, graph=graph,
                media=media, budget=budget, login=InstagramLogin.configured(),
                whisper_model=Path(whisper) if whisper else None)
    import uvicorn

    # No access log: Meta's verification request carries the verify token in its query string.
    uvicorn.run(app, host=a.host, port=a.port, access_log=False)


if __name__ == "__main__":
    main()
