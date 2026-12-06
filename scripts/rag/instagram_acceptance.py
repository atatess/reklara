"""Paid, synthetic Instagram acceptance replay. Use only a made-up MP4 and a configured OpenRouter key.

    python scripts/rag/instagram_acceptance.py synthetic.mp4

Sends a signed webhook to the in-process app. Only the inbound CDN and outbound Instagram Send API
are local stand-ins. Emits the seller-visible bubbles, usage and attributed evidence for inspection.
"""
import argparse
import hashlib
import hmac
import json
import sys
import time
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from uyum.app.server import build
from uyum.budget import Budget
from uyum.instagram_media import Inspector
from uyum.rag.checker import Checker
from uyum.rag.reviewer import EmberReviewer


class Capture:
    def __init__(self):
        self.bubbles = []
        self.actions = []

    def typing(self, sender, on):
        self.actions.append(on)

    def send_text(self, sender, text, buttons):
        self.bubbles.append(text)


class CaptureInspector(Inspector):
    def read(self, *args):
        self.record, parts, cost = super().read(*args)
        return self.record, parts, cost


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthetic_reel", type=Path)
    args = parser.parse_args()
    clip = args.synthetic_reel.read_bytes()
    graph, budget, inspector = Capture(), Budget(), CaptureInspector()
    media = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=clip)))
    reviewer = EmberReviewer(Checker(timeout=45, retries=2)).warm()
    app = build(reviewer, api_key="local-check", verify_token="local-verify", secrets=["synthetic"],
                graph=graph, media=media, quiet=0, inspector=inspector, budget=budget)
    delivery = {"object": "instagram", "entry": [{"messaging": [
        {"sender": {"id": "synthetic-seller"}, "recipient": {"id": "local-bot"}, "timestamp": 1,
         "message": {"mid": "synthetic-reel", "text": "Kampanya koşullarını nasıl daha anlaşılır yazabilirim?",
                     "attachments": [{"type": "ig_reel", "payload": {"reel_video_id": "1", "title": "Kupa günleri",
                                      "url": "https://lookaside.fbsbx.com/synthetic"}}]}}]}]}
    body = json.dumps(delivery).encode()
    signature = "sha256=" + hmac.new(b"synthetic", body, hashlib.sha256).hexdigest()
    start = time.monotonic()
    with TestClient(app) as client:
        client.post("/webhook", content=body, headers={"x-hub-signature-256": signature}).raise_for_status()
    print(json.dumps(dict(seconds=round(time.monotonic()-start, 2), cost_usd=budget.spent,
                          record=inspector.record, bubbles=graph.bubbles, typing=graph.actions), ensure_ascii=False,
                     indent=2))
    if graph.actions != [True, False] or not graph.bubbles or "Bu bir öneri" not in graph.bubbles[0]:
        raise SystemExit("Signed replay did not deliver a verdict")


if __name__ == "__main__":
    main()
