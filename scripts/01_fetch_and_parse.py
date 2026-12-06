"""Download the Board's bulletins and parse them into data/cases.jsonl.

    python scripts/01_fetch_and_parse.py            # meetings 343+
    python scripts/01_fetch_and_parse.py --no-fetch # re-parse what is on disk
"""

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uyum.bulletins import fetch_bulletins, parse_bulletin, pdf_to_text  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--min-meeting", type=int, default=343)
ap.add_argument("--no-fetch", action="store_true")
args = ap.parse_args()

pdf_dir = ROOT / "data/raw/bulletins"
txt_dir = ROOT / "data/raw/text"
if not args.no_fetch:
    fetch_bulletins(pdf_dir, args.min_meeting)

cases = []
for pdf in sorted(pdf_dir.glob("rk_*.pdf")):
    meeting = int(pdf.stem.split("_")[1])
    txt = txt_dir / f"{pdf.stem}.txt"
    if not txt.exists():
        pdf_to_text(pdf, txt)
    text = txt.read_text(encoding="utf-8")
    parsed = parse_bulletin(text, meeting)
    expected = text.count("Dosya No")
    print(f"meeting {meeting}: {len(parsed)}/{expected} files parsed")
    cases.extend(parsed)

out = ROOT / "data/cases.jsonl"
with out.open("w", encoding="utf-8") as f:
    for c in cases:
        f.write(json.dumps(c, ensure_ascii=False) + "\n")

print(f"\n{len(cases)} cases -> {out}")
print("labels:", dict(collections.Counter(c["label"] for c in cases)))
