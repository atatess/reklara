"""Prompt-only baseline: ask any OpenAI-compatible Glimmer endpoint for a verdict.

The model reports its own probability, so it is not calibrated. The calibrated
path is uyum.serve (two-token scoring + Platt scaling per rule).

    python -m uyum.client "Yaz indirimi! %70'e varan fırsatlar" --image ad.jpg
"""

import argparse
import base64
import json
import mimetypes
import os
import sys
import urllib.request

PROMPT = """You review Turkish advertisements before publication, applying the rules
enforced by the Advertising Board (Reklam Kurulu). Reply with one JSON object only:
{"violation_probability": <0..1>, "rule": <string or null>,
 "reasons": [<string, in Turkish>], "compliant_caption": <string, in Turkish>}"""

# Placeholder thresholds until we calibrate on Board decisions.
PASS_BELOW = 0.2
FAIL_ABOVE = 0.8


def route(probability):
    if probability < PASS_BELOW:
        return "pass"
    if probability > FAIL_ABOVE:
        return "fail"
    return "lawyer"


def parse_verdict(text):
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"no JSON object in model reply: {text!r}")
    verdict = json.loads(text[start : end + 1])
    probability = float(verdict["violation_probability"])
    if not 0 <= probability <= 1:
        raise ValueError(f"probability out of range: {probability}")
    return {**verdict, "violation_probability": probability, "route": route(probability)}


def build_content(caption, image_path=None):
    content = [{"type": "text", "text": f"Caption: {caption}"}]
    if image_path:
        mime = mimetypes.guess_type(image_path)[0] or "image/jpeg"
        with open(image_path, "rb") as f:
            data = base64.b64encode(f.read()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}})
    return content


def check(caption, image_path=None):
    base_url = os.environ["GLIMMER_BASE_URL"].rstrip("/")
    body = {
        "model": os.environ["GLIMMER_MODEL"],
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": build_content(caption, image_path)},
        ],
        "temperature": 0,
    }
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("GLIMMER_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(f"{base_url}/chat/completions", json.dumps(body).encode(), headers)
    with urllib.request.urlopen(request, timeout=120) as response:
        reply = json.load(response)
    return parse_verdict(reply["choices"][0]["message"]["content"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("caption")
    parser.add_argument("--image")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(check(args.caption, args.image), ensure_ascii=False, indent=2))
