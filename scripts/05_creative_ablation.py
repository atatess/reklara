"""Run frozen base vs an existing adapter without repeating Board training."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default="meta-models/Muse-Glimmer-30B")
    parser.add_argument("--image-tokens", type=int, choices=(512, 1024), default=1024)
    args = parser.parse_args()
    from peft import PeftModel
    from uyum.creative import compare_inputs, creative_dev
    from uyum.model import load
    from uyum.cache import file_digest

    rows = creative_dev(args.csv)
    if not (args.adapter / "adapter_config.json").is_file():
        parser.error("--adapter must be the extracted PEFT adapter directory")
    model, processor = load(args.model)
    processor.image_processor.max_image_tokens = args.image_tokens
    report = {"ids": [r["id"] for r in rows], "labels": [r["label"] for r in rows],
              "adapter": {f.name: file_digest(f) for f in args.adapter.glob("adapter*") if f.is_file()},
              "model": args.model, "image_tokens": args.image_tokens}
    report["base"] = compare_inputs(model, processor, rows)
    report["adapter_scores"] = compare_inputs(PeftModel.from_pretrained(model, args.adapter), processor, rows)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
