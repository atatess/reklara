# Status

See the [6 December Instagram review decisions](instagram-review-decisions.md) for the accepted DM design, implementation scope and rollout checks.

Last updated 6 December 2026, 11:20 Istanbul. Update this page when a run finishes or a decision changes.

Tasks live in the Linear project [Hackathon MVP](https://linear.app/meta26isik/project/hackathon-mvp-417bf431de85) (team `MET`). This page holds
results and decisions. Linear holds who is doing what. The order of work, from Sunday's
submission to the B2B step, is in the [roadmap](roadmap.md).

## 6 December: merged and still open

Merged at 10:13 after the full suite passed on the combined tree (327 passed, 3 skipped):

- Stable rule order and one-fact questions in the "sen" form ([#58](https://github.com/tunabayramoglu/YTU-META-2026/pull/58), [MET-63](https://linear.app/meta26isik/issue/MET-63)).
- An answered rule stays settled for the rest of the check ([#59](https://github.com/tunabayramoglu/YTU-META-2026/pull/59), [MET-61](https://linear.app/meta26isik/issue/MET-61)).
- A one-line re-check, the latest result as the card and the real number of open questions ([#62](https://github.com/tunabayramoglu/YTU-META-2026/pull/62), [MET-65](https://linear.app/meta26isik/issue/MET-65)).
- Post-based pricing for the paid pilot ([#54](https://github.com/tunabayramoglu/YTU-META-2026/pull/54), [MET-67](https://linear.app/meta26isik/issue/MET-67)), summarized below.
- The 10-slide deck and its speaker script in [docs/pitch/](pitch/konusma-metni.md) ([#60](https://github.com/tunabayramoglu/YTU-META-2026/pull/60), [MET-68](https://linear.app/meta26isik/issue/MET-68)).

Shipped after the 10:00 freeze, as a team decision: the new check page is one box, like the first screen of a chat, and sending moves the post into Sohbet while Dosya slides in ([MET-10](https://linear.app/meta26isik/issue/MET-10)). The three-mark legend left this page; Dosya and Kurallar still explain the marks. On a computer, Enter sends. [How it works](web.md#new-check-and-the-move-into-a-check)

Still open:

- **Two versions of the MET-60 web fixes.** [PR #57](https://github.com/tunabayramoglu/YTU-META-2026/pull/57) (Tuna) and the branch `ata2701/MET-60-reklara-qa` (Ata) fix the same QA findings and share 23 files. Release `fd71db7` from Ata's branch went live at 08:57, and the 09:52 rollout below lists the MET-60 fixes next to MET-30. Production therefore runs web code that is not on main until one version is merged and redeployed. The proposal on #57 is to keep it as the single MET-60 change. [MET-60](https://linear.app/meta26isik/issue/MET-60)
- **Backend fixes.** [PR #51](https://github.com/tunabayramoglu/YTU-META-2026/pull/51) conflicts with main in 10 files. [MET-57](https://linear.app/meta26isik/issue/MET-57)
- **Seller accounts.** The spec (`docs/accounts.md`) and acceptance tests are pushed as `ata2701/MET-31-accounts` and `ata2701/MET-31-acceptance`. The implementation is in progress and stays off main until after the submission. [MET-31](https://linear.app/meta26isik/issue/MET-31)

## Pricing for the paid pilot (MET-67)

Sell posts, not credits. The [business plan](business-model.md) has the reasoning, and `scripts/pricing_model.py` reproduces every number. Prices include KDV.

| Plan | Price | Includes |
| --- | --- | --- |
| Dene | free | 3 posts, once per account |
| Kampanya | 99 TL once | 10 posts for one brand, valid 6 months |
| Esnaf | 199 TL a month | 30 posts a month for one brand |
| Ajans | 499 TL per brand a month. Pilot: 5 brands, 30 days, 2,499 TL | 40 posts per brand, pooled across brands |
| Kurumsal | by quote | |

Only the model cost is measured: about 0.10 TL a post ([MET-47](https://linear.app/meta26isik/issue/MET-47)), roughly 2% of the pack price. How often sellers check and what they would pay per post are assumptions for the pilot to measure. Still open for the team: pack validity (6 months or 90 days) and the Esnaf price (199 TL or a 249 TL test).

## Instagram DM review (MET-30)

Deployed to reklara.com on 6 December. A share starts a review, the question stays separate from the published caption, and follow-ups reuse that post’s evidence. The optional professional login reads the seller’s own published media. [Accepted design](instagram-review-decisions.md) · [Setup and replay](instagram-setup.md#review-a-share-or-draft)

The production service now runs the merged MET-30 reviewer alongside the deployed MET-60 web fixes. Meta's dashboard for this app requires Unified Login. A dedicated configuration requests only `instagram_basic` for an Instagram account. Meta validated the HTTPS callback and opened the seller consent dialog. The app is unpublished. Verification of seller consent and delivery on a real post still requires a professional account with a role on the app.

**Production checks.** The combined release passed 320 tests, with three historical dataset checks skipped. The running service returned the Meta webhook challenge, accepted a signed event and rejected an unsigned one. Graph authenticated `@reklara.demo` and returned the `messages` and `messaging_postbacks` subscriptions. A five-second synthetic Reel replay on the VPS used live Ember and captured the outbound Instagram calls. It delivered two ordered Turkish bubbles, cited the end card, and flagged uncertain speech (31.33 s, $0.01104). A separate check against the running service retained the visible evidence and flagged the incorrect reference price after the supplied ten-day low (8.73 s, $0.00814). The public pages, web assets and request recovery also passed after restart.

**Regression and transport.** `HF_HOME=.hf_cache python -m pytest` passed 299 tests. Three historical leakage checks skipped because the untracked candidate split and older bulletins were unavailable. Signed and scripted replays covered both rich/legacy orders, separate posts, the same carousel as a share and a draft, a later requested slide, unavailable media, revoked and expired grants, cross-seller isolation, typing failures, overlapping deliveries and resuming at the first unacknowledged bubble. Instagram and the CDN were simulated.

**Live Ember, synthetic carousel.** The first slide promised “Tüm kupalarda %50 indirim”. The second limited the offer to blue cups and displayed 400 TL, 200 TL and “1–18 Aralık”. Ember located the conflicting scopes and read the small-print date. The computed check found both dates and the displayed prices. Supplying a ten-day low of 300 TL in the next DM changed the result to fix for the reference price and percentage. A 200 TL offer against 300 TL gives 33.33%. The two turns took 33.48 s and 19.30 s, costing $0.01150 together.

**Live Ember, synthetic Reel.** A five-second MP4 played the Turkish sentence “İndirim yalnızca mavi kupalarda geçerli.” The end card appeared at 3 s with “Son gün: 18 Aralık”. Both conditions were withheld from the prompt. Each isolated provider call below used `meta/muse-ember` through OpenRouter with low reasoning effort.

| Input | Evidence returned | Latency | Cost |
| --- | --- | ---: | ---: |
| Native MP4 with sound | End card at 3 s. Recognized the blue-cup restriction, inserted “cam” and omitted the speech timestamp. | 5.87 s | $0.000571 |
| Six sampled frames | End-card text at the 3.84 s sample. Only visual evidence was available. | 5.33 s | $0.000484 |
| Separate WAV | Heard the cup restriction with different wording and no timestamp. | 6.10 s | $0.000350 |

The final signed-webhook replay used the normal law-grounded reviewer, retrieval, DM writer and local stand-ins for Instagram transport. It took **30.98 s and $0.01129**. The reply cited the independently reread end card at 3 s, identified the speech gap and delivered two ordered bubbles. This single clip does not establish Turkish transcription reliability.

**Still awaiting people and account access.** On a tester’s phone, verify the native share payloads, visible typing and bubble order, consent and DM confirmation for an owned photo, carousel and Reel. External-seller permission remains unverified. A blinded Turkish comparison of the earlier and current replies is prepared for sellers. Ask each seller to choose and describe their edit before revealing the versions. The current writer is B on question 1 and A on question 2. No seller ratings or real-creative quality measurements have been collected. [Seller comparison sheet](instagram-seller-comparison.md)

## Deployment: reklara.com (MET-57)

Live since 6 December at https://reklara.com: the web pages, their API and the Instagram webhook run in one process (`python -m uyum.app`) on a Hetzner Cloud VPS behind Caddy. Muse Ember runs through OpenRouter on a dedicated key with a $50 limit. A test check through the site took 9.5 s and cost $0.0055 with a cold cache. On 6 December at 08:20 the web app passed a phone check over HTTPS ([MET-59](https://linear.app/meta26isik/issue/MET-59)): a live discount post (12 s) and a collaboration post (15 s), a result link opened in another browser and the 404 page. The collaboration result showed the bands, the reasons, two similar Board decisions and a fixed caption that passed the re-check. The rate limit sees each visitor's address. The daily total stays at 2,000 checks. The feedback file now sits outside the code copy, and the privacy page matches the server ([web.md](web.md#privacy-page-against-the-deployment)). At 08:36 the branch of PR #53 went live, not merged yet. The pages send no referrer. A post made under a brand deal gets no Article 14 price questions: the live check came back in 10.5 s, and its discount rule was "Kontrol et" with the note that the price history was not verified. The privacy page now names Caddy's error log, which can hold a visitor's IP address. The signed production webhook and account subscriptions passed the 6 December MET-30 deployment checks above. [Backend](backend.md#deployment) · [MET-57](https://linear.app/meta26isik/issue/MET-57)

## Web QA (MET-60, deployed)

Release `fd71db7` went live on reklara.com at 08:57 Istanbul on 6 December. The combined suite passed 295 tests and skipped three checks for unavailable datasets. Over public HTTPS, recovery returned the first discount question and declined to start a paid check for an unknown request. The 390 px phone layout showed the recorded candle result, its Article 14 finding and the suggested caption. The restart expired earlier in-memory result links.

Reloading a check or opening a second tab can now recover the same result without another charge. The dossier keeps answers with their original questions. The browser pass also fixed clipped example buttons, a history menu hidden by the next card and wasted space on caption-only phone results. [Web QA and recovery behavior](web.md#tests)

In a cached replay of 106 calibration decisions, the disclosure context question moved 6 of 11 “Düzelt” results on Board disclosure violations to “Kontrol et” and both “Düzelt” results on the 90 decisions without a Board disclosure finding. It also asked for context on 77 previously clear cases. The 15 paired drafts kept their bands. Real-creative evaluation is pending. [Disclosure replay and limits](reviewer.md#disclosure-context-met-60)

## V3 handoff

Tuna Bayramoğlu owns a fresh V3 implementation. The matched comparison covers the frozen base, V1 step 1,300 and V2 step 1,200. V2 sent 38 fewer Board violations to publish than V1 and referred 59 more cases for review. V1 led on three specialist rules. The handoff includes the comparison method, the real-ad pilot and the criteria for evaluating V3. [Model comparison and V3 handoff](model-comparison.md) · [MET-37](https://linear.app/meta26isik/issue/MET-37)

## Model benchmark: is the decision model needed? (MET-44)

Run on 5 December on a Colab A100, after the move to Instagram DMs, where a seller wants to know what to fix. It timed the base model, V1 and V2 with and without thinking, base-model replies, an adapter gate in front of the reply, retrieved Board decisions and computed checks. Numbers on Board decisions measure agreement with the Board's findings. The 82 draft posts were written for the benchmark and labelled by one person.

- **The adapter is needed only for speed.** With thinking, the base model ranks all 31 before-and-after draft pairs right. V1 and V2 rank 30 right without thinking, and the base model 21. Thinking costs about 50 s a rule check against 1.5 s.
- **The per-rule AUROCs on this page mostly measure topic.** Against ads the Board cleared, V1 and V2 are level with the base model.
- **Computed checks with templates come first.** With the seller's answers they find 28 of 31 planted issues and flag no fixed or clean post.
- **Retrieved Board decisions in the prompt make replies worse.**
- Nobody has rated the replies yet, and reply speed on the hosting we would use has not been measured.

The recommendation, results and protocol are in [Model benchmark](model-benchmark.md). [Accuracy plan](accuracy-plan.md) covers what an error rate under 1% would take. [MET-44](https://linear.app/meta26isik/issue/MET-44)

## Ember reviewer behind /check (MET-47)

Run on 5 December. `uyum/rag/reviewer.py` serves Muse Ember with the MET-46 setup through the existing `/check` JSON, so the DM channel and the channel adapter need no change (`scripts/rag/serve_ember.py`). Each rule gets a calibrated confidence band, and anything not cleared gets an explanation with cited Board decisions, the one question that would settle it, and a rewrite that is re-checked before it is shown. The seller's answer comes back as `evidence`. Bands were chosen on calibration decisions and reported once on test. It cost about $1.40.

- **Ember's own probability is not calibrated.** When it said 10% or less, the Board found a violation 33% of the time. Per-rule calibration fixes the scale; show sellers the band, not the number.
- **On test, disclosure clears with confidence** (5% of violations missed, 57% caught as "fix", 2% of cleared cases flagged). Discounts, presentation and substantiation almost always land in "check this", where the question comes in. For discounts, the Article 14 form decides.
- **A seller asking Ember "is this legal?" gets "change something" for almost everything.** Plain Ember found a problem in 85 of 100 test violations and 53 of 62 cleared ads, and in 29 of 31 posts after the planted issue was fixed. The reviewer's "fix" band flagged 32 of 100 violations and 5 of 62 cleared ads, and none of the fixed or clean draft posts.
- **When a post is fixed, the reviewer's answer changes.** On 15 disclosure pairs, the planted rule went from "fix" to "no finding" in 12. Plain Ember still named the same issue in 14.
- **ChatGPT Free and Claude Haiku don't separate violations from cleared ads either** ([MET-49](https://linear.app/meta26isik/issue/MET-49), 6 December). Asked the same plain question, GPT-6 Luna (ChatGPT Free's model, Instant) flagged 46 of 100 test violations and 24 of 62 cleared ads, and hedged on about half. It still named the missing ad label on 11 of 15 posts after the label was added. Claude Haiku 5.5 flagged 53 of 100 and 32 of 62, and was the only plain model that noticed the fix (2 of 15). Spark's grades agreed with a blind check on 42 of 47 answers.
- **The question asks for the deciding fact in 38% of cases** on rules the Board found violated, and is unrelated in 14%, graded by Spark 1.3 against the Board's findings on calibration decisions.
- **Speed:** median 10 s, p95 17 s, median $0.002 a post with a warm cache.

Results and method are in [Ember reviewer](reviewer.md). [MET-47](https://linear.app/meta26isik/issue/MET-47)

## Retrieval for Muse Ember (MET-46)

Run on 5 December. It builds the seven-part retrieval design from MET-45 for Muse Ember and tests each part against Ember with no retrieval. Ember is the target because it is not a Contributor-tier model. Settings were chosen on 82 draft posts and 106 calibration decisions, and four were run once on 162 test decisions. It cost about $4.30.

- **Retrieved decisions do not improve Ember's verdict on test.** On calibration, five fact-pattern records closest to the post raised the general rule's AUROC by 0.14 (90% interval 0.06 to 0.21). On test the same setting was within noise of no retrieval on every rule. Claim-first retrieval, compliant examples and a CPU reranker did not help either.
- **The law in the prompt helps a little.** With the regulation (each 1 July 2026 change dated), Law 6502 and five Board guidelines in a cached prefix, disclosure AUROC against cleared ads rose by 0.05 on test (0.00 to 0.11). It also removed the one draft false alarm. It adds about $0.0003 a post.
- **The fact-pattern index finds better precedents than raw text**, by rule-family match on both splits. A judged gain of 14 points on calibration shrank to 2.5 on test.
- **Retrieval works for explaining.** A second call that explains a flagged post cited a precedent judged to be the same issue for 68 of 86 citations on Board violations, and 27 of 28 on draft posts. It cited no decision outside what it was given.
- **Use Ember with the law block for the yes or no, and retrieval only for the explanation** (`uyum/rag/checker.py`). On Board decisions Ember still trails Spark 1.2 on the general rule and presentation, and is level on disclosure and discounts.

Results, method and open questions are in [Retrieval for Ember](rag.md). [MET-46](https://linear.app/meta26isik/issue/MET-46)

## Hosted models with retrieval, and a leak audit (MET-45)

Run on 5 December through OpenRouter, on the same draft posts and Board decisions as MET-44. Five models at every reasoning effort they offer: Muse Glimmer 30B, Muse Ember, Muse Spark 1.2 Contributor, Muse Spark 1.3 Contributor and Qwen4 35B A3B. Each call held the rule cards, the five retrieved Board decisions the MET-44 retrieval arms used, and the post. One setting per model was then run once on test meetings 370–374. It cost about $6.40.

- **On the 82 draft posts every hosted model matches or beats V1 and V2.** Spark 1.2 at minimal effort ranks 31 of 31 before-and-after pairs right and flags none of the 51 fixed and clean posts at its own yes or no, in a median 3.8 s. V1 needs a threshold, and at its own yes or no it flags 29 of the 51.
- **On Board decisions from the ad's own words, ranking is level with V1 and V2.** On the 162 test decisions, AUROC against cleared ads is 0.82 for Spark 1.2 on discounts against 0.85 for V1, and 0.69 against 0.63 on presentation. Its own yes or no flags 14 of 62 cleared ads and 57 of 100 served-rule violations. V1 flags 41 of 62 and 88 of 100.
- **Reasoning effort barely matters.** Spark and Ember do as well at minimal or low effort as at max. Qwen4 is the exception: it catches 16 of 31 planted issues without reasoning and 25 at xhigh.
- **The retrieved Board decisions add nothing.** Without them the three leading settings score the same on draft posts and within noise on Board decisions, at 20 to 40% less cost per call.
- **No model recalls the test decisions.** Given only the meeting, file number and respondent, each picks the outcome at chance (31 to 33 of 60 on a balanced set) and names none of the cited articles.
- **Leak audit of V1 and V2.** No case ID, Board file number or near-duplicate text is shared across splits. `advertiser_key` in `uyum/dataset.py` misses spellings such as "A. Ş." and "Hizm.", so 29 of the 621 V2 test decisions (31 for V1) share an advertiser with training. Removing them changes test AUROC by −0.003 to +0.009, so they do not inflate the results. V1's dev set cannot be confirmed because its notebook is not archived. Fix the key before building V3 splits.
- The draft posts were written and labelled by one person. None of this is accuracy on real seller posts, and the Contributor tier's data terms need checking before real posts are sent ([MET-34](https://linear.app/meta26isik/issue/MET-34)).

Results, method and what a retrieval system would need to help are in [Model benchmark](model-benchmark.md#follow-up-hosted-models-with-retrieval-met-45). [MET-45](https://linear.app/meta26isik/issue/MET-45)

## Latest verified experiment: Glimmer Gate on board-citations-v2

The full G4 run completed 1,570 steps. Step 1,200 had the highest dev AUROC
(0.948 on 300 grouped dev examples). The saved adapter matches that checkpoint.
The five rule families contributed 3,101 held-out rule rows across 621 cases
from meetings 370–374. These results measure agreement with the Board’s findings.

| Rule family | Zero-shot AUROC | Probe AUROC | LoRA AUROC |
| --- | ---: | ---: | ---: |
| General | 0.709 | 0.812 | 0.857 |
| Discounts and pricing | 0.930 | 0.944 | 0.960 |
| Substantiation | 0.583 | 0.778 | 0.837 |
| Undisclosed advertising | 0.941 | 0.989 | 0.975 |
| Presentation | 0.620 | 0.778 | 0.836 |

With thresholds fixed on the 2,520 calibration rows, the general rule sent
41 of 534 violations to publish (7.7%, above the 5% target), 305 to fix and
188 to review. It sent 3 of 87 cleared cases to fix (3.4%) and 238 of all
621 cases to review (38.3%). In a separate historical replay, combining general
and undisclosed-advertising decisions with thresholds from the preceding five
meetings sent 13 of 534 violations to publish (2.4%) and 25 of 87 cleared cases
to fix (28.7%, above the 10% target). Independent real-creative evaluation is pending.

The selected adapter, decision config, score arrays and reports are in the [V2 full outputs on Drive](https://drive.google.com/drive/folders/1lr3t_Aaz4puAVxlWhIadITtCgTdKDKTE). The [run folder](https://drive.google.com/drive/folders/1PV2m2rd1PIbfkKOgD3w1l-Bglsyq3sPT) contains the input bundle and a [Drive copy of the handoff](https://drive.google.com/open?id=1Ol6TCi4XQgPFdjfhW5E7Qq9AoAkSyAu9).

## Previous full G4 run

The full run on the Colab G4 finished overnight on 4 December after 283 minutes. The
best LoRA checkpoint was step 1,300 of 1,846, and held-out training AUROC rose from
0.711 to 0.920. Setup: BF16 base weights, LoRA rank 16, learning rate 5e-5, stabilized
calibration, and checkpoint selection on held-out data.

| Rule family | Zero-shot AUROC | Probe AUROC | LoRA AUROC |
| --- | ---: | ---: | ---: |
| General (`genel`) | 0.707 | 0.754 | 0.835 |
| Discounts and pricing (`indirim_fiyat`) | 0.934 | 0.947 | 0.966 |
| Substantiation (`ispat`) | 0.597 | 0.724 | 0.827 |
| Undisclosed advertising (`ortulu_reklam`) | 0.924 | 0.983 | 0.991 |
| Presentation (`sunum`) | 0.596 | 0.772 | 0.804 |

The test set covered 621 Board cases from meetings 370–374. Here is how LoRA routed
them under the general rule:

- 57.7% of confirmed violations went to **fix**.
- 14.8% of confirmed violations went to **publish**. The target was at most 5%.
- 5.7% of cleared cases were held back.
- 28.8% of all files went to review.

The Board descriptions contain the Board's own findings. These numbers measure
agreement with those findings, not accuracy on real creatives.

Artifacts:
- Metrics, calibration config, score arrays and the plot are in [`runs/full/full/`](../runs/full/full/).
- The trained adapter (about 419 MB) and the zipped results are in
  [Google Drive, `uyum_runs/full-1204`](https://drive.google.com/drive/folders/1nb25TzvlqMQQeAw-DK0TSAIjCvYckZlA).
  You don't need the weights to inspect calibration or thresholds.
- `python scripts/04_replay_g4.py` reproduces the run's policy counts.

## Base model at the native context window

Frozen Glimmer in BF16 on all 3,721 `board-citations-v2` test rows, nothing clipped
(longest test prompt: 4,714 tokens; window: 131,072). Files are in
[`runs/native-context/`](../runs/native-context/). The LoRA adapter was not run.

| Rule family | Violations / rows | AUROC | Violations to fix | Violations to publish | All rows to review |
| --- | ---: | ---: | ---: | ---: | ---: |
| Undisclosed advertising (`ortulu_reklam`) | 45 / 620 | 0.933 | 44.4% | 0.0% | 94.8% |
| Discounts and pricing (`indirim_fiyat`) | 116 / 620 | 0.927 | 79.3% | 5.2% | 17.3% |
| General (`genel`) | 534 / 621 | 0.708 | 13.5% | 11.8% | 74.2% |
| Unfair practices (`haksiz_uygulama`) | 38 / 620 | 0.663 | 13.2% | 5.3% | 77.7% |
| Presentation (`sunum`) | 113 / 620 | 0.618 | 21.2% | 11.5% | 70.5% |
| Substantiation (`ispat`) | 264 / 620 | 0.583 | 8.0% | 8.0% | 86.8% |

- Mean AUROC is 0.739 over six rules and 0.754 over the five in the full G4 run.
- The 5% limit on violations sent to publish was met only on `ortulu_reklam`.
- Zero-shot AUROC moved by about 0.02 or less from the clipped run above. The labels
  changed too, so this is not a controlled test of clipping.
- As above, these numbers measure agreement with the Board's findings, not accuracy
  on real creatives.

## Older bulletins for training (board-citations-v3 candidate)

[`data/dataset-v3/release.json`](../data/dataset-v3/release.json) describes a train split
of 53,489 rows that adds meetings 234–342, built by `scripts/11_build_v3_train.py` with
the filters of the [label audit](data/audit-old-labels.md) and the
[leakage audit](data/audit-old-leakage.md). Calib and test are unchanged. Not used for
any training run yet. The data files are too large for Git.

| Rare class | Unique cases in board-citations-v3 |
| --- | ---: |
| `genel`, cleared | 780 |
| `ortulu_reklam`, violation | 440 |
| `indirim_fiyat`, violation | 858 |
| `ispat`, violation (no older rows) | 971 |
| `sunum`, violation | 493 |
| `haksiz_uygulama`, violation | 1,306 |

**The released board-citations-v2 train split shares advertisers with calib or test**
(39 cases by the label audit, 98 by the broader leakage audit, linked to 83 of 621 test
cases). Dropping those 83 test cases moves the V2 LoRA's mean five-rule AUROC from 0.893
to 0.894. The effect on thresholds has not been measured.

## Labels: board-citations-v2

Training data uses [board-citations-v2](../data/dataset/release.json). The
[label audit](../data/dataset/citation_audit.json) covers all 4,507 parsed decisions.
Fixing the regulation match and normalizing references changed 390 training labels,
113 calibration labels and 55 test labels. Four violations have an ambiguous citation
list and keep only the general-rule target. Distinct respondents in the same file now
have distinct example IDs and share their original case ID for splitting.

The historical G4 splits are archived with the run margins in `runs/full/full/dataset/`.
The [matched-prompt sensitivity check](../runs/full/full/citation_label_sensitivity.json)
scores the archived margins against both the old and the corrected test labels, using
the original calibrators. No model was refit for it.

## Visual pilot

The [eight-question visual pilot](../runs/visual-pilot/results.json) ran locally with the
17 GB Q4 Glimmer language model and its vision projector. Base and G4 each answered 8/8
from pixels alone, 3/8 from OCR alone, and 7/8 from both.

The independent reviewer packet holds 49 creatives and an offline form in Turkish.
Rebuild it with the scripts, or ask Ata for `uyum_independent_review.zip`.

## Checker routing (MET-7)

`Checker.check` now routes only the rules that apply to an ad, and the model judges a
discount ad that comes without a campaign form. `python -m uyum.batch` runs a CSV of ads.

**No model run yet.** With a stand-in scorer that finds nothing wrong, 32 of the 49 real
ads could reach publish under `--own-brand-ads` and 17 stay in review for a claim that
needs proof. Without the flag all 49 escalate, because sponsorship is unknown. This shows
what the routing allows, not what Glimmer decides.

`uyum.batch` defaults to `runs/full/full/decision_config.json`, which belongs to the
previous run's step-1,300 adapter. With the V2 step-1,200 adapter, pass the V2 decision
config from Drive as `--config`.

Still to do on the G4: run the mockup pairs and the 49 ads, then check the thresholds.
They were calibrated on Board descriptions, without OCR text. With the step-1,300 config
publishing is strict:
the margin has to be below about −9 (`ortulu_reklam`) or −11 (`indirim_fiyat`, `sunum`).

Known limits:

- The cues that skip a rule are word lists over the caption and OCR text. A claim phrased
  another way, or lost by OCR, is missed.
- The rule cards are unchanged and still leave out amended articles (see
  [issue #21](https://github.com/tunabayramoglu/YTU-META-2026/issues/21)).

## Instagram DM run by Muse Ember (MET-30)

Muse Ember holds the DM conversation on top of the reviewer ([PR #47](https://github.com/tunabayramoglu/YTU-META-2026/pull/47)). After review, the bot answers a seller once per burst of messages, keeps the worst result over all images, always shows the unverified-price note, and limits files, turns, checks and daily spend ([setup](instagram-setup.md)). On the morning of 6 December an authorized tester got replies on the VPS to a greeting, a draft photo with its caption, a shared photo post, a carousel and a reel ([test](instagram-setup.md#6-december-vps-test)). The multimodal review at the top of this page replaced this build.

## Open work

The plan changed on the evening of 5 December. The [roadmap](roadmap.md) has the owners, the
timeline to Sunday 13:00 and what comes after. Linear holds current assignments and states.

As of 6 December, 10:20:

- **Ata:** the bare-prompt baseline ([MET-49](https://linear.app/meta26isik/issue/MET-49)), image-only discount ads that get questions instead of "Düzelt" ([MET-62](https://linear.app/meta26isik/issue/MET-62)), the PR #57 review follow-ups ([MET-69](https://linear.app/meta26isik/issue/MET-69)) and, after the submission, seller accounts ([MET-31](https://linear.app/meta26isik/issue/MET-31)).
- **Tuna:** the public repo, due at 13:00 ([MET-13](https://linear.app/meta26isik/issue/MET-13)), the web fixes in PR #57 ([MET-60](https://linear.app/meta26isik/issue/MET-60)), the backend fixes in PR #51 ([MET-57](https://linear.app/meta26isik/issue/MET-57)) and cost tracking ([MET-58](https://linear.app/meta26isik/issue/MET-58)).
- **Barış:** the deck study ([MET-18](https://linear.app/meta26isik/issue/MET-18)) and the demo evidence, legal check and rehearsals ([MET-50](https://linear.app/meta26isik/issue/MET-50) to [MET-54](https://linear.app/meta26isik/issue/MET-54)).

Merged on 5 December: the DM spec (#41), the fixed caption (#31), the channel adapter (#32), the
DM webhook (#38), the hosted-model benchmark (#39) and Ember retrieval (#40).
Merged on 6 December: the v4 business model (#46), the DM run by Ember (#47), one process (#48, #50),
reklara.com (#53), the web fixes #55, #56, #58, #59 and #62, the Instagram multimodal review (#61, #63),
the post-based pricing (#54) and the deck (#60).

Parked until after the hackathon: [MET-16](https://linear.app/meta26isik/issue/MET-16),
[MET-22](https://linear.app/meta26isik/issue/MET-22) and [MET-43](https://linear.app/meta26isik/issue/MET-43) (real-post labels).
Canceled on 5 Dec with the move to prompting Ember: the Glimmer Gate V3 work
([MET-37](https://linear.app/meta26isik/issue/MET-37), [MET-23](https://linear.app/meta26isik/issue/MET-23), [MET-24](https://linear.app/meta26isik/issue/MET-24), [MET-36](https://linear.app/meta26isik/issue/MET-36), [MET-38](https://linear.app/meta26isik/issue/MET-38)),
[MET-7](https://linear.app/meta26isik/issue/MET-7) and [MET-17](https://linear.app/meta26isik/issue/MET-17). PR #36 is closed; its branch
`tuna/MET-37-v3-image-data` is kept.

For a Colab rerun, use the notebook's quick mode first.

## Decisions

| Date | Decision |
| --- | --- |
| 3 Dec | The idea is ad compliance (Martech & AI theme). |
| 3 Dec | We work through PRs and assign tasks to each other. |
| 4 Dec | Linear is the tracker (team `MET`, project Hackathon MVP). GitHub issues sync into it. |
| 4 Dec | This repo stays private. A cleaned public repo is cut for submission ([MET-13](https://linear.app/meta26isik/issue/MET-13)). |
| 4 Dec | The live demo covers two rule families: undisclosed advertising and discount claims ([MET-10](https://linear.app/meta26isik/issue/MET-10)). |
| 4 Dec | "Glimmer Gate" is the model name, not the product name. |
| 4 Dec | The product will not be called "Uyum": English speakers stumble on the "y" sound. `uyum` is the project code name. |
| 4 Dec | Turkey first. Expansion goes on the roadmap slide. |
| 4 Dec | Meta Ads Manager is the center of the pitch. Narrow scope: do one thing very well. |
| 5 Dec | **Reklara** is the product name ([MET-14](https://linear.app/meta26isik/issue/MET-14)). It blends Turkish *reklam* (advertising) and Spanish *clara* (clear) to convey clarity before an ad goes live. |
| 5 Dec | The live demo is the Instagram DM: a small seller shares their own post and gets the result back in the chat. A chat-first web dashboard holds the same checks. No mobile app for the hackathon. This replaces Ads Manager as the center of the pitch; Ads Manager moves to the roadmap. |
| 5 Dec | Muse Ember with the law block decides, and retrieval is used only to explain ([MET-46](https://linear.app/meta26isik/issue/MET-46), [MET-47](https://linear.app/meta26isik/issue/MET-47)). Glimmer Gate V3 training is canceled for now; Tuna closed PR #36 and the V3 issues. |
| 5 Dec | Results are shown as three bands per rule, not a percentage, and framed as a suggestion (öneri), not a legal decision. Bands are chosen on the calibration split. |
| 5 Dec | The demo runs on a VPS, not localhost. |
| 5 Dec | The roadmap goes small sellers → individual influencers → influencer agencies → a B2B panel with local deployment ([roadmap](roadmap.md)). |
| 5 Dec | The deck is rebuilt from a study of winning decks ([MET-18](https://linear.app/meta26isik/issue/MET-18)), not from the draft in `pitch.md`. |
| 6 Dec | The web app allows 2,000 checks a day for everyone, and `/karsilastir` stays linked from the landing page ([MET-59](https://linear.app/meta26isik/issue/MET-59)). |
| 6 Dec | A post made under a brand deal is not asked the seller's price questions. Its discount is judged from the ad alone ([MET-59](https://linear.app/meta26isik/issue/MET-59)). |
| 6 Dec | Marketplace integration is on the roadmap: store platforms with app stores first (ikas, Shopier, Ticimax), then Trendyol and Hepsiburada ([roadmap](roadmap.md#marketplace-integration)). |
| 6 Dec | The paid pilot sells posts, not credits ([pricing](#pricing-for-the-paid-pilot-met-67), [MET-67](https://linear.app/meta26isik/issue/MET-67)). Pack validity and the Esnaf price stay open. |
| 6 Dec | Seller accounts ([MET-31](https://linear.app/meta26isik/issue/MET-31)) stay off main until after the submission. After the 10:00 freeze, only fixes merge. |
