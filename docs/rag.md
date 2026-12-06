# Retrieval for Muse Ember (MET-46)

Written 5 December 2026. Follow-up to [MET-45](model-benchmark.md#follow-up-hosted-models-with-retrieval-met-45), which found that nearest-decision retrieval added nothing for any hosted model. This builds the seven parts listed there for Muse Ember and tests each one against Ember with no retrieval. Ember is the target because it is not a Contributor-tier model, so posts sent to it are not offered for training.

Numbers on Board decisions measure agreement with the Board's findings, from the ad's own words. The draft posts were written for the benchmark and labelled by one person. None of this is accuracy on real seller posts. [MET-46](https://linear.app/meta26isik/issue/MET-46)

## Short answer

- **Retrieval does not improve Ember's verdict on the test meetings.** On calibration, the best retrieval setting raised AUROC on the general rule by 0.14 (90% interval 0.06 to 0.21). On test the same setting was within noise of no retrieval on every rule. The calibration gain came from choosing among eight settings on 106 decisions.
- **The law in the prompt helps a little, consistently.** With the whole regulation, Law 6502's advertising articles and the Board's guidelines in the prompt, disclosure AUROC against cleared ads rose by 0.05 on test (0.00 to 0.11) and 0.06 on calibration. On the draft posts it removed the one false alarm. With prompt caching it costs about $0.0003 more per post.
- **Retrieval works for citing.** When a second call explains a flagged post and may cite a retrieved decision, 68 of 86 citations on calibration Board violations were judged the same issue and 3 unrelated. No citation pointed outside the retrieved set.
- **Use Ember with the law block for the yes or no, and retrieval only for the explanation.** `uyum/rag/checker.py` does this.
- **On Board decisions, Ember still trails Spark 1.2 on the general rule and presentation.** On test, Ember with the law block scores 0.63 on the general rule and 0.65 on presentation against cleared ads. Spark 1.2 Contributor scores 0.67 and 0.69 ([MET-45](model-benchmark.md#follow-up-hosted-models-with-retrieval-met-45)). On disclosure and discounts the two are level.

The whole build cost about $4.30 on OpenRouter: $1.45 to extract fact patterns from 2,532 decisions, about $2.00 for the Ember runs and $0.85 for the judge and claim calls.

## The seven parts and what each did

| Part | Built | Result |
| --- | --- | --- |
| 1. Law in the prompt, with effective dates | `uyum/rag/law.py`, `scripts/rag/00_fetch_sources.py` | Kept. Small, consistent gain on disclosure. Removes the one draft false alarm. |
| 2. Decision index by fact pattern | `uyum/rag/facts.py`, `data/rag/facts_train.jsonl` | Better precedents than raw text: right rule family on calibration and test. A judged gain on calibration did not replicate on test. |
| 3. Claim-first retrieval | `uyum/rag/retrieve.py` | Dropped. Worse precedents than searching with the whole post, and no verdict gain. |
| 4. Compliant examples | the `fix` field and the closest cleared decision | Dropped from the verdict, no gain. The fix text is kept for explanations. |
| 5. Hybrid search, local | `uyum/rag/search.py` | Hybrid kept. The multilingual MiniLM reranker made precedents clearly worse and was dropped. |
| 6. Retrieval to cite, not to decide | `explain` in `scripts/rag/evaluate.py`, `uyum/rag/checker.py` | Kept. Precise citations, no invented ones. |
| 7. Score the retriever on its own | `scripts/rag/retriever_eval.py`, `scripts/rag/judge.py`, `uyum/rag/keys.py` | Done. The training-only index with the stricter advertiser key removes 2 to 5 same-advertiser results in 2,000 to 2,800. |

### 1. The law in the prompt

The regulation (52,000 characters), Law 6502 articles 61 to 63 and five guidelines go first in the system message: influencers, price and discount ads, consumer reviews, environmental claims and health claims on food. That adds up to 141,000 characters, about 40,000 tokens. The prefix is the same for every post, so the provider caches it: a cached call costs about $0.0008 against $0.0042 uncached.

The regulation text from mevzuat.gov.tr marks each amendment, for example "(Ek:RG-1/7/2026-33297)". `law.dated` turns the 29 markers from the 1 July 2026 amendment into notes such as "[2026-07-01 tarihinde eklendi; bu tarihten önce yayınlanan reklamlara uygulanmaz]". Each post's publication date goes in the prompt: the Board's ad date for decisions, and today for draft posts. The text before the amendment is not available, so a changed paragraph only says that an older wording applied.

### 2. A decision index by fact pattern

One Ember call per training decision extracts:

- the ad's claims;
- the fact pattern in generic words;
- the rule families examined;
- what decided the case;
- for violations, how a compliant version would differ.

The rule families of violations come from the articles the Board cited, not from the model. All 2,532 training decisions parsed, and 2,357 of 2,358 violations have a fix. It cost $1.45 at low effort.

### 3 and 4. Claim-first retrieval and compliant examples

One Ember call lists up to four claims in the post, each with a rule family and a search sentence in the Board's vocabulary. For each claim the retriever takes the closest violation in that family and, for part 4, the closest cleared decision. Each violation shows its compliant version. The call costs $0.0006 and takes a median 3.7 s, which doubles the time to a verdict.

### 5. Hybrid search

BM25 runs over Turkish words cut to six letters, with the dotted İ folded. The embedding model is `intfloat/multilingual-e5-base`. The two are fused by reciprocal rank, and the reranker under test was `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`. Everything runs on CPU, so posts are not sent anywhere for search. Building the index embeddings takes about 3 minutes, and a query takes well under a second without the reranker.

### 6. Retrieval to cite

The verdict comes from one setting. For posts with a flagged rule, a second call gets the post, the flagged rules, and the five closest fact-pattern records plus the closest cleared decision, each with its fix. It writes an explanation and a fix, and may cite records by number.

### 7. The retriever scored on its own

The index holds training decisions only (meetings up to 364). Every query drops decisions whose advertiser shares the stricter key from `uyum/rag/keys.py` (the MET-45 leak audit key). Two measures:

- **Rule-family match**, from the articles the Board cited: the share of retrieved violations in a rule family the query decision violated. Specific-article match is also computed, leaving out Articles 7 and 32, which nearly every violation cites.
- **A judge.** Muse Spark 1.3 at low effort reads the query decision's findings and a retrieved decision's findings and grades the pair: 2 for the same legal issue with similar facts, 1 for the same rule area, 0 for unrelated. The judge is a different model from the Ember extractor, and it reads the raw decisions, not the extracted records.

## Results

### Retriever

The queries are the medium, description and quoted ad copy of decisions in the split, which is what a seller's post gives. The judge saw 120 violations per split, top 3 per method.

| Method | Family hit@1, calibration / test | Family precision@5, calibration / test | Judged 2 at top 1, calibration | Judged 2 at top 1, test |
| --- | ---: | ---: | ---: | ---: |
| Raw text, character TF-IDF (MET-45) | 0.71 / 0.63 | 0.62 / 0.66 | 63% | 63% |
| Raw text, hybrid | 0.69 / 0.66 | 0.63 / 0.67 | 65% | 63% |
| Fact patterns, BM25 | 0.74 / 0.68 | 0.70 / 0.69 | 69% | 63% |
| Fact patterns, hybrid | 0.76 / 0.70 | 0.72 / 0.72 | 77% | 66% |
| Fact patterns, hybrid and reranker | 0.73 / – | 0.73 / – | 70% | 47% |
| Claim-first, hybrid | – | – | 58% | 51% |

- Against TF-IDF, fact patterns with hybrid search gain 14 points judged at top 1 on calibration (90% interval 7 to 22). On test they gain 2.5 points (−4 to 9).
- The reranker loses 17 points on test (−25 to −9), and claim-first search 12.5 (−22 to −3).
- Rule-family match improves on both splits.
- Same-advertiser decisions are rare: the filter removes 2 of 2,185 calibration results and 5 of 2,795 test results.

### Verdicts on calibration

Ember at low effort, on the MET-45 sets: 82 draft posts and 106 calibration decisions (30 of them cleared). AUROC is against every other decision / against cleared ads. "Caught" and "flagged" use Ember's own yes or no. Two baselines are MET-45's runs: "rule cards" for no retrieval, and "TF-IDF decisions" for nearest decisions by character TF-IDF.

| Setting | Pairs right | Caught | Fixed / clean flagged | General | Disclosure | Discounts | Presentation | Substantiation | Own yes: cleared, violations | $ a call | Median s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Rule cards (MET-45) | 30/31 | 29/31 | 1/31, 0/20 | 0.56 | 0.89 / 0.88 | 0.73 / 0.65 | 0.57 / 0.59 | 0.62 / 0.63 | 12/30, 35/76 | 0.0006 | 3.9 |
| TF-IDF decisions (MET-45) | 31/31 | 29/31 | 2/31, 0/20 | 0.64 | 0.83 / 0.84 | 0.71 / 0.67 | 0.57 / 0.58 | 0.67 / 0.67 | 11/30, 38/76 | 0.0008 | 3.9 |
| 1. Regulation | 30/31 | 28/31 | 2/31, 0/20 | 0.59 | 0.96 / 0.97 | 0.75 / 0.71 | 0.59 / 0.62 | 0.62 / 0.60 | 12/30, 34/76 | 0.0009 | 3.8 |
| 1. Regulation, law and guidelines | 31/31 | 28/31 | 0/31, 0/20 | 0.58 | 0.96 / 0.95 | 0.69 / 0.66 | 0.55 / 0.54 | 0.65 / 0.65 | 11/30, 33/76 | 0.0014 | 4.0 |
| 2, 5. Law, plus 5 records closest to the post | 31/31 | 30/31 | 2/31, 0/20 | 0.70 | 0.94 / 0.96 | 0.76 / 0.75 | 0.58 / 0.65 | 0.71 / 0.73 | 9/30, 39/76 | 0.0012 | 3.9 |
| 2, 5. Rule cards, plus 5 records closest to the post | 31/31 | 29/31 | 0/31, 0/20 | 0.70 | 0.96 / 0.96 | 0.76 / 0.71 | 0.55 / 0.56 | 0.69 / 0.70 | 10/30, 36/76 | 0.0007 | 3.5 |
| 3. Law, plus claim-first records | 30/31 | 28/31 | 0/31, 0/20 | 0.63 | 0.96 / 0.97 | 0.75 / 0.71 | 0.56 / 0.56 | 0.64 / 0.63 | 14/30, 41/76 | 0.0011 | 4.0 |
| 4. Claim-first, plus compliant examples | 30/31 | 27/31 | 0/31, 0/20 | 0.60 | 0.95 / 0.95 | 0.78 / 0.72 | 0.55 / 0.54 | 0.68 / 0.67 | 14/30, 38/76 | 0.0010 | 4.0 |
| 4. Five records, plus compliant examples | 31/31 | 30/31 | 0/31, 0/20 | 0.67 | 0.92 / 0.93 | 0.74 / 0.71 | 0.51 / 0.53 | 0.67 / 0.71 | 9/30, 36/76 | 0.0008 | 3.7 |

Paired bootstrap against rule cards, median with 90% interval:

- **General rule:** five records with the law +0.14 (0.06 to 0.21); five records without the law +0.14 (0.07 to 0.22); TF-IDF decisions +0.08 (0.02 to 0.15).
- **Discounts against cleared ads:** five records with the law +0.10 (0.05 to 0.15); regulation alone +0.06 (0.02 to 0.10).
- **Disclosure against cleared ads:** every law setting +0.06 to +0.08. The intervals start between −0.02 and 0.01.

With 30 cleared decisions each AUROC is uncertain by about ±0.07. Eight settings were compared on this one set.

### Verdicts on test meetings 370–374, run once

Four settings fixed before the run, on 162 decisions (62 cleared). The primary comparison was the law with five records against rule cards. MET-45 ran rule cards on calibration only, so this run includes them again. The TF-IDF row is MET-45's test run of Ember.

| Setting | General | Disclosure | Discounts | Presentation | Substantiation | Own yes: cleared, violations | $ a call | Median s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Rule cards | 0.59 | 0.88 / 0.90 | 0.85 / 0.83 | 0.63 / 0.65 | 0.66 / 0.65 | 13/62, 51/100 | 0.0005 | 4.2 |
| TF-IDF decisions (MET-45) | 0.58 | 0.85 / 0.85 | 0.80 / 0.76 | 0.65 / 0.66 | 0.69 / 0.67 | 12/62, 43/100 | 0.0007 | 4.2 |
| Regulation, law and guidelines | 0.63 | 0.93 / 0.95 | 0.83 / 0.81 | 0.64 / 0.65 | 0.68 / 0.67 | 10/62, 48/100 | 0.0008 | 3.9 |
| Rule cards, plus 5 records | 0.64 | 0.88 / 0.89 | 0.84 / 0.82 | 0.66 / 0.68 | 0.71 / 0.70 | 13/62, 49/100 | 0.0006 | 4.5 |
| Law, plus 5 records (primary) | 0.61 | 0.91 / 0.92 | 0.85 / 0.81 | 0.66 / 0.66 | 0.69 / 0.67 | 13/62, 47/100 | 0.0008 | 4.3 |

Against rule cards:

- **The primary setting is within noise on every rule:** general +0.02 (−0.04 to 0.08), discounts against cleared ads −0.02 (−0.06 to 0.02).
- **The law block alone:** disclosure +0.05 (0.00 to 0.11), general +0.04 (−0.02 to 0.10).
- **Five records without the law:** general +0.06 (0.00 to 0.11).
- **MET-45's TF-IDF decisions:** discounts −0.07 (−0.11 to −0.03). MET-45 called its retrieval neutral on calibration, but on test it hurts discounts.

### Explanations with cited precedents (part 6)

Ember explained every calibration post that the law-with-five-records setting flagged. Spark 1.3 judged each citation against the post's issue: the planted issue for drafts, the Board's findings for decisions.

| Posts | Explained | With a citation | Citations | Same issue | Same area | Unrelated |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Draft posts with a planted issue | 30 | 10 | 28 | 27 | 1 | 0 |
| Board violations | 53 | 48 | 86 | 68 | 15 | 3 |
| Board, cleared | 11 | 9 | 14 | 7 | 7 | 0 |

No explanation cited a number outside the retrieved set. On the drafts Ember cites rarely: the closest training decisions are often not about the same issue as a synthetic post, and it is told not to force a match.

## What to use

- **Verdict.** Ember at low effort, with the regulation, Law 6502 and the guidelines in a cached prefix, the rule cards, and the post with its date. No retrieved decisions. About 4 s and $0.0008 a post.
- **Explanation.** For flagged posts only, a second call with the five closest fact-pattern records and the closest cleared decision, from the local hybrid index over training decisions. It cites only what it was given.
- `uyum.rag.checker.Checker.check(post, rules)` runs both. The computed checks (`uyum/discount.py`) still come first.

## Open questions

- **Retrieval in the verdict.** It could still help with a larger evaluation set: 437 calibration decisions have the ad's own words, and 106 were used here. Running all of them costs about $0.40 a setting.
- **The draft posts are near the ceiling.** Every setting ranks 30 or 31 of 31 pairs right, so they cannot separate settings. A fresh, harder set is needed (MET-22 real posts).
- **A stronger reranker.** For example `BAAI/bge-reranker-v2-m3`, which needs a GPU to be fast. The CPU MiniLM model is not good enough for Turkish Board text.
- **Text before the amendment.** Neither mevzuat.gov.tr nor the archive gives paragraph-level history, so older ads are judged against a note rather than the old wording ([MET-26](https://linear.app/meta26isik/issue/MET-26)).

## How to reproduce

```
python scripts/rag/00_fetch_sources.py                       # guidelines and Law 6502 -> data/regulation/sources
python -m uyum.rag.facts --split train                       # fact patterns -> data/rag/facts_train.jsonl ($1.45)
python scripts/rag/retriever_eval.py [--split test]          # rule-family match, no API calls
python scripts/rag/judge.py retriever [--split test]         # judged precedents
python scripts/rag/evaluate.py run --arms <arms>             # Ember verdicts on calibration
python scripts/rag/evaluate.py explain && python scripts/rag/judge.py citations
python scripts/rag/evaluate.py test --arms cards,law-full,cards+post5,law-full+post5
python scripts/rag/evaluate.py score                         # every table above, no API calls
```

API calls need `OPENROUTER_API_KEY` or `OPENROUTER_KEY_FILE`. Search needs `intfloat/multilingual-e5-base` in the Hugging Face cache. The raw replies, contexts, claims and judge scores are in `scripts/bench/results/rag/`.
