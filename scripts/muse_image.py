"""Generate or edit mockup images with Muse Image through OpenRouter (MET-11).

    OPENROUTER_API_KEY=... python scripts/muse_image.py p1_before "prompt..." --aspect 9:16 --n 2
    python scripts/muse_image.py p1_after "Add a 'Reklam' label..." --ref mockups/raw/p1_before_1.png

Images go to mockups/raw/<id>_<k>.<ext>; every image gets a row in mockups/manifest.csv.
"""

import argparse
import base64
import csv
import datetime
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "mockups"
MODEL = "meta/muse-image"
FIELDS = ["id", "file", "prompt", "ref", "aspect", "size", "model", "date", "cost_usd", "synthetic", "notes"]


def data_url(path):
    mime = mimetypes.guess_type(path)[0] or "image/png"
    return f"data:{mime};base64,{base64.b64encode(Path(path).read_bytes()).decode()}"


def generate(prompt, aspect=None, size=None, n=1, refs=(), fmt="png"):
    body = {"model": MODEL, "prompt": prompt, "n": n, "output_format": fmt, "response_format": "b64_json"}
    if aspect:
        body["aspect_ratio"] = aspect
    if size:
        body["size"] = size
    if refs:
        body["input_references"] = [{"type": "image_url", "image_url": {"url": data_url(r)}} for r in refs]
    request = urllib.request.Request(
        "https://openrouter.ai/api/v1/images",
        json.dumps(body).encode(),
        {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:2000]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("id", help="mockup id, e.g. p1_before")
    parser.add_argument("prompt")
    parser.add_argument("--aspect", help="e.g. 1:1, 4:5, 9:16")
    parser.add_argument("--size", help='e.g. "2K" or "2048x2048"')
    parser.add_argument("--n", type=int, default=1)
    parser.add_argument("--ref", action="append", default=[], help="reference image for editing (repeatable)")
    parser.add_argument("--format", choices=("png", "jpeg", "webp"), default="jpeg")
    parser.add_argument("--notes", default="")
    args = parser.parse_args()

    reply = generate(args.prompt, args.aspect, args.size, args.n, args.ref, args.format)
    raw = ROOT / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    manifest = ROOT / "manifest.csv"
    new = not manifest.exists()
    cost = (reply.get("usage") or {}).get("cost")
    with manifest.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, FIELDS)
        if new:
            writer.writeheader()
        for k, item in enumerate(reply["data"], 1):
            ext = (item.get("media_type") or "image/png").split("/")[-1].replace("jpeg", "jpg")
            out = raw / f"{args.id}_{k}.{ext}"
            while out.exists():
                k += 100
                out = raw / f"{args.id}_{k}.{ext}"
            out.write_bytes(base64.b64decode(item["b64_json"]))
            print(out)
            writer.writerow({
                "id": args.id, "file": out.relative_to(ROOT).as_posix(), "prompt": args.prompt,
                "ref": ";".join(args.ref), "aspect": args.aspect or "", "size": args.size or "",
                "model": MODEL, "date": datetime.date.today().isoformat(),
                "cost_usd": cost if k == 1 else "", "synthetic": 1, "notes": args.notes,
            })
    print("cost:", cost)


if __name__ == "__main__":
    main()
