"""Glimmer as a decision model: one forward pass, no generated reasoning.

The prompt ends at `<|start|>assistant to=user<|message|>`, so the next token is
the answer itself. We read the logits of EVET and HAYIR at that position:

    margin = logit(EVET) - logit(HAYIR)        P(violation) = sigmoid(a*margin + b)

Three ways to get a margin, all sharing this file:
  1. zero-shot  : frozen Glimmer, `score`
  2. probe      : logistic regression on a hidden layer, `score(..., layers=[...])`
  3. LoRA       : `train_lora` teaches the answer token, then `score` again
"""

from __future__ import annotations

import math
import random
import time
from contextlib import ExitStack

import torch

from .prompt import NO, YES, messages

ANSWER_PREFIX = " to=user<|message|>"  # skip the reasoning channel, answer directly
LORA_TARGETS = r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)"


def load(model_id: str = "meta-models/Muse-Glimmer-30B", four_bit: bool = False, device_map="auto"):
    """BF16 needs ~60 GB of VRAM. four_bit=True (~21 GB) uses Unsloth's bnb build."""
    from transformers import AutoModelForImageTextToText, AutoProcessor

    kwargs = {"device_map": device_map}
    if four_bit:
        if model_id == "meta-models/Muse-Glimmer-30B":
            model_id = "unsloth/Muse-Glimmer-30B-unsloth-bnb-4bit"
    else:
        kwargs["dtype"] = torch.bfloat16
    processor = AutoProcessor.from_pretrained(model_id)
    model = AutoModelForImageTextToText.from_pretrained(model_id, **kwargs)
    model.eval()
    tok = processor.tokenizer
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token
    tok.padding_side = "left"  # keeps the answer position last in every row
    return model, processor


def render(processor, example: dict, reasoning: str = "low") -> str:
    text = processor.apply_chat_template(
        messages(example), add_generation_prompt=True, tokenize=False,
        reasoning_strength=reasoning,
    )
    return text + ANSWER_PREFIX


def answer_token_ids(processor) -> tuple[int, int]:
    """First token of each answer word. They must differ for the readout to work."""
    tok = processor.tokenizer
    yes = tok.encode(YES, add_special_tokens=False)[0]
    no = tok.encode(NO, add_special_tokens=False)[0]
    if yes == no:
        raise ValueError(f"{YES!r} and {NO!r} start with the same token; change the answer words")
    return yes, no


def _load_image(path):
    from PIL import Image

    return Image.open(path).convert("RGB")


def _encode(processor, batch: list[dict], reasoning: str, max_length: int | None, device):
    texts = [render(processor, e, reasoning) for e in batch]
    kwargs = dict(text=texts, add_special_tokens=False, return_tensors="pt", padding=True)
    if any(e.get("image") for e in batch):
        kwargs["images"] = [[_load_image(e["image"])] if e.get("image") else [] for e in batch]
    enc = processor(**kwargs)
    if max_length and enc["input_ids"].shape[1] > max_length:
        raise ValueError(
            f"prompt is {enc['input_ids'].shape[1]} tokens, over max_length={max_length}; "
            "shorten AD_CHAR_LIMIT / CARD_CHAR_LIMIT or raise max_length"
        )
    return enc.to(device)


def _device(model):
    return next(model.parameters()).device


def _score_forward(model, enc, layers):
    """Capture the same positions as HF hidden_states without retaining full sequences."""
    kwargs = dict(logits_to_keep=1, use_cache=False)
    if not layers:
        return model(**enc, output_hidden_states=False, **kwargs), {}
    base = model.get_base_model() if hasattr(model, "get_base_model") else model
    decoder = getattr(getattr(base, "model", None), "language_model", None)
    if getattr(base.config, "model_type", None) != "muse_glimmer" or decoder is None:
        out = model(**enc, output_hidden_states=True, **kwargs)
        return out, {i: out.hidden_states[i][:, -1, :] for i in layers}

    captured = {}
    blocks = decoder.layers

    def capture(key, value):
        captured[key] = value[:, -1, :].clone()

    with ExitStack() as hooks:
        for key in dict.fromkeys(layers):
            index = range(len(blocks) + 1)[key]
            if index == len(blocks):
                handle = decoder.norm.register_forward_hook(
                    lambda module, args, result, k=key: capture(k, result))
            else:
                handle = blocks[index].register_forward_pre_hook(
                    lambda module, args, k=key: capture(k, args[0]))
            hooks.callback(handle.remove)
        out = model(**enc, output_hidden_states=False, **kwargs)
    return out, captured


@torch.inference_mode()
def score(model, processor, examples: list[dict], batch_size: int = 4, layers: list[int] | None = None,
          reasoning: str = "low", max_length: int | None = None, progress: bool = True):
    """-> margins (N,), and {layer: (N, hidden)} features if `layers` is given.

    `layers` index `hidden_states`: 0 is the embedding output, -1 the last block.
    """
    model.eval()
    yes, no = answer_token_ids(processor)
    order = sorted(range(len(examples)), key=lambda i: len(examples[i].get("ad_text") or ""))
    margins = torch.empty(len(examples))
    feats = {layer: [None] * len(examples) for layer in (layers or [])}
    t0 = time.time()
    for start in range(0, len(order), batch_size):
        idx = order[start: start + batch_size]
        enc = _encode(processor, [examples[i] for i in idx], reasoning, max_length, _device(model))
        out, selected = _score_forward(model, enc, layers)
        last = out.logits[:, -1, :].float()
        m = (last[:, yes] - last[:, no]).cpu()
        selected = {layer: vectors.float().cpu() for layer, vectors in selected.items()}
        for j, i in enumerate(idx):
            margins[i] = m[j]
            for layer in feats:
                feats[layer][i] = selected[layer][j]
        done = start + len(idx)
        if progress and (done == len(order) or (start // batch_size) % 25 == 0):
            rate = done / max(time.time() - t0, 1e-6)
            print(f"  scored {done}/{len(order)}  {rate:.1f} ex/s  eta {(len(order) - done) / rate / 60:.1f} min", flush=True)
    feats = {layer: torch.stack(v).numpy() for layer, v in feats.items()}
    return (margins.numpy(), feats) if layers else margins.numpy()


def add_lora(model, r: int = 16, alpha: int = 16, dropout: float = 0.0):
    """LoRA on the language model's attention and MLP projections; vision stays frozen."""
    from peft import LoraConfig, get_peft_model

    if getattr(model, "is_quantized", False):  # 4-bit fallback path
        from peft import prepare_model_for_kbit_training

        model = prepare_model_for_kbit_training(model)
    cfg = LoraConfig(r=r, lora_alpha=alpha, lora_dropout=dropout, bias="none", target_modules=LORA_TARGETS)
    peft_model = get_peft_model(model, cfg)
    peft_model.print_trainable_parameters()
    return peft_model


def train_lora(model, processor, train: list[dict], epochs: float = 1.0, batch_size: int = 2,
               grad_accum: int = 8, lr: float = 1e-4, warmup: int = 10, seed: int = 0,
               reasoning: str = "low", max_length: int | None = None, log_every: int = 10,
               eval_fn=None, eval_every: int = 0, offsets: dict | None = None,
               dev: list[dict] | None = None, dev_batch_size: int | None = None):
    """Two-way cross-entropy between the EVET and HAYIR logits at the answer position.

    Only the margin between the two answer tokens is trained. A full-vocabulary loss
    does not work here: Glimmer soft-caps its logits at +/-20, so it drives both answer
    tokens to the cap, the margin collapses to zero and the loss sticks at ln 2.

    Pass `train` already class-balanced (see dataset.balanced_sample).

    offsets: {rule: (a, b)} Platt fit of the zero-shot margins. The loss is then taken on
        a * margin + b, so training starts calibrated and the first updates work on
        telling ads apart instead of on removing the model's answer bias.
    dev: held-out examples scored every `eval_every` steps. The LoRA weights with the best
        dev AUROC are restored at the end, so a run that degrades cannot end up worse
        than its best point.
    """
    from .metrics import auroc
    yes, no = answer_token_ids(processor)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    rng = random.Random(seed)
    steps_per_epoch = math.ceil(len(train) / batch_size)
    total = max(1, int(steps_per_epoch * epochs))
    total_updates = max(1, math.ceil(total / grad_accum))

    def lr_at(update: int) -> float:
        if update < warmup:
            return lr * (update + 1) / warmup
        return lr * max(0.0, 1 - (update - warmup) / max(1, total_updates - warmup))

    if hasattr(model, "gradient_checkpointing_enable"):
        model.gradient_checkpointing_enable()
    model.train()
    history, hits, step, update, t0 = [], [], 0, 0, time.time()
    best = {"auroc": -1.0, "step": 0, "state": None}
    dev_y = [e["label"] for e in dev] if dev else None

    def check_dev(at: int) -> None:
        m = score(model, processor, dev, batch_size=dev_batch_size or batch_size * 2,
                  reasoning=reasoning, max_length=max_length, progress=False)
        a = auroc(dev_y, m)
        print(f"  dev AUROC at step {at}: {a:.3f}  (margin std {m.std():.2f})", flush=True)
        if a > best["auroc"]:
            best.update(auroc=a, step=at,
                        state={k: v.detach().cpu().clone() for k, v in model.named_parameters() if v.requires_grad})

    if dev:
        check_dev(0)
        model.train()
    pool: list[dict] = []
    opt.zero_grad(set_to_none=True)
    while step < total:
        if len(pool) < batch_size:
            fresh = train[:]
            rng.shuffle(fresh)
            pool.extend(fresh)
        batch, pool = pool[:batch_size], pool[batch_size:]
        enc = _encode(processor, batch, reasoning, max_length, _device(model))
        out = model(**enc, logits_to_keep=1, use_cache=False)
        logits = out.logits[:, -1, :].float()
        target = torch.tensor([0 if e["label"] == 1 else 1 for e in batch], device=logits.device)
        margin = logits[:, yes] - logits[:, no]
        if offsets:
            a = torch.tensor([offsets[e["rule"]][0] for e in batch], device=logits.device)
            b = torch.tensor([offsets[e["rule"]][1] for e in batch], device=logits.device)
            margin = a * margin + b
        y = 1.0 - target.float()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(margin, y)
        hits.append(((margin > 0).float() == y).float().mean().item())
        accumulation_size = min(grad_accum, total - (step // grad_accum) * grad_accum)
        (loss / accumulation_size).backward()
        step += 1
        history.append(loss.item())
        if step % grad_accum == 0 or step == total:
            for g in opt.param_groups:
                g["lr"] = lr_at(update)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            opt.zero_grad(set_to_none=True)
            update += 1
        if step % log_every == 0 or step == total:
            recent = sum(history[-log_every:]) / len(history[-log_every:])
            rate = step / (time.time() - t0)
            acc = sum(hits[-log_every:]) / len(hits[-log_every:])
            print(f"  step {step}/{total}  loss {recent:.4f}  acc {acc:.2f}  {rate * batch_size:.2f} ex/s  "
                  f"eta {(total - step) / rate / 60:.1f} min", flush=True)
        if eval_every and step % eval_every == 0:
            if dev:
                check_dev(step)
            if eval_fn and step < total:
                eval_fn(step)
            model.train()
    if dev and best["state"] is not None:
        if total % eval_every:
            check_dev(total)
        model.load_state_dict(best["state"], strict=False)
        print(f"  restored LoRA weights from step {best['step']} (dev AUROC {best['auroc']:.3f})", flush=True)
    model.eval()
    return history


def fit_probe(features, labels, C: float = 0.1):
    """Logistic-regression decision head on one layer's last-position features."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    clf = make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=2000, class_weight="balanced"))
    clf.fit(features, labels)
    return clf


def probe_margin(clf, features):
    return clf.decision_function(features)
