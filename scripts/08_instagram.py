"""Set up and test the Instagram DM bot (MET-30). Steps are in docs/instagram-setup.md.

Reads settings from the environment or a `.env` file in the working directory (never commit it):

    IG_VERIFY_TOKEN   any string; type the same one in the App Dashboard webhook form
    IG_APP_SECRET     Instagram app secret (Instagram > API setup with Instagram login)
    META_APP_SECRET   Meta app secret (App settings > Basic). Either secret may sign webhooks
    IG_ACCESS_TOKEN   Instagram access token for the bot account

Commands:

    python scripts/08_instagram.py me                 # which account the token belongs to
    python scripts/08_instagram.py long-token SHORT   # exchange a short-lived token for a 60-day one
    python scripts/08_instagram.py subscribe          # turn on message webhooks for the account
    python scripts/08_instagram.py ice-breakers       # set the conversation starters
    python scripts/08_instagram.py send IGSID "text"  # send a test message
    python scripts/08_instagram.py serve --port 8080  # run the webhook in setup mode
    python scripts/08_instagram.py serve --checker-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from uyum import instagram as ig  # noqa: E402

log = logging.getLogger("instagram")

# No product name here: it is still open (MET-14).
WELCOME = ("Merhaba! Ben bir otomatik asistanım. Instagram gönderinizi veya taslağınızı (görsel ve "
           "açıklama metni) buraya gönderin, Reklam Kurulu kurallarına göre yayından önce kontrol edeyim.\n\n"
           "Bu bir ön kontroldür, hukuki görüş değildir.")
ICE_BREAKERS = [
    ("Gönderimi kontrol et", "START_CHECK"),
    ("Nasıl çalışıyor?", "HOW_IT_WORKS"),
    ("Hangi kuralları kontrol ediyorsun?", "WHICH_RULES"),
]


def load_env(path: str = ".env") -> None:
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def need(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        sys.exit(f"Set {name} (environment or .env)")
    return value


def describe(ev: ig.Event) -> str:
    """Setup-mode reply: what the webhook saw, so we can confirm the payload shape on a real DM."""
    lines = ["Kurulum modu. Aldığım içerik:"]
    if ev.text:
        lines.append(f"- metin ({len(ev.text)} karakter)")
    for a in ev.attachments:
        bits = [a.type]
        if a.title:
            bits.append(f"başlık {len(a.title)} karakter")
        if a.media_id:
            bits.append("medya kimliği var")
        if a.url:
            bits.append("bağlantı var")
        lines.append("- " + ", ".join(bits))
    if ev.postback:
        lines.append(f"- buton: {ev.postback}")
    if ev.is_unsupported:
        lines.append("- desteklenmeyen içerik")
    return "\n".join(lines)


def serve(args) -> None:
    import httpx
    import uvicorn

    secrets = [os.environ.get("IG_APP_SECRET", ""), os.environ.get("META_APP_SECRET", "")]
    token = os.environ.get("IG_ACCESS_TOKEN", "")
    graph = ig.Graph(token, account=args.unified_account or "me",
                     unified=args.unified_account is not None) if token else None
    checks = login = None
    if args.checker_url:
        from uyum.budget import DAILY_USD, SENDER_CHECKS, SENDER_TURNS, Budget
        from uyum.instagram_checks import InstagramChecks
        from uyum.rag import llm

        try:
            llm.api_key()
        except (KeyError, OSError):
            sys.exit("Set OPENROUTER_API_KEY or OPENROUTER_KEY_FILE: Muse Ember writes the replies.")

        if not token:
            sys.exit("Set IG_ACCESS_TOKEN to enable DM checks.")
        if args.whisper_model and not args.whisper_model.is_file():
            sys.exit("The file passed to --whisper-model does not exist.")
        key = os.environ.get("CHECKER_API_KEY") or os.environ.get("UYUM_API_KEY")
        checker = httpx.Client(base_url=args.checker_url.rstrip("/") + "/", timeout=90,
                               headers={"x-uyum-key": key} if key else {})
        media = httpx.Client(timeout=15, trust_env=False, headers={"Accept-Encoding": "identity"})
        budget = Budget(int(os.environ.get("IG_SENDER_TURNS") or SENDER_TURNS),
                        int(os.environ.get("IG_SENDER_CHECKS") or SENDER_CHECKS),
                        float(os.environ.get("IG_DAILY_USD") or DAILY_USD))
        from uyum.instagram_login import InstagramLogin
        login = InstagramLogin.configured()
        checks = InstagramChecks(checker, media, args.whisper_model, budget=budget, login=login)

    def on_event(ev: ig.Event) -> None:
        # Log the shape, never the person's text or media URLs.
        log.info("event kind=%s echo=%s self=%s text=%s attachments=%s postback=%s", ev.kind, ev.is_echo,
                 ev.is_self, bool(ev.text), [a.type for a in ev.attachments], ev.postback)
        if not graph or not ev.from_user or ev.is_self or not ev.sender:
            return
        try:
            if checks:
                checks.deliver(ev, graph)
            elif ev.postback in ("START_CHECK", "HOW_IT_WORKS", "WHICH_RULES"):
                graph.send_text(ev.sender, WELCOME)
            else:
                graph.send_text(ev.sender, describe(ev))
        except ig.GraphError as exc:
            log.error("Instagram send failed with HTTP %s", exc.status)
        except httpx.HTTPError:
            log.error("Instagram send request failed")

    log_dir = args.log_dir
    if not args.checker_url and log_dir is None:
        log_dir = "runs/ig_payloads"
    app = ig.make_webhook_app(need("IG_VERIFY_TOKEN"), secrets, on_event, log_dir=log_dir,
                              on_receive=checks.add if checks else None,
                              on_duplicate=(lambda ev: checks.deliver(ev, graph, duplicate=True)) if checks else None)
    if login:
        login.mount(app)
    if not token:
        log.warning("IG_ACCESS_TOKEN is not set: deliveries are logged, nothing is sent back")
    # Meta's verification challenge includes the verify token in the query string.
    try:
        uvicorn.run(app, host=args.host, port=args.port, access_log=False)
    finally:
        if checks:
            checks.checker.close()
            checks.media.close()
        if graph:
            graph.http.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # httpx logs full request URLs at INFO, including signed CDN query strings.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    load_env()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--unified-account", metavar="ID", help="Instagram account ID for Unified Login")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("me")
    lt = sub.add_parser("long-token")
    lt.add_argument("short_token")
    sub.add_parser("subscribe")
    sub.add_parser("ice-breakers")
    s = sub.add_parser("send")
    s.add_argument("igsid")
    s.add_argument("text")
    sv = sub.add_parser("serve")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8080)
    sv.add_argument("--log-dir", help="raw webhook deliveries; defaults to disabled when checking ads")
    sv.add_argument("--checker-url", help="base URL of the existing Glimmer Gate /check service")
    sv.add_argument("--whisper-model", type=Path, help="local multilingual whisper.cpp model for uploaded videos")
    args = p.parse_args()

    if args.cmd == "serve":
        return serve(args)
    if args.cmd == "long-token":
        out = ig.long_lived_token(args.short_token, need("IG_APP_SECRET"))
        print(f"IG_ACCESS_TOKEN={out['access_token']}\n# expires in {out.get('expires_in', 0) // 86400} days")
        return
    graph = ig.Graph(need("IG_ACCESS_TOKEN"), account=args.unified_account or "me",
                     unified=args.unified_account is not None)
    if args.cmd == "me":
        print(json.dumps(graph.me(), indent=2))
    elif args.cmd == "subscribe":
        print(json.dumps(graph.subscribe(), indent=2))
    elif args.cmd == "ice-breakers":
        print(json.dumps(graph.set_ice_breakers(ICE_BREAKERS), indent=2))
    elif args.cmd == "send":
        print(json.dumps(graph.send_text(args.igsid, args.text), indent=2))


if __name__ == "__main__":
    main()
