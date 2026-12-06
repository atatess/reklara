"""Fit language-side LoRA on labelled creatives using a chosen input recipe."""
import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from uyum.creative import ARMS, creative_rows, inputs_for

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New run directory")
    parser.add_argument("--arm", choices=ARMS, required=True)
    parser.add_argument("--adapter", type=Path, help="Initialize from this extracted G4 adapter")
    parser.add_argument("--model", default="meta-models/Muse-Glimmer-30B")
    parser.add_argument("--image-tokens", type=int, choices=(512, 1024), default=1024)
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--grad-accum", type=int, default=8)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    if args.output.exists() or args.epochs < 1 or args.grad_accum < 1:
        parser.error("Choose a new output directory and positive training settings")
    rows = creative_rows(args.csv)
    fit, dev = [inputs_for([r for r in rows if r["split"] == split], args.arm) for split in ("train", "dev")]
    for split, examples in (("train", fit), ("dev", dev)):
        if {r["label"] for r in examples} != {0, 1}:
            parser.error(f"{split} needs independently labelled positive and negative examples")

    import torch
    from peft import PeftModel
    from uyum import model as M
    from uyum.cache import file_digest
    from uyum.metrics import auroc

    torch.manual_seed(args.seed)
    model, processor = M.load(args.model)
    if not torch.cuda.is_available():
        model = model.float()
    processor.image_processor.max_image_tokens = args.image_tokens
    if args.adapter:
        model = PeftModel.from_pretrained(model, args.adapter, is_trainable=True)
    else:
        model = M.add_lora(model, r=16, alpha=16)
    if any(p.requires_grad for n, p in model.named_parameters() if "lora_" not in n or "vision" in n):
        raise ValueError("Expected only language-side adapter parameters to train")
    total_steps = len(fit) * args.epochs
    history = M.train_lora(model, processor, fit, epochs=args.epochs, batch_size=1, grad_accum=args.grad_accum,
                           lr=5e-5, warmup=min(10, math.ceil(total_steps / args.grad_accum / 10)),
                           seed=args.seed, max_length=6144, dev=dev, dev_batch_size=1,
                           eval_every=max(1, min(200, total_steps // 4)))
    margins = M.score(model, processor, dev, batch_size=1, max_length=6144)
    labels = [r["label"] for r in dev]
    report = {"model": args.model, "base_revision": getattr(model.config, "_commit_hash", None),
              "arm": args.arm, "image_tokens": args.image_tokens, "max_length": 6144, "seed": args.seed,
              "csv_sha256": file_digest(args.csv), "epochs": args.epochs, "grad_accum": args.grad_accum,
              "initial_adapter": {f.name: file_digest(f) for f in args.adapter.glob("adapter*") if f.is_file()}
                                 if args.adapter else None,
              "fit_ids": [r["id"] for r in fit], "dev_ids": [r["id"] for r in dev],
              "loss": history, "dev_labels": labels, "dev_margins": margins.tolist(),
              "dev_auroc": auroc(labels, margins)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        staged = Path(tmp) / "result"
        model.save_pretrained(staged / "adapter")
        (staged / "training.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
        staged.rename(args.output)
    print(f"Saved {args.output} (dev AUROC {report['dev_auroc']:.3f})")


if __name__ == "__main__":
    main()
