"""Replay the archived G4 run without loading Glimmer: python scripts/04_replay_g4.py"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from uyum.dataset import read_jsonl
from uyum.policy import replay


def main():
    run = ROOT / "runs/full/full"
    config = json.loads((run / "decision_config.json").read_text(encoding="utf-8"))["rules"]
    rules = json.loads((run / "results.json").read_text(encoding="utf-8"))["rules"]
    args = []
    for split in ("calib", "test"):
        args.append([r for r in read_jsonl(run / "dataset" / f"{split}.jsonl") if r["rule"] in rules])
        with np.load(run / f"lora_{split}.npz") as arrays:
            args.append(arrays["margin"])
    return replay(*args, config, [r for r in rules if r != "genel"])


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
