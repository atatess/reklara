# Glimmer Gate V3 handoff

Tuna Bayramoğlu owns V3 as a fresh experiment. The frozen base and both full LoRA checkpoints are the comparison systems. V2 had the strongest general-rule ranking and the fewest missed violations at its saved thresholds. V1 ranked cases better on three specialist rules. The team is keeping the real-ad pilot human-reviewed while it collects independent labels. [V3 issue · MET-37](https://linear.app/meta26isik/issue/MET-37) · [GitHub issue #20](https://github.com/tunabayramoglu/YTU-META-2026/issues/20)

## What the three models agreed with

The test descriptions from meetings 370–374 include the Advertising Board's findings. AUROC measures how well the scores rank Board violations above Board clearances. All three columns use the same examples and corrected `board-citations-v2` labels.

| Rule family | Matched rows | Frozen base | V1 LoRA · step 1,300 | V2 LoRA · step 1,200 |
| --- | ---: | ---: | ---: | ---: |
| General | 621 | 0.7086 | 0.8349 | **0.8573** |
| Discounts and pricing | 618 | 0.9319 | **0.9666** | 0.9615 |
| Substantiation | 618 | 0.5830 | **0.8536** | 0.8381 |
| Undisclosed advertising | 618 | 0.9406 | **0.9906** | 0.9749 |
| Presentation | 618 | 0.6204 | 0.8268 | **0.8348** |

To reproduce the comparison, pair V1's archived test JSONL and LoRA margins in their saved order. Do the same for the V2 bundle's test JSONL and its frozen-base and LoRA test margins, filtering to the five evaluated rules first. Join on rule, case ID, medium, ad description, ad text, image and OCR text, treating missing text as empty. The join keys are unique within each run. Use the V2 label for each match. This gives 3,093 matched rule rows from 3,097 in V1 and 3,101 in V2. The original run reports use their own labels and populations. In particular, V1's original substantiation AUROC was 0.827 and its matched AUROC is 0.8536.

## What the general rule would have done

Each system used its own saved calibration and thresholds. There were 534 Board violations and 87 cleared cases. The first two rows use violations as their denominator, the third uses clearances, and the fourth covers everyone.

| General-rule outcome | Frozen base | V1 LoRA | V2 LoRA |
| --- | ---: | ---: | ---: |
| Violation sent to publish | 68 (12.7%) | 79 (14.8%) | **41 (7.7%)** |
| Violation sent to fix | 78 (14.6%) | 308 (57.7%) | 305 (57.1%) |
| Cleared case sent to fix | 3 (3.4%) | 5 (5.7%) | 3 (3.4%) |
| Case sent to human review | 450 (72.5%) | 179 (28.8%) | 238 (38.3%) |

Moving from V1 to V2 would have sent 38 fewer violations to publish and 59 more cases to review. All three missed the 5% target for violations sent to publish. In a separate V2 replay, the general and undisclosed-advertising rules used thresholds from the preceding five meetings. That policy missed 13/534 violations (2.4%), sent 25/87 cleared cases to fix (28.7%, above the 10% target) and referred 170/621 cases for review (27.4%).

## Run records

- **V1 full.** Step 1,300 of 1,846 was selected on dev (AUROC 0.920). The archive includes the adapter and zipped results. The repo snapshot is under `runs/full/full/`, including the original test rows and LoRA margins. [V1 Drive archive](https://drive.google.com/drive/folders/1nb25TzvlqMQQeAw-DK0TSAIjCvYckZlA)
- **V2 full.** The run used 3,140 balanced training rows, 300 grouped dev rows and 2,520 calibration rows. Step 1,200 of 1,570 had the highest dev AUROC (0.948). The final folder contains the selected adapter, 15 numbered checkpoint folders, `decision_config.json`, score arrays, `training.log` and reports. The run root also holds the exact input bundle and a separate 100-step quick run. Use the full adapter for the comparison above. [V2 run and bundle](https://drive.google.com/drive/folders/1PV2m2rd1PIbfkKOgD3w1l-Bglsyq3sPT) · [V2 full outputs](https://drive.google.com/drive/folders/1lr3t_Aaz4puAVxlWhIadITtCgTdKDKTE) · [V2 metrics and policy counts](https://drive.google.com/open?id=1y6s-r-905zTSxdMVCihoZik21HlnYhaV)
- **Proposed training changes.** The saved V2 adapter has rank 16 and alpha 16. Its bundled trainer uses binary cross-entropy on the token margin and AdamW with zero weight decay. Alpha 32, label smoothing and weight decay 0.01 were review suggestions. V3 can test their effects on dev before choosing a recipe.

The V2 engineering review also raised three questions that matter for a fresh implementation.

- **Can images fit the training path?** Image tokens use part of the context window. Record the actual processor output length, image resolution and GPU memory for one forward and backward pass. Compare caption, OCR and pixels before paying for a multimodal fine-tune.
- **Where does a G4 run spend time and memory?** The review proposed length-bucketed batches, selected-layer hooks, SDPA, a fused optimizer and single-GPU placement. Benchmark these on representative text and image inputs. Account for checkpoint transfer time and test recovery from durable storage. Cache identity needs to cover model and adapter revisions, rule text and ordered input content.
- **What evidence can the endpoint decide on?** Disclosure and presentation can often be judged from the creative. Discount history and substantiation can require records. Ask for the missing record when escalating, and scope a publish decision to the checks performed. Preserve GPU request serialization, input validation, temporary-image cleanup and environment-based key handling in a fresh serving path.

## Real Turkish ads and the V3 evaluation

The platform collection started with 33 Turkish-market Google Ads Transparency Center previews and 27 Meta Ad Library previews. Visual inspection kept 49 of 60, excluding broken renders, ambiguous crops, composites, an English ad and duplicate variants. The 49 form a pilot for independent review. Two reviewers assess the creative rules without model predictions, record evidence and reconcile disagreements. Campaigns and advertiser aliases need grouping before splits. [Collection, audit and review form](https://github.com/tunabayramoglu/YTU-META-2026/tree/main/data/ads/platform_tr_20261204) · [Labeling · MET-16](https://linear.app/meta26isik/issue/MET-16)

On eight selected visual-evidence questions, the quantized base and V1 adapter each answered 8/8 from pixels, 3/8 from OCR and 7/8 with both. These questions measure reading details in an image. Independent compliance evaluation is pending. The next comparison uses the same creative IDs for caption, caption plus Turkish OCR, caption plus pixels and all three. Google previews lack a separately captured native caption, so report coverage by platform and compare input combinations where available. [Image pilot · MET-35](https://linear.app/meta26isik/issue/MET-35)

For V3, choose architecture and checkpoint on development data, choose thresholds on calibration data, then freeze the policy before evaluating fresh campaigns. Report per-rule ranking and calibration alongside missed violations, cleared cases sent to fix and human review workload. Keep cases that need price history or substantiation records identifiable in the evaluation. Use the independent campaign results to decide whether V3 can take on more of the review. [General-rule policy · MET-17](https://linear.app/meta26isik/issue/MET-17) · [Fresh campaigns · MET-36](https://linear.app/meta26isik/issue/MET-36)
