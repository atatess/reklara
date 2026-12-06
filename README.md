<div align="center">

# Reklara

**Check your ad before the Advertising Board does.**

Reklara checks a small seller's Instagram ad against the rules the Turkish Advertising Board (Reklam Kurulu) enforces, before the ad goes live. It names the rule and the article, asks the one question that would settle a doubtful case, and writes a corrected caption that has been checked again.

**Case: A4: Martech & AI Tools** · Team **Softmax & Chill** · Meta × YTU Startup House Student Hackathon 2026

[**Live app: reklara.com**](https://reklara.com) · [Pitch deck (PPTX)](docs/pitch/Reklara-Sunum-v4.pptx) · [DM demo film](docs/media/Reklara-film-dm-sound.mp4) · [Model Usage](#model-usage)

![Reklara](web/og.png)

</div>

---

## The problem

Turkey's Advertising Board fines advertisers for hidden ads, misleading discounts, unproven health claims and more, and it publishes hundreds of decisions at every meeting. Large brands have lawyers. A small seller on Instagram writes "%70 indirim!" or "doktor önerisi" in a caption and finds out it was illegal when the fine arrives.

The rules are public, but they are spread across a regulation, Law 6502, Board guidelines and years of decisions. No seller reads all that before posting a reel.

## What Reklara does

The seller shares their Instagram post with our business account in a DM, or pastes a draft photo and caption into the web app. For each rule that applies, Reklara answers with one of three bands:

| Band | Meaning |
| --- | --- |
| 🟢 **No finding** (Belirgin bir sorun bulunmadı) | Nothing in the ad points to a breach of this rule |
| 🟡 **Check this** (Kontrol edilmeli) | Possible problem. Reklara asks for the one fact that settles it: the old price, a paid partnership, proof of a claim |
| 🔴 **Fix** (Düzeltilmeli) | Likely breach. Reklara names the rule and the article, cites the closest Board decisions and proposes a corrected caption, which it checks again |

Discount ads also go through the Article 14 checks in code: the pre-discount price, the lowest price in the previous 10 days, dates and stock.

Every answer is a suggestion (*öneri*), not a legal decision.

### Before and after

| Before: the seller's draft | After: Reklara's fix |
| --- | --- |
| ![before](mockups/final/p1_before.jpg) | ![after](mockups/final/p1_after.jpg) |

These concept visuals were made with Muse Image ([docs/mockups.md](docs/mockups.md)).

### Two channels, one checker

- **Instagram DM.** Share a post with `@reklara.demo`, and the reply arrives in the same thread. If a rule needs a fact, Reklara asks for it, and your answer goes into the next check. Until Meta's app review is done, only accounts on the app's tester list get replies.
- **Web app at [reklara.com](https://reklara.com).** A chat-first dashboard with the conversation on one side and the "file" (rules, articles, precedents, the fix) on the other. Results get a shareable link.

---

## Model Usage

Reklara uses three Meta Muse models. Each one has a separate job.

| Model | Role in the product | How |
| --- | --- | --- |
| **Muse Ember** (hosted, via OpenRouter) | **Live verdicts.** It decides each rule for each ad in the DM and the web app. | The whole regulation, Law 6502 articles 61 to 63 and five Board guidelines sit in a cached system prompt (`uyum/rag/law.py`). Ember returns **structured JSON** with a verdict, a probability and a one-line reason for each rule. The probability is **calibrated per rule** on held-out Board decisions (isotonic fit, `uyum/rag/confidence.py`) and mapped to the three bands. A second call writes the explanation and may cite only the precedents it was given (`uyum/rag/reviewer.py`). |
| **Muse Glimmer 30B → Glimmer Gate** (our fine-tune) | **Research track:** a calibrated classifier for each rule | LoRA-tuned on 4,507 Board decisions. For each (ad, rule card) pair, it reads the two answer tokens (EVET or HAYIR) in **one forward pass**. Platt scaling per rule turns the logit margin into P(violation), and thresholds route the ad to publish, fix or escalate (`uyum/model.py`, `uyum/pipeline.py`). Paused since 5 December in favour of Ember for the live product. Results are below. |
| **Muse Image** | **Concept visuals** | The before and after mockups of seller ads and their fixes ([docs/mockups.md](docs/mockups.md), `mockups/final/`). |

**Retrieval (RAG).** Ember extracted a generic *fact pattern* from each of the 2,532 training decisions. A local hybrid search index over those patterns (`uyum/rag/search.py`) supplies the closest Board decisions. We use retrieval **to cite, not to decide**. On test meetings it did not improve the verdict, but it gave precise citations: 68 of 86 cited decisions on calibration violations were judged to be the same issue, and none was invented ([docs/rag.md](docs/rag.md)).

**Code where a model is not needed.** These steps run without a model: routing (which rules apply to an ad, `uyum/routing.py`), the Article 14 discount arithmetic (`uyum/discount.py`) and the fix templates (`uyum/fixtext.py`). Every fix goes through the checker again before the seller sees it.

The whole retrieval build cost about **$4.30** in model calls.

---

## Architecture

```mermaid
flowchart LR
  subgraph Channels
    IG[Instagram DM<br/>webhook]
    WEB[Web app<br/>reklara.com]
  end
  IG --> AD[Channel adapter<br/>uyum/channels]
  WEB --> AD
  AD --> R[Routing<br/>which rules apply]
  R --> E[Muse Ember<br/>law in cached prompt<br/>JSON verdict per rule]
  R --> D[Article 14<br/>discount checks]
  E --> C[Per-rule calibration<br/>to a band]
  C --> ASK[Check this:<br/>ask the deciding question]
  C --> FIX[Fix: corrected caption,<br/>checked again]
  C --> P[Precedents from the<br/>Board fact-pattern index]
  ASK --> AD
  FIX --> REPLY[Turkish reply<br/>in the DM or on the web]
  P --> REPLY
  D --> REPLY
```

Everything runs in **one Python process** (FastAPI, `python -m uyum.app`) behind Caddy on a small VPS. It serves the Instagram webhook, the web pages and their API, and the `/check` endpoint ([docs/backend.md](docs/backend.md)). The web app is plain HTML, CSS and JS with no build step (`web/`, [docs/web.md](docs/web.md)).

---

## Results

All numbers measure **agreement with the Board's findings** on the Board's own decisions. They are not accuracy on real seller posts, because the decision texts already contain the Board's findings. A human-reviewed pilot on independently labelled ads is the next step.

**Glimmer Gate** on 621 test decisions from Board meetings 370 to 374 (June to October 2026, after Glimmer's knowledge cutoff). The scores are AUROC:

| Rule family | Zero-shot | Linear probe | **LoRA** |
| --- | ---: | ---: | ---: |
| Undisclosed advertising | 0.941 | 0.989 | **0.975** |
| Discounts and pricing | 0.930 | 0.944 | **0.960** |
| General | 0.709 | 0.812 | **0.857** |
| Substantiation | 0.583 | 0.778 | **0.837** |
| Presentation | 0.620 | 0.778 | **0.836** |

Thresholds were chosen on the calibration split only (meetings 365 to 369), then evaluated on test. The hosted-model benchmark behind the switch to Ember is in [docs/model-benchmark.md](docs/model-benchmark.md). The Ember reviewer and its bands are described in [docs/reviewer.md](docs/reviewer.md).

---

## How to run

Requires Python 3.12. [uv](https://github.com/astral-sh/uv) is recommended.

```bash
git clone https://github.com/atatess/reklara.git && cd reklara
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -e ".[serve,dev]"
```

**1. Web app, no key needed.** This gives the pages plus the Article 14 discount checks:

```bash
python scripts/web_dev.py            # http://localhost:8765
```

**2. Web app with live Muse Ember verdicts.** This needs an OpenRouter key:

```bash
echo "sk-or-..." > ~/.openrouter_key
OPENROUTER_KEY_FILE=~/.openrouter_key python scripts/web_dev.py --ember
```

**3. The raw check API:**

```bash
OPENROUTER_KEY_FILE=~/.openrouter_key UYUM_KEY=choose-a-secret \
  python scripts/rag/serve_ember.py --port 8000
curl -s localhost:8000/check -H "x-uyum-key: choose-a-secret" -H "content-type: application/json" \
  -d '{"caption": "Yaz indirimi! Tüm ürünlerde %70 indirim, doktorlar öneriyor"}'
```

**4. The full service** (webhook, web app and `/check` in one process): `python -m uyum.app`. Instagram setup is in [docs/instagram-setup.md](docs/instagram-setup.md), and deployment is in [docs/backend.md](docs/backend.md).

**5. Train and evaluate Glimmer Gate** on a Colab G4 GPU: run `python scripts/03_make_notebook.py`, then open `notebooks/uyum_g4.ipynb` and run all cells. The steps are in [docs/status.md](docs/status.md).

**Tests** run the full pipeline on a tiny random Glimmer checkpoint on CPU:

```bash
HF_HOME=.hf_cache python -m pytest
```

---

## Repo layout

```
uyum/              the package (code name "uyum")
  app/               one FastAPI process: Instagram webhook, web app, /check
  channels/          one input shape and a Turkish reply for every channel (DM, web)
  rag/               Ember reviewer: law block, calibration, bands, question, fix, precedents
  rules.py           rule families and rule cards (quoting the regulation)
  routing.py         which rules apply to an ad (no model)
  discount.py        Article 14 discount checks (no model)
  fixtext.py         corrected captions, checked again
  model.py           Glimmer loading, two-token scoring, LoRA, probe
  pipeline.py        per-rule calibration and triage thresholds
  instagram*.py      Instagram Graph API: DMs, shared posts, media
web/               the Reklara web app (plain files, no build step)
scripts/           data pipeline (00–07), RAG build and eval, benchmarks, pricing model
data/              regulation text, 4,507 parsed Board decisions, splits, RAG index
docs/              design, evaluation and business docs; start with status.md
  pitch/             the pitch deck (PPTX and HTML) and speaker script
mockups/           Muse Image concept visuals
tests/             pytest on CPU with a tiny random checkpoint
```

## Data

- **Board decisions.** 4,507 files from 32 Advertising Board meetings (343 to 374, March 2024 to October 2026), parsed from the Board's public press bulletins (`scripts/01_fetch_and_parse.py`). They are split by meeting date: train is 343 to 364, calibration is 365 to 369 and test is 370 to 374. An advertiser that appears in a later split is dropped from the earlier ones.
- **Regulation.** The Commercial Advertising and Unfair Commercial Practices Regulation (Ticari Reklam ve Haksız Ticari Uygulamalar Yönetmeliği) from mevzuat.gov.tr, including the July 2026 amendment, plus Law 6502 and Board guidelines (`data/regulation/`).
- Third-party ad screenshots that the team collected for internal testing are **not** included in this repo. Code and tests that read them skip when they are missing.

## Limits

- Results are agreement with the Board's findings, not accuracy on real posts. No real seller posts are labelled yet.
- 89% of Board files are violations, so thresholds learned from them lean towards flagging.
- Some rules need facts that are not in the ad, such as price history or proof files. Reklara asks for those instead of guessing.
- Instagram replies reach only the app's testers until Meta's app review.
- Reklara gives a suggestion, not legal advice.

## Business model

Reklara charges per post checked, starting with a paid pilot for small sellers. The unit economics, demand simulation and breakeven are in [docs/business-model.md](docs/business-model.md), and `python scripts/pricing_model.py` prints every table.

## License

[MIT](LICENSE) © 2026 Team Softmax & Chill
