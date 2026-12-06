"""Check the thinking-verdict reader on scripted token streams and on the tiny checkpoint.

    HF_HOME=.hf_cache HF_HUB_OFFLINE=1 python scripts/bench/selftest.py
"""
import sys
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/bench/lib"), str(ROOT)]
import benchlib as B
from uyum import model as M

model, processor = M.load("optimum-intel-internal-testing/tiny-random-muse-glimmer", device_map="cpu")
model = model.float()
tok = processor.tokenizer
yes, no = M.answer_token_ids(processor)
ids = lambda s: tok.encode(s, add_special_tokens=False)
V = len(tok)


def play(script, cap=50, prompt=(1, 2, 3)):
    """Feed the reader a model that wants to emit `script`; return the row state and what was emitted."""
    reader = B.VerdictReader(tok, yes, no, len(prompt), cap)
    seq, want = list(prompt), list(script)
    for step in range(cap + 20):
        scores = torch.zeros(1, V)
        nxt = want[step] if step < len(want) else ids(" ve")[0]
        scores[0, nxt] = 5.0
        scores[0, yes] += 2.0      # known margins: 7 when the model wants EVET, -3 when it wants HAYIR
        scores = reader(torch.tensor([seq]), scores)
        token = int(scores[0].argmax())
        seq.append(token)
        if token == reader.end:
            break
    return reader.rows[0], seq[len(prompt):]


# 1. reasoning, then the model's own answer header
row, out = play(ids(" to=self<|message|>Kural 23/A to=user ibaresi yok<|eom|><|start|>assistant to=user<|message|>") + ids("EVET"))
assert row["state"] == "done" and not row["cap_hit"] and abs(row["margin"] - 7.0) < 1e-5, row
assert tok.decode([row["first"]]) == "EV" and out[-1] == tok.eos_token_id, (row, out[-3:])
# 2. no reasoning at all
row, out = play(ids(" to=user<|message|>") + ids("HAYIR"))
assert row["state"] == "done" and row["think_tokens"] == 3 and tok.decode([row["first"]]) == "H" and abs(row["margin"] + 3.0) < 1e-5, row
# 3. reasoning that never ends: header forced at the cap
row, out = play(ids(" to=self<|message|>") + ids(" uzun") * 200, cap=20)
assert row["cap_hit"] and row["state"] == "done" and row["margin"] is not None, row
assert tok.decode(out).count("to=user<|message|>") == 1, tok.decode(out)
# 4. the model stops inside the reasoning
row, out = play(ids(" to=self<|message|>dusunce<|eot|>"))
assert row["early_end"] and row["state"] == "done", row
# 5. "to=user" inside the reasoning text must not trigger the readout
row, out = play(ids(" to=self<|message|>cevap to=user<|message|>"))
assert row["state"] != "done" or row["cap_hit"], row

# 6. real generate() on the tiny random model, batch of 3, cap 12
rows = [{"rule": "indirim_fiyat", "ad_text": "Tüm ürünlerde %50 indirim!" * n, "medium": "Instagram", "label": 1} for n in (1, 3, 5)]
res = B.think(model, processor, rows, cap=12, batch_size=3, label="tiny")
assert all(r["margin"] is not None and r["first"] is not None for r in res), res
plain = B.score(model, processor, rows, batch_size=3)[0]
print([round(r["margin"], 3) for r in res], plain, [r["think_tokens"] for r in res], [r["cap_hit"] for r in res])
print(repr(res[0]["text"][-80:]))
t = B.time_think(model, processor, [rows[:2], rows[1:]], warm=1, cap=8)
print(B.summarize_timing(t))
print("selftest ok")
