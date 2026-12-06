# Plan: under 1% error on every ad format

Written 4 December 2026. This is a proposal, not a team decision. It builds on the [model comparison and V3 handoff](model-comparison.md) and touches [MET-37](https://linear.app/meta26isik/issue/MET-37), [MET-16](https://linear.app/meta26isik/issue/MET-16), [MET-35](https://linear.app/meta26isik/issue/MET-35) and [MET-36](https://linear.app/meta26isik/issue/MET-36).

## Summary

No current model is near 1% error on any rule. V2's error ranges from 2.6% (undisclosed advertising) to 21.5% (substantiation), and on two rules it is within half a point of always giving the majority answer.

A better adapter trained on the same data will not close this gap. The Board labels cannot be predicted to 1% from the text we show the model, the test set is too small to demonstrate 1%, and nothing yet measures images or video.

The plan has three parts:

1. Redefine the target as a guarantee on the decisions the system makes on its own, with human review for the rest.
2. Replace the single yes/no per rule family with narrow checks on facts read from the ad.
3. Build the labelled real-ad data needed to certify each check on each format.

## Update: the reply is now a chat message

The product has moved to small sellers who share a post or a draft in an Instagram DM and get a reply with fixes and a fixed image. That changes what the decision is for. It does not remove the need for one.

- **The targets become three:** clean posts that get a needless fix, breaches the reply does not mention, and fixed versions that still breach.
- **Escalate becomes a question in the chat.** Missing records, such as price history or whether a post is paid, are asked for in the DM.
- **V1 or V2 keeps a place as a gate and a re-check, not as a verdict.** The [model benchmark](model-benchmark.md) ran on 5 December. An adapter ranks a violating draft post above its fix in 30 of 31 pairs, against 21 for the base model. Against the ads the Board cleared, its per-rule scores are level with the base model's.
- **The per-rule AUROCs below mostly measure topic.** Their comparison group is every decision without that violation, and most of those broke a different rule. Each check also needs a score against cleared ads and on before-and-after pairs.

The measurements and the data sizes below still apply. Read "sent to review" as "asks the seller or a lawyer".

## Where the models are now

All numbers measure agreement with the Board's findings on meetings 370–374. The inputs are the Board's descriptions, which contain those findings.

**Plain error.** Share of test rows where the calibrated probability falls on the wrong side of 0.5.

| Rule | Rows | Always answer the majority | Frozen base | V1 LoRA | V2 LoRA |
| --- | ---: | ---: | ---: | ---: | ---: |
| General | 621 | 14.0% | 14.0% | 14.7% | 13.5% |
| Undisclosed advertising | 620 | 7.3% | 7.3% | 3.9% | 2.6% |
| Discounts and pricing | 620 | 18.7% | 11.5% | 9.1% | 9.7% |
| Substantiation | 620 | 42.6% | 40.6% | 22.5% | 21.5% |
| Presentation | 620 | 18.2% | 18.2% | 18.6% | 17.9% |

The adapters did improve ranking (general AUROC 0.709 to 0.857). Plain error barely moves on the general and presentation rules because one class dominates.

**Asking V2 for 1%.** Thresholds were set on the calibration split for at most 1% of violations published and 1% of non-violations sent to fix, then applied to test. A non-violation is a cleared case for the general rule and a case the Board did not cite under that rule for the others.

| Rule | Violations published | Non-violations sent to fix | Decided without review |
| --- | ---: | ---: | ---: |
| General | 13/534 (2.4%) | 0/87 | 5.0% |
| Undisclosed advertising | 0/45 | 17/575 (3.0%) | 9.8% |
| Discounts and pricing | 0/116 | 9/504 (1.8%) | 10.3% |
| Substantiation | 1/264 (0.4%) | 12/356 (3.4%) | 30.3% |
| Presentation | 0/113 | 8/507 (1.6%) | 4.2% |

Every rule misses the 1% target in one direction, and 70–96% of cases go to a human. The automated decisions themselves are often wrong: 13 of the 31 general-rule cases V2 published were violations, and 17 of its 61 undisclosed-advertising fixes went to cases the Board did not cite. V1 decides 1.6–27.8% of cases at the same setting and the frozen base 0.5–7.7%.

The four zeros in the table are not successes. A 1% threshold needs at least 99 calibration examples of the class. The calibration split has 36 cleared cases, and 18, 50 and 63 violations for undisclosed advertising, discounts and presentation. Those thresholds could not be set, so the system never takes that action.

For scale: deciding every case with at most 1% misses and 1% false flags needs an AUROC of about 0.9995 under a normal approximation. Today's range is 0.835 to 0.991.

## Why more training on this data will not get there

**The labels cannot be predicted from the inputs.**

- Whether the Board cleared a case often depends on evidence outside the text. A test book claimed "Tamamı video çözümlü". The Board cleared it. V2 gives it a 0.98 probability of violation, and nothing in the text says otherwise.
- For the specialist rules, label 0 means the Board did not cite that article. It does not mean the ad complies. Perfume listings named "Kabe Kokusu" were sanctioned under other articles, so substantiation is labelled 0 while V2 scores it 0.79.
- 34 of the 621 test cases (5.5%) are not ads. They are phone sales, billing disputes and app screens.
- Fixing the citation parser alone changed 55 of 3,721 test labels (1.5%). Parsing noise was above the target before v2, and the remaining noise is unmeasured.

**The test set is too small to show 1%.** With zero errors on *n* cases, the 95% upper bound on the true rate is about 3.84 / (*n* + 3.84).

| Class in the test split | Count | Best provable error rate |
| --- | ---: | ---: |
| Undisclosed-advertising violations | 45 | 7.9% |
| Cleared cases (general rule) | 87 | 4.2% |
| Presentation violations | 113 | 3.3% |
| Discount violations | 116 | 3.2% |
| Substantiation violations | 264 | 1.4% |

**Nothing measures the product task.**

- All 21,927 rows are text. None has an image or a video.
- 89% of Board files are violations. Of the 1,829 files that name Instagram or Facebook, 45 were cleared. Real ad traffic is mostly compliant.
- The visual pilot has eight questions. A score of 8/8 cannot show an error rate below 32%. The 49 collected creatives have no labels yet.
- Glimmer takes text and images. Its model card says video is processed as individual frames and audio is not supported.

## What "under 1%" should mean

A **cell** is one check on one ad format, for example "disclosure label on a Reels video". For each cell, on held-out campaigns and with 95% confidence:

- **Missed violations:** at most 1% of violating ads are published without review.
- **False flags:** at most 1% of compliant ads are sent to fix.
- **Automation rate:** the share decided without a human. Report it next to the two error rates, because it is the lever that trades against them.

A cell that has not passed stays in human review. Overall accuracy is the wrong number: where 1 in 200 ads violates, publishing everything is 99.5% accurate.

## Design changes

### 1. Decide narrow checks, not rule families

"Does this ad breach the presentation rules?" has no single answer a reviewer can verify. Narrow checks do, and many need no judgment.

| Check | Article | Needs | Kind |
| --- | --- | --- | --- |
| "Reklam" or "Tanıtım" plus the advertiser's name, visible without scrolling | 23/A | Caption, first frames, paid-partnership flag | Read, then match |
| Subtitle stays on screen at least 0.25 s per word | 20 | On-screen text with start and end times | Computed |
| Footnote text height at the served size | 19 | Text box height, placement size | Computed |
| Discount arithmetic, dates, stock | 14 | Campaign form | Computed, already in `uyum/discount.py` |
| Footnote removes or contradicts the main promise | 18 | Main promise and footnote text | Model judgment |
| Superlative or proof claim is present | 9 | All text and speech | Model reads the claim |
| That claim is substantiated | 9 | Advertiser's proof file | Records: request it or send to review |

### 2. Split reading from judging

- **Reading** turns any ad into one evidence record: caption fields, on-image text with position and size, on-screen text with timings, speech transcript, landing page content and campaign metadata.
- **Judging** applies the checks to that record and cites the article plus the evidence (a timestamp or a box).

The Board's findings are already written at the level of an evidence record ("the poster said X"). The 4,507 decisions therefore stay useful for training and testing the judging step. They cannot train reading.

### 3. Use review as the error control

Publish only when every applicable check passes with margin. Send to fix only with evidence attached. Everything else goes to review. Signals for stepping back:

- The calibrated score is near a threshold.
- Two independent readers disagree. The pilot shows why this matters: answers from OCR alone were right 3/8 times and from pixels 8/8.
- The computed checks and the Glimmer verdict disagree.
- A check needs a record that was not supplied.

Thresholds are chosen on calibration data to bound each error rate at 1% with confidence, then frozen before test.

### 4. Changes to Glimmer Gate itself

- **Train on pixels with evidence targets.** Neither adapter has seen an image in training. Teach it to report what is written where, across all checks at once.
- **One light head per check.** A linear probe on frozen features is within 0.02–0.06 AUROC of the V2 adapter on four rules and ahead of it on undisclosed advertising (0.989 against 0.975). Heads scale to dozens of checks without dozens of adapter runs.
- **More pixels for small text.** The model allows 4,096 visual tokens per image. The pilot ran at 1,024. Tile and zoom footnotes.
- **A second pass with reasoning** on the uncertain band only, so cost stays close to one forward pass per ad.
- **Video and audio around the model.** Add a Turkish speech-to-text model and a frame-level text tracker. Glimmer judges the assembled record and key frames.

## Formats to cover

| Format | What to ingest beyond a single image |
| --- | --- |
| Single image | Primary text, headline, description, call to action, link |
| Single video (feed, Reels, Stories) | Sampled frames, on-screen text with timings, speech transcript, duration |
| Carousel | Each card with its own headline and link. Check cards alone and together, since a promise on card 1 can be qualified on card 5 |
| Collection and catalog ads | The template plus product feed fields. Prices come from the feed, so check the template and a sample of rendered products |
| Partnership ads | Creator handle, paid-partnership label, the creator's caption |
| Multi-asset ads assembled by Meta | Every asset, and the combinations that can be served |
| Lead forms and click-to-message | Form text or welcome message |
| Landing page | The destination content. 61% of Board files mention a website |
| Placement renders | The same ad is cropped and scaled per placement, so legibility is measured at the served size |

The format list comes from third-party guides and needs checking against Meta's documentation in [MET-15](https://linear.app/meta26isik/issue/MET-15).

## Data programme

### Quality

- Write a labelling guide per check. Two people label independently and an advertising lawyer settles disagreements.
- Track how often trained reviewers disagree. A check where they disagree on more than 1% of ads cannot be automated to 1% and stays in review.
- Label the facts and where they appear, not only the verdict.
- Keep "cannot tell from the creative" as a label.
- Group by advertiser, campaign and variant before splitting.

### Quantity

| Split | Per cell | Why |
| --- | --- | --- |
| Test | 400 violating and 400 compliant if there are zero errors. About 1,600 of each to pass with a true error rate of 0.5% | Certify the 1% claim |
| Calibration | 1,000 of each class. The hard floor is 99 | Set thresholds |
| Train | 5,000 or more, including synthetic pairs | Fit readers and heads |

Compliant ads count for every check at once. A first scope of two checks (disclosure, discounts) on three formats (image, video, carousel) needs about 7,000 test creatives, 4,800 of them compliant, and a calibration set of similar size. Two labels each at two minutes is about 1,000 labelling hours. Today there are 49 unlabelled creatives.

Real violating creatives are the scarce resource. The miss-rate claim is only as strong as their count in test: 100 real violations with zero misses show a rate under 3.7%.

### Sources

The first draft of this list named the Meta Ad Library and matched Board posts as the main sources. The team's research in `docs/small-sellers.md` rules both out at volume, so the list is reordered.

1. **Posts from consenting small sellers.** This is the compliant majority and the actual customer. It needs opt-in consent and a read of Meta's Platform Terms first ([MET-34](https://linear.app/meta26isik/issue/MET-34), [MET-22](https://linear.app/meta26isik/issue/MET-22)).
2. **Minimal pairs.** Edit one breach into or out of a real ad: remove the label, shrink the footnote, shorten a subtitle, drop the pre-discount price. Labels are exact and volume is unlimited. Train and calibrate on them, and report real and synthetic results separately ([MET-24](https://linear.app/meta26isik/issue/MET-24)).
3. **Board cases rebuilt from the ad copy the Board quotes.** 3,883 of 4,507 files have quotes. This gives text that looks like a caption with a Board label ([MET-23](https://linear.app/meta26isik/issue/MET-23)).
4. **Reviewer and seller feedback in production,** plus a random audit of automated decisions. The audit keeps the 1% claim true as ads and rules change.
5. **Older Board bulletins** (before meeting 343) for the judging step, checked against the regulation text in force at the time.

Not usable at volume:

- **Meta Ad Library.** Outside the EU the API returns only political ads, and scraping the website likely breaks Meta's terms.
- **Board files matched to the original post.** Most posts are gone by the time the Board decides. `board_post_checks.csv` lists the few with a link ([MET-25](https://linear.app/meta26isik/issue/MET-25)).

## Order of work

| Phase | Work | Done when |
| --- | --- | --- |
| 0. This weekend | Adopt the target definition. Limit automated decisions in the demo to computed checks (discount form, disclosure label match). Label the 49 creatives and add about 20 short video ads | The pitch states what is measured and what goes to review |
| 1. Reading | Build the evidence record for image, video and carousel. Hand-label at least 1,000 facts (text, price, label, timing) | Each fact type is read correctly at least 99% of the time, or that format stays in review |
| 2. First certified cells | Disclosure and discount checks on image and video, with the data sizes above | Both error rates pass at 1% on held-out campaigns |
| 3. Widen | Subtitle timing and footnote size, then claims with a records workflow. Replace the general-rule classifier as a publish gate with "all certified checks pass" | Each added cell passes or is routed to review |
| 4. Operate | Random audits, drift checks, re-certification after regulation changes such as the July 2026 amendment | Audit error stays under 1% |

## Open questions

- What automation rate makes the product worthwhile if the rest goes to a reviewer?
- Who is the legal adjudicator for labels?
- V3 targets 5% misses and 10% false fixes on the general rule ([MET-37](https://linear.app/meta26isik/issue/MET-37)). That is worth reaching on Board text, and it fits the judging step here. It is a different goal from 1% on real creatives.

## How the numbers were produced

Per rule, a Platt fit on the calibration margins, then `metrics.triage_thresholds(p, y, 0.01, 0.01)`, applied to the test margins. Base and V2 margins come from the V2 full outputs on Drive. V1 margins come from `runs/full/full/` with V2 labels through the join in the model comparison (3,093 rows). Plain error uses a 0.5 cut-off. No threshold was chosen on test.
