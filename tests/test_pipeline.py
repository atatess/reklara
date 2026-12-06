"""End-to-end check on a tiny random Glimmer checkpoint (CPU, about a minute).

It exercises the same code the Colab notebook runs on the 30B model: prompt
rendering, answer-token readout, batching, hidden-state features, LoRA training,
calibration and triage. It says nothing about accuracy.

    .venv/bin/python -m pytest tests -q
"""

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uyum import metrics  # noqa: E402
from uyum.bulletins import parse_articles, parse_bulletin, parse_outcome  # noqa: E402
from uyum.dataset import balanced_sample, load_team_ads, read_jsonl  # noqa: E402
from uyum.rules import RULES, base_article, rule_card, rule_label  # noqa: E402

TINY = "optimum-intel-internal-testing/tiny-random-muse-glimmer"


# ------------------------------------------------------------------ parsing

def test_article_parsing():
    d = ("Dolayısıyla inceleme konusu tanıtımın; - Ticari Reklam ve Haksız Ticari Uygulamalar "
         "Yönetmeliği’nin 6/1, 7/5-c, 22/1, 23/A-2-a, 23/A-4-ç ve 32/1 inci maddeleri, - 6502 sayılı "
         "Kanun’un 61 inci maddesi, hükümlerine aykırı olduğuna, Buna göre, reklam veren X hakkında, "
         "6502 sayılı Kanun’un 63 üncü ve 77/12 nci maddeleri uyarınca 550.059-TL (Beşyüz) idari para "
         "ve anılan reklamları durdurma cezaları verilmesine karar verilmiştir.")
    assert parse_articles(d) == ["6/1", "7/5-c", "22/1", "23/A-2-a", "23/A-4-ç", "32/1"]
    assert parse_outcome(d) == ("violation", ["stop", "fine"], 550059.0)
    assert [base_article(a) for a in ["23/A-2-a", "7/5-c", "14/1"]] == ["23/A", "7", "14"]
    case = {"label": "violation", "articles": parse_articles(d)}
    assert rule_label(case, "ortulu_reklam") == 1
    assert rule_label(case, "indirim_fiyat") == 0
    assert rule_label({"label": "clear", "articles": []}, "ortulu_reklam") == 0


@pytest.mark.parametrize("amount, expected", [
    ("550.059-TL (Beşyüzelli)", 550059.0),
    ("550,059 TL (Beşyüzellidokuz Türk Lirası)", 550059.0),   # meeting 349: ',' as thousands
    ("1.083,706-TL (Birmilyonseksenüçbinyediyüzaltı Türk lirası)", 1083706.0),  # meeting 369
    ("2.167,412- TL (İkimilyonyüzaltmışyedibindörtyüzoniki Türk lirası)", 2167412.0),  # 372
    ("863.580 TL - (Sekizyüzaltmışüçbinbeşyüzseksen Türk Lirası)", 863580.0),  # dash after TL
    ("86.358,50 TL", 86358.5),                                # real kuruş stays decimal
])
def test_fine_amount_formats(amount, expected):
    d = ("aykırı olduğuna, reklam veren X hakkında, 6502 sayılı Kanun’un 63 üncü ve 77/12 nci "
         f"maddeleri uyarınca {amount} idari para ve anılan reklamları durdurma cezaları verilmesine")
    assert parse_outcome(d)[2] == expected


def test_fine_amount_with_words_but_no_currency_before_the_brackets():
    # meetings 369-374: "1.083.706,00 (Birmilyon... Türk Lirası) idari para"
    d = ("aykırı olduğuna, reklam veren X hakkında, 6502 sayılı Kanun’un 63 üncü ve 77/12 nci "
         "maddeleri uyarınca 1.083.706,00 (Birmilyonseksenüçbinyediyüzaltı Türk Lirası) idari "
         "para ve anılan reklamları durdurma cezaları uygulanmasına karar verilmiştir.")
    assert parse_outcome(d) == ("violation", ["stop", "fine"], 1083706.0)


def test_fine_takes_the_last_amount_when_an_earlier_fine_is_recalled():
    # meeting 361: an earlier 550.059-TL fine is recalled, then 863.580-TL is imposed
    d = ("... Kurulun 13.08.2024 tarihli toplantısında 550.059-TL (Beşyüzellibinellidokuz Türk "
         "Lirası) idari para ve anılan reklamları durdurma cezaları verilmesine rağmen ... "
         "hükümlerine aykırı olduğuna, Buna göre, reklam veren X hakkında, 6502 sayılı Kanun’un "
         "63 üncü ve 77/12 nci maddeleri uyarınca 863.580-TL (Sekizyüzaltmışüçbinbeşyüzseksen "
         "Türk Lirası) idari para ve anılan reklamları durdurma cezaları uygulanmasına karar "
         "verilmiştir.")
    assert parse_outcome(d)[2] == 863580.0


def test_fine_ignores_other_amounts_near_the_word_fine():
    # meeting 368: a refund amount followed by "... nedeniyle idari para cezası uygulandığı"
    d = ("aykırı olduğuna, taahhüdünü sonlandırması nedeniyle 8.816,17 TL cayma bedeli "
         "yansıtıldığı, bu işlem nedeniyle idari para cezası uygulandığı belirtilmiştir.")
    assert parse_outcome(d)[2] is None


def test_citations_use_the_final_named_regulation():
    title = "Ticari Reklam ve Haksız Ticari Uygulamalar Yönetmeliği’nin "
    decision = (title + "13/1 inci maddesi görüşülmüş olup; Diğer Yönetmeliği’nin 22/1 maddesi, "
                + title + "7/1, 7/5- a ve 9/1 inci maddeleri, 6502 sayılı Kanun’un 61 inci maddesi")
    assert parse_articles(decision) == ["7/1", "7/5-a", "9/1"]
    assert parse_articles("Diğer Yönetmeliği’nin 23/1 inci maddesi") == []
    assert parse_articles(title + "7/1 ve Ek'in 22 nci maddesi") == ["7/1"]
    assert parse_articles(title + "genel hükümleri ve 6502 sayılı Kanun’un 61 inci maddesi") == []


def test_bulletin_roundtrip():
    txt = ROOT / "data/raw/text/rk_374.txt"
    if not txt.exists():
        pytest.skip("bulletins not downloaded")
    cases = parse_bulletin(txt.read_text(encoding="utf-8"), 374)
    assert len(cases) > 150
    assert cases[0]["meeting_date"] == "2026-10-08"
    assert {c["label"] for c in cases} <= {"violation", "clear", "unknown"}
    assert sum(c["label"] == "clear" for c in cases) > 10


def test_reviewed_board_citations():
    import csv

    pilot = ROOT / "data/ads/platform_tr_20261204"
    if not pilot.exists():
        pytest.skip("third-party ad screenshots are not in the public repo")
    with (pilot / "board_post_checks.csv").open(encoding="utf-8-sig", newline="") as f:
        expected = {r["board_case"]: r["advertising_regulation_articles"].split("|") for r in csv.DictReader(f)}
    matched = {c["case_id"]: parse_articles(c["decision"]) for c in read_jsonl(ROOT / "data/cases.jsonl")
               if c["case_id"] in expected}
    assert len(expected) == 16
    assert matched == expected


def test_rule_cards_have_official_text():
    for rule in RULES:
        card = rule_card(rule)
        assert "Madde" in card and len(card) < 4000


def test_team_ads_template_loads():
    rows = load_team_ads(ROOT / "data/ads/ads_example.csv")
    assert rows and all(r["label"] in (0, 1) for r in rows)
    assert any(r["image"] for r in rows)


# ------------------------------------------------------------------ metrics

def test_metrics_and_triage():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 4000)
    margin = (y * 2 - 1) * 1.5 + rng.normal(0, 1.5, 4000)
    assert 0.9 < metrics.auroc(y, margin) < 0.95
    assert metrics.auroc([0, 1], [0.5, 0.5]) == 0.5
    cal, test = slice(0, 2000), slice(2000, 4000)
    ab = metrics.fit_platt(margin[cal] * 7, y[cal])  # badly scaled margins
    p = metrics.apply_platt(margin * 7, ab)
    assert metrics.ece(y[test], p[test]) < 0.03
    th = metrics.triage_thresholds(p[cal], y[cal], miss_rate=0.05, hold_rate=0.10)
    r = metrics.report(y[test], p[test], th)
    assert r["violations_missed"] < 0.08 and r["compliant_held"] < 0.14
    assert 0 < r["sent_to_review"] < 0.6


# ---------------------------------------------------------------- the model

@pytest.fixture(scope="module")
def tiny():
    from uyum import model as M

    model, processor = M.load(TINY, device_map="cpu")
    return M, model.float(), processor


@pytest.fixture(scope="module")
def examples():
    ex = read_jsonl(ROOT / "data/dataset/train.jsonl")
    return balanced_sample([e for e in ex if e["rule"] in ("ortulu_reklam", "indirim_fiyat")], 12)


def test_prompt_ends_at_answer_position(tiny, examples):
    M, _, processor = tiny
    text = M.render(processor, examples[0])
    assert text.endswith("<|start|>assistant to=user<|message|>")
    assert "Reasoning strength: low" in text
    assert text.count("<|start|>system") == 1
    yes, no = M.answer_token_ids(processor)
    assert yes != no


def test_batched_scores_match_single(tiny, examples):
    M, model, processor = tiny
    one = np.concatenate([M.score(model, processor, [e], batch_size=1, progress=False) for e in examples[:4]])
    many, feats = M.score(model, processor, examples[:4], batch_size=4, layers=[-1, 1], progress=False)
    assert np.allclose(one, many, atol=1e-3), (one, many)
    assert feats[-1].shape[0] == 4 and feats[1].shape == feats[-1].shape


def test_selected_features_match_full_hidden_states(tiny):
    import torch

    M, model, _ = tiny
    enc = {"input_ids": torch.tensor([[5, 6, 7], [8, 9, 10]])}
    layers = [0, 1, -2, -1]
    with torch.inference_mode():
        ref = model(**enc, output_hidden_states=True, logits_to_keep=1, use_cache=False)
        out, selected = M._score_forward(model, enc, layers)
    assert out.hidden_states is None
    for layer in layers:
        torch.testing.assert_close(selected[layer], ref.hidden_states[layer][:, -1, :])


def test_image_example_scores(tiny, tmp_path):
    from PIL import Image

    M, model, processor = tiny
    img = tmp_path / "ad.png"
    Image.new("RGB", (224, 168), (200, 30, 30)).save(img)
    ex = {"rule": "ortulu_reklam", "medium": "Instagram", "ad_text": "Bu kremi çok sevdim!", "image": str(img)}
    text_only = dict(ex, image=None)
    m = M.score(model, processor, [ex, text_only], batch_size=2, progress=False)
    assert np.isfinite(m).all()
    assert "<|patch|>" not in M.render(processor, text_only)


def test_lora_learns_the_answer_token(tiny, examples):
    M, model, processor = tiny
    before = M.score(model, processor, examples, batch_size=4, progress=False)
    peft_model = M.add_lora(model, r=8, alpha=16)
    trainable = [n for n, p in peft_model.named_parameters() if p.requires_grad]
    assert trainable and all("lora_" in n for n in trainable)
    assert not any("vision" in n for n in trainable)
    offsets = {r: (1.0, 0.1) for r in {e["rule"] for e in examples}}
    hist = M.train_lora(peft_model, processor, examples, epochs=12, batch_size=4, grad_accum=1,
                        lr=2e-2, warmup=2, log_every=12, offsets=offsets, dev=examples, eval_every=9)
    after = M.score(peft_model, processor, examples, batch_size=4, progress=False)
    y = np.array([e["label"] for e in examples])
    assert np.mean(hist[-3:]) < np.mean(hist[:3])
    assert metrics.auroc(y, after) > max(0.9, metrics.auroc(y, before))
    assert np.std(after) > 1e-3  # margins must not collapse to a constant


def test_probe_on_features(tiny, examples):
    M, model, processor = tiny
    _, feats = M.score(model, processor, examples, batch_size=4, layers=[-1], progress=False)
    y = [e["label"] for e in examples]
    clf = M.fit_probe(feats[-1], y)
    assert M.probe_margin(clf, feats[-1]).shape == (len(examples),)

def test_image_backward_with_frozen_vision(tiny):
    import torch

    M, base, processor = tiny
    # Fresh tiny weights avoid reusing adapters attached by the text training test.
    model = M.add_lora(type(base)(base.config).float(), r=4, alpha=4)
    row = {"rule": "sunum", "image": str(ROOT / "data/ads/images/example_001.png"), "ad_text": "Pilot"}
    model.zero_grad()
    enc = M._encode(processor, [row], "low", 6144, next(model.parameters()).device)
    scores = model(**enc, logits_to_keep=1, use_cache=False).logits[0, -1]
    yes, no = M.answer_token_ids(processor)
    torch.nn.functional.softplus(scores[no] - scores[yes]).backward()
    assert any(p.grad is not None and p.grad.abs().sum() > 0 for n, p in model.named_parameters() if "lora_" in n)
    assert all(p.grad is None for n, p in model.named_parameters() if "vision" in n)
