# Benchmark: do we need a decision model?

Written 4 December 2026 as a proposal with a protocol, and run on 5 December. The recommendation and the results come first. The protocol after them is as it stood before the run. It follows the move to small sellers and Instagram DMs in `docs/small-sellers.md` (on `main`) and extends the [accuracy plan](accuracy-plan.md).

## The question

The reply is now a chat message: what is wrong, how to fix it, a corrected caption and a fixed image from Muse Image. A bare publish, fix or escalate is not what a seller wants in a DM.

So two things need settling:

1. Which model setup writes the best reply in a time a DM can bear?
2. Is a separate decision model (V1 or V2) part of that setup?

## Recommendation

Written 5 December 2026, after the run. Numbers on Board decisions measure agreement with the Board's findings. Numbers on draft posts come from 82 posts written for this benchmark and labelled by one person. None of this is accuracy on real seller posts.

> **Update, 5 December afternoon ([MET-45](https://linear.app/meta26isik/issue/MET-45)).** Hosted models on OpenRouter change the speed argument below. Muse Spark 1.2 and 1.3 Contributor at minimal or low effort match base-with-thinking on draft posts in about 4 s, with no adapter and no threshold. The retrieved decisions still add nothing. See [Follow-up: hosted models with retrieval](#follow-up-hosted-models-with-retrieval-met-45). The recommendation below is kept as written.

**Short answers**

1. **Which setup writes the best reply in time?** Computed checks with templates wherever a check exists. For the rest, an adapter verdict in 3 seconds, then a base-model reply only on the rules it flags. Thinking stays out of the live path.
2. **Is a decision model part of it?** Only for speed. With thinking, the base model separates draft posts as well as the adapters, and better on discounts, at about 50 s a rule check against 1.5 s. Inside a 15-second budget an adapter is the gate and the re-check. Its yes or no is not a verdict on whether an ad complies.
3. **What decides between the two?** The time a DM can take. At 15 to 20 seconds the setup is checks, the V1 gate and a reply without thinking. At a minute it is checks and one thinking reply, with no adapter. The setup below builds the first and keeps the second as a "look closer" pass. Faster hosting moves that line. The thinking reply is about 620 generated tokens, so it fits 15 to 20 seconds at 35 to 45 tokens a second for one request, against the 9.8 measured on the A100.

**What the results support**

- **Ask the seller for the facts, then compute.** On draft posts the computed checks with the seller's answers find 28 of 31 planted issues, flag none of the 51 fixed and clean posts, and 21 of 23 corrected captions pass. That is an upper bound, since those posts were written to pass the checks. On Board decisions with only the ad's own words, no arm tells a served-rule violation from a cleared ad: on test the base reply raises an issue on 25 of 62 violations and 6 of 62 cleared ads, and thinking raises both.
- **Keep an adapter as the gate in front of the model-written reply.** On draft posts V1 and V2 rank the violating version above its fix in 30 of 31 pairs, against 21 for the base model. With the V1 gate in front, the base reply's false alarms on fixed and clean posts fall from 22 of 51 to 8, it still finds 27 of 31 planted issues, and 31 of 82 posts need no generation. The base model with thinking ranks 31 of 31 and needs no threshold, and with thinking the adapters do no better than it. So what the adapter adds is speed: 3 s a post against about 90 s.
- **Do not present the adapter's yes or no as a compliance verdict.** On Board decisions its per-rule scores mostly tell the topic of the ad. Against the ads the Board cleared, V1 and V2 are within 0.05 AUROC of the base model on all three served rules, on calibration and on test. On test their own yes fires on at least one served rule for 41 and 39 of the 62 cleared ads. Thresholds set on Board data flag every fixed draft post.
- **Use V1 for now.** V1 and V2 are level on Board decisions. V1 is the better gate on draft posts, keeping 27 found issues against 23. With 31 pairs that is a tie-break and not a finding.
- **The base model writes the reply with thinking off.** Thinking removes false alarms: 22, 16, 8 and 4 of 51 at caps of 0, 160, 256 and 512 tokens, for 20, 27, 33 and 60 seconds a reply. The gate gets to 8 by adding 3 seconds. Thinking at 512 tokens is the best single model measured, with 31 of 31 issues found, and fits a "look closer" request, not the first answer.
- **Keep retrieved decisions out of the prompt.** They do not help a yes or no. In the reply they cut clean posts flagged from 6 of 20 to 2, which the gate does better, and the reply finds fewer issues, 22 against 28. With thinking they double the false alarms, 8 of 51 against 4. Retrieval cannot re-check a fix (12 of 31 pairs). Use it to show the closest decision ([MET-21](https://linear.app/meta26isik/issue/MET-21)) and to route by topic: averaged with the probe it matches the adapters against every other ad, with no fine-tuning.
- **Presentation has no working check.** Against cleared ads the adapters score 0.53 to 0.59 on both splits. The best scorer, probe plus retrieval, reaches 0.70 on test after 0.47 on calibration. The draft set has one presentation pair. Leave the rule out of automatic verdicts.

On this draft set the checks do most of the work. Run together, the checks settle 28 posts, V1 flags 3 more for a written reply, and 51 get "no problem found". That finds 29 of 31 issues with 1 false alarm. Real posts will leave more to the adapter and the reply than these do.

**Setup to build**

1. Route rules from cheap cues (MET-7). The retrieval vote can back this up without a GPU.
2. Ask for the missing facts in chat and run the computed checks: the discount form, and the disclosure label match. When a check finds something, its template is the reply.
3. Where the checks find nothing, V1 scores undisclosed advertising on the caption and the image, about 1.5 s per rule. On that rule it flags 14 of 15 violating posts, 1 of 15 fixed ones and 1 of 6 clean ones. Discounts stay with the checks, because V1 still flags 7 of 15 fixed discount posts.
4. For a flagged rule the base model writes the reply JSON for that rule only, thinking off, streamed. One rule takes about 15 s on the A100.
5. Templates render the DM and the corrected caption ([MET-20](https://linear.app/meta26isik/issue/MET-20)). A slot such as a price stays open until the seller fills it. The model never states a fact the post does not show.
6. Re-check the corrected version before sending: the computed checks again, and V1's score has to fall below the original's.
7. Muse Image edits the image only when the breach is in the image. Read the edited image back and re-check it the same way.
8. Offer "look closer" as a second pass with thinking at 512 tokens. It takes about a minute, finds 31 of 31 planted issues with 4 false alarms of 51, and needs no adapter.

**How the decision rules came out**

| Rule | Outcome |
| --- | --- |
| 1. An adapter stays | Passes as written: on calibration V2 is 0.16 and 0.10 AUROC above the best of base, probe and base with retrieval on two served rules. That margin is topic and not compliance (Stage 1 split, confirmed in Stage 4). The adapter stays on the draft-post evidence: 30 of 31 pairs, against 27 for the probe and 21 for base. Base with thinking ranks 31 of 31, so the adapter's place rests on its 3 s |
| 2. Thinking for the reply | Quality passes at 512 tokens, where false alarms fall from 22 to 4. Time fails, 60 s against 15 s. Not in the live path |
| 3. A gate in front of the reply | Fires. The reply alone flags 6 of 20 clean posts and either adapter gate brings that to 1 |
| 4. Retrieved decisions in the reply | Fails on issues found, 22 against 28. With thinking, 30 against 31 and twice the false alarms. The blind pick has not been rated. Retrieval stays for display |
| 5. Time budget | The verdict passes at 3 s. A one-rule reply takes about 15 s on the A100 and a two-rule reply 20 s, so the fix text is at or over budget. The serving GPU was not measured |

**For V3 and the next evaluation**

- Report each rule against cleared ads and on before-and-after pairs, not only against every other decision. Per-rule AUROC as we compute it now rewards spotting the topic.
- Train on compliant counterparts of the same topic: fixed versions and cleared ads, as captions and images. Board violations alone teach topic.
- Try the base model with thinking as the teacher. Its verdicts tell a fixed draft post from the original, discounts included, so they could label compliant counterparts for a fast adapter. This is untested.
- Set gate thresholds on posts like the ones the gate will see. Real seller posts ([MET-22](https://linear.app/meta26isik/issue/MET-22)) are the set for that.

**Not settled**

- No person has rated the replies. The sheet is at `scripts/bench/results/rating_sheet.csv`, and rules 2 and 4 each have a blind-pick clause.
- Every timing is from a Colab A100. Colab had no G4 that night. Batched rule checks and a merged adapter were timed afterwards, and the notes under the Stage 3 timing table have the numbers. A G4, a serving engine and 4-bit weights were not timed for replies, and one of them would have to reach 35 to 45 generated tokens a second before the thinking reply fits a DM.
- The draft posts are synthetic and their labels have had no second check. The combined setup was put together after seeing results on the same posts.
- Muse Image edits were not run, so the 60-second image budget is untested.

## Follow-up: hosted models with retrieval (MET-45)

Run on 5 December 2026, after the stages below. The question was whether a hosted model given retrieved Board decisions (API + RAG) beats the fine-tuned adapters, and at which reasoning effort. Scripts and raw outputs: `scripts/bench/api_rag.py` and `scripts/bench/results/api_rag/`. `python scripts/bench/api_rag.py score` rebuilds every table here without network access. The spend was about $6.40.

**Setup**

- Five models on OpenRouter, at every reasoning effort each offers: Muse Glimmer 30B (low to xhigh), Muse Ember (minimal to max), Muse Spark 1.2 Contributor (minimal to xhigh), Muse Spark 1.3 Contributor (minimal to max) and Qwen4 35B A3B (none to xhigh). That makes 25 settings.
- One call per post or decision. It holds the rule cards for every rule checked, the five retrieved decisions the C2 and C3 arms used, and the post with its image, or the ad's own words for Board decisions. The model returns a probability from 0 to 100 and a yes or no for each rule. AUROC uses the probability; the "flagged" counts use the yes or no, with no threshold set.
- Sets: the 82 draft posts, and 106 calibration decisions with the ad's own words: all 30 cleared, all 16 undisclosed-advertising violations, and 30 each with a discount or a presentation violation. The V1, V2 and base rows are the Stage 1 and Stage 3 scores for the same rows. One setting per model was chosen on these sets and run once on 162 test decisions: all 62 cleared, plus served-rule violations.
- The prompt was changed once after a 3-item pilot, asking for shorter reasons. Glimmer cut some replies off mid-JSON, so complete rule entries are read from partial replies. No reply in the final run failed to parse.

**Draft posts.** A pair is right when the violating version gets the higher probability on its planted rule. "Caught" and "flagged" use each model's own yes or no.

| Setting | Pairs right | AUROC disclosure | AUROC discounts | Caught | Fixed posts flagged | Clean posts flagged | Median s (95th) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 (Stage 3) | 30/31 | 0.994 | 0.890 | own yes: 31/31 | own yes: 20/31 | own yes: 9/20 | 1.5 a rule, A100 |
| V2 (Stage 3) | 30/31 | 0.968 | 0.806 | | | | |
| Base with thinking, local (Stage 3) | 31/31 | 0.976 | 0.994 | 28/31 | 4/31 | 0/20 | about 104 a post |
| Glimmer 30B, low | 28/31 | 0.960 | 0.967 | 28/31 | 5/31 | 1/20 | 5.6 (17) |
| Glimmer 30B, medium | **31/31** | **1.000** | 0.973 | 30/31 | 4/31 | 1/20 | 9.2 (16) |
| Glimmer 30B, high | 29/31 | 0.973 | 0.955 | 30/31 | 7/31 | 3/20 | 13.7 (22) |
| Glimmer 30B, xhigh | 29/31 | 0.973 | 0.947 | 30/31 | 6/31 | 0/20 | 14.5 (26) |
| Ember, minimal | 29/31 | 0.978 | **1.000** | 29/31 | 2/31 | 0/20 | 2.8 (7) |
| Ember, low | **31/31** | 0.994 | 0.999 | 29/31 | 2/31 | 0/20 | 4.1 (9) |
| Ember, medium | 30/31 | 0.994 | 0.990 | 26/31 | 1/31 | 0/20 | 5.1 (10) |
| Ember, high | 30/31 | 0.995 | 0.988 | 28/31 | 1/31 | 0/20 | 6.7 (15) |
| Ember, xhigh | **31/31** | 0.981 | 0.994 | 27/31 | 1/31 | 0/20 | 6.6 (17) |
| Ember, max | 29/31 | 0.970 | 0.991 | 27/31 | 1/31 | 0/20 | 8.8 (30) |
| Spark 1.2, minimal | **31/31** | 0.978 | **1.000** | 29/31 | **0/31** | 0/20 | 3.8 (8) |
| Spark 1.2, low | **31/31** | 0.970 | **1.000** | 29/31 | 1/31 | 0/20 | 6.2 (14) |
| Spark 1.2, medium | 30/31 | 0.970 | **1.000** | 29/31 | **0/31** | 0/20 | 9.1 (19) |
| Spark 1.2, high | **31/31** | 0.986 | 0.999 | 27/31 | 2/31 | 0/20 | 10.6 (24) |
| Spark 1.2, xhigh | 30/31 | 0.968 | **1.000** | 29/31 | **0/31** | 0/20 | 7.9 (26) |
| Spark 1.3, minimal | 29/31 | 0.965 | 0.999 | 29/31 | 1/31 | 0/20 | 3.9 (7) |
| Spark 1.3, low | 30/31 | **1.000** | **1.000** | **31/31** | 1/31 | 0/20 | 6.1 (12) |
| Spark 1.3, medium | 30/31 | 0.995 | **1.000** | 29/31 | 1/31 | 0/20 | 8.6 (20) |
| Spark 1.3, high | 29/31 | 0.981 | **1.000** | 28/31 | 1/31 | 0/20 | 9.4 (20) |
| Spark 1.3, xhigh | 29/31 | **1.000** | 0.991 | 30/31 | 1/31 | 0/20 | 11.7 (35) |
| Spark 1.3, max | 29/31 | 0.960 | 0.999 | 29/31 | 1/31 | 0/20 | 11.8 (34) |
| Qwen4 35B, none | 28/31 | 0.943 | 0.895 | 16/31 | 2/31 | 0/20 | 1.9 (126) |
| Qwen4 35B, low | 30/31 | 0.962 | 0.959 | 22/31 | 2/31 | 0/20 | 2.8 (51) |
| Qwen4 35B, high | **31/31** | 0.967 | 0.977 | 21/31 | 1/31 | 0/20 | 3.7 (232) |
| Qwen4 35B, xhigh | 30/31 | 0.979 | 0.998 | 25/31 | **0/31** | 0/20 | 4.7 (134) |

The hosted timings are per post, covering both routed rules, over all calls made for that setting. The Stage 3 rows are from the A100. V1's own yes is a margin above 0. The base-with-thinking counts are Stage 3's, read from its written verdict; `api_rag.py score` reads its margin instead and gets 27/31 and 3/31.

- **Every hosted model matches V1 and V2 on pairs and beats them on discounts.** It is the step Stage 3 found only with thinking: telling a discount post from its fix, which differs by a number or a date.
- **Their own yes or no is usable without a threshold.** Spark 1.2 and 1.3 and Ember flag at most 2 of the 51 fixed and clean posts. V1 at its own yes or no flags 29 of 51.
- **They match the local base model with thinking, more than 20 times faster.** That was the best single setup in Stage 3. On a DM budget of 15 seconds, Spark and Ember at minimal or low fit at the 95th percentile.
- **Glimmer 30B on OpenRouter is the weakest hosted model**, and its best effort is medium. This is the same base model as V1 and V2, served with reasoning on.
- **Qwen4's slowest calls took 50 to 230 s.** That looks like provider queueing. It would need a pinned provider before it could serve a DM.

**Board decisions, calibration meetings 365–369, ad's own words.** AUROC against every other decision / against cleared ads. "Own yes" counts posts with a yes on any served rule.

| Setting | General | Undisclosed advertising | Discounts | Presentation | Substantiation | Own yes: cleared / served-rule violations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base (Stage 1) | 0.67 | 0.98 / 0.97 | 0.80 / 0.74 | 0.55 / 0.60 | 0.60 / 0.67 | 1/30, 7/76 |
| V1 (Stage 1) | 0.70 | 0.99 / 0.99 | 0.81 / 0.73 | 0.64 / 0.57 | 0.75 / 0.73 | 22/30, 57/76 |
| V2 (Stage 1) | 0.73 | 0.99 / 0.99 | 0.80 / 0.73 | 0.69 / 0.61 | 0.75 / 0.71 | 24/30, 58/76 |
| Glimmer 30B, medium | 0.61 | 0.88 / 0.90 | 0.73 / 0.68 | 0.57 / 0.56 | 0.71 / 0.69 | 12/30, 35/76 |
| Ember, medium | 0.70 | 0.99 / 0.99 | 0.73 / 0.69 | 0.59 / 0.62 | 0.67 / 0.67 | 10/30, 37/76 |
| Spark 1.2, minimal | 0.69 | 0.99 / 0.99 | 0.77 / 0.70 | 0.51 / 0.54 | 0.66 / 0.67 | 11/30, 39/76 |
| Spark 1.2, high | 0.71 | 1.00 / 1.00 | 0.76 / 0.70 | 0.54 / 0.61 | 0.70 / 0.72 | 11/30, 39/76 |
| Spark 1.3, low | 0.67 | 0.97 / 0.97 | 0.72 / 0.66 | 0.53 / 0.55 | 0.73 / 0.73 | 10/30, 40/76 |
| Spark 1.3, max | 0.67 | 0.94 / 0.95 | 0.74 / 0.69 | 0.60 / 0.62 | 0.73 / 0.73 | 9/30, 39/76 |
| Qwen4 35B, xhigh | 0.68 | 0.99 / 1.00 | 0.81 / 0.75 | 0.52 / 0.58 | 0.75 / 0.72 | 9/30, 36/76 |

All 25 settings are in `scripts/bench/results/api_rag/summary_calib.json`. Across them the general rule ranges from 0.61 to 0.71, and presentation against cleared ads from 0.47 to 0.64.

**Test meetings 370–374**, once per model at the setting chosen above. There are 162 decisions, 62 of them cleared. AUROC is against every other decision / against cleared ads. The V1, V2 and base rows are the Stage 4 scores for the same decisions. Stage 4 has no substantiation scores.

| Setting | General | Undisclosed advertising | Discounts | Presentation | Substantiation | Own yes: cleared / served-rule violations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base (Stage 4) | 0.47 | 0.96 / 0.97 | 0.87 / 0.81 | 0.63 / 0.56 | | 1/62, 11/100 |
| V1 (Stage 4) | 0.63 | 1.00 / 1.00 | 0.91 / 0.85 | 0.72 / 0.63 | | 41/62, 88/100 |
| V2 (Stage 4) | 0.65 | 0.96 / 0.96 | 0.91 / 0.86 | 0.72 / 0.63 | | 39/62, 88/100 |
| Glimmer 30B, medium | 0.60 | 0.80 / 0.82 | 0.84 / 0.80 | 0.69 / 0.71 | 0.71 / 0.70 | 14/62, 47/100 |
| Ember, low | 0.58 | 0.85 / 0.85 | 0.80 / 0.76 | 0.65 / 0.66 | 0.69 / 0.67 | 12/62, 43/100 |
| Spark 1.2, minimal | 0.67 | 0.98 / 0.99 | 0.85 / 0.82 | 0.70 / 0.69 | 0.74 / 0.73 | 14/62, 57/100 |
| Spark 1.3, low | 0.62 | 0.97 / 0.97 | 0.84 / 0.81 | 0.66 / 0.64 | 0.74 / 0.71 | 13/62, 48/100 |
| Qwen4 35B, xhigh | 0.59 | 1.00 / 0.99 | 0.84 / 0.80 | 0.62 / 0.61 | 0.70 / 0.66 | 10/62, 42/100 |

- **On ranking, the hosted models are level with the adapters.** V1 and V2 lead on discounts by 0.04 against cleared ads, and Spark 1.2 and Glimmer lead on presentation by 0.06 to 0.08. With 62 cleared ads each value is uncertain by about ±0.07.
- **Their own yes or no separates better.** Spark 1.2 flags 23% of cleared ads and 57% of served-rule violations. V1 flags 66% and 88%. Neither works as a verdict from the ad's own words, which is the Stage 4 finding again: many Board findings rest on facts the ad copy does not show.

**Reasoning effort.** Higher effort does not buy accuracy on these sets, except for Qwen4. Spark and Ember reach their best draft-post results at minimal or low effort. Their median time rises from about 3 to 4 s to 8 to 12 s at the top effort. Qwen4 goes from catching 16 of 31 planted issues with no reasoning to 25 at xhigh. Glimmer is best at medium.

**Retrieved decisions.** The three leading settings were run again with the decisions left out (`--norag`).

| Setting | Pairs right | Caught | Fixed / clean flagged | General, calibration | Discounts vs cleared, calibration | Cost per call |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spark 1.2 minimal, with decisions | 31/31 | 29/31 | 0/31, 0/20 | 0.69 | 0.70 | $0.0004 |
| Spark 1.2 minimal, without | 31/31 | 31/31 | 0/31, 0/20 | 0.68 | 0.68 | $0.0003 |
| Spark 1.3 low, with decisions | 30/31 | 31/31 | 1/31, 0/20 | 0.67 | 0.66 | $0.0007 |
| Spark 1.3 low, without | 30/31 | 31/31 | 1/31, 0/20 | 0.63 | 0.70 | $0.0005 |
| Ember low, with decisions | 31/31 | 29/31 | 2/31, 0/20 | 0.64 | 0.67 | $0.0007 |
| Ember low, without | 30/31 | 29/31 | 1/31, 0/20 | 0.56 | 0.65 | $0.0006 |

The cost per call is the setting's total spend divided by its calls.

- **The decisions do not help these models either.** Draft-post results are the same without them, and the Board differences are within noise with 30 cleared ads. That matches Stage 1 and rule 4. They roughly double the prompt.

**Memory check.** Ember and Qwen4 were released after the test meetings and could have read the bulletins. 30 violating and 30 cleared test decisions were sent with only the meeting, date, file number and respondent.

- **Allowed to say "don't know":** every model said it for all 60.
- **Made to choose:** they were right on 31 to 33 of 60, which is chance. Spark 1.2 answered only 8. No model named an article the Board cited.

**What this changes**

- A hosted Spark at minimal or low effort does what Stage 3 needed thinking for, inside the DM budget, for under $0.001 a post. It could replace both the V1 gate and the base-model reply verdict. The computed checks still come first.
- The adapters' remaining edge is ranking discounts on Board decisions, by 0.04, which is within noise.
- Before deciding:
  - Run the setup on real seller posts ([MET-22](https://linear.app/meta26isik/issue/MET-22)).
  - Read the Contributor tier's data terms ([MET-34](https://linear.app/meta26isik/issue/MET-34)).
  - Time the hosted reply, not only the verdict.
  - Repeat the draft-post run with a fresh set, since this one has been used to choose settings.

**What a retrieval system would need to help.** [MET-46](rag.md) built and tested all seven parts for Muse Ember. The law in the prompt and retrieval for explanations held up on test. Retrieved decisions in the verdict did not. The nearest-decision retrieval tested here and in Stages 1 to 3 finds decisions on the same topic, not the same facts, and 79% of what it returns are violations. A version worth testing would:

1. Put the regulation in the prompt instead of retrieving it. It is 41 articles and about 52,000 characters, and with prompt caching it adds little to the cost. Add the Board's published guidelines on influencers, discounts and health claims, and Law 6502. Tag each article with the date it took effect, so the 1 July 2026 amendment applies only to later ads ([MET-26](https://linear.app/meta26isik/issue/MET-26)).
2. Index decisions by fact pattern. One extraction pass over the 4,507 decisions records the article, the fact pattern (for example "influencer story, brand tag only, no 'Reklam' label"), the outcome and what decided it. A Spark-class model would cost roughly $1 to $2.
3. Read the post's claims first, then retrieve for each claim the closest violation and the closest cleared or fixed case.
4. Add compliant examples: cleared decisions, fixed draft versions and consenting sellers' posts. The decisions alone are 89% violations.
5. Combine keyword search, a multilingual embedding model and a reranker. 4,507 documents need no vector database.
6. Use retrieval to cite and explain ([MET-21](https://linear.app/meta26isik/issue/MET-21)), not for the yes or no, until it beats leaving it out on before-and-after pairs.
7. Score the retriever on its own: how often a decision with the same article and fact pattern is in the top 5. When evaluating, index only training decisions, grouped by a corrected advertiser key (below).

**Leak audit of V1 and V2.** `python scripts/bench/leak_audit.py` writes `scripts/bench/results/leak_audit.json`.

- **Clean on IDs and text.** No case ID, advertiser group or Board file number is shared across train, calibration and test, for V1 or V2. No exact duplicate ad text is shared either. The closest test-to-train pair by character 4- and 5-gram TF-IDF similarity scores 0.62; a duplicate would score above 0.8.
- **Advertisers do cross splits.** `advertiser_key` in `uyum/dataset.py` misses "A. Ş." with a space, abbreviations such as "Hizm." and names in brackets. Under a stricter key, 29 of the 621 V2 test decisions (31 for V1), from 14 advertisers, share an advertiser with training. Examples are EHM Mağazacılık, Yeni Mağazacılık, TT Mobil, Ebebek and Migros.
- **This does not inflate the results.** Removing those decisions changes test AUROC by −0.003 to +0.009 for V1, V2 and the frozen base. The shared advertisers are large retailers with mixed outcomes, and they are harder than average.
- **V2 chose its step on 300 grouped dev rows held out from training.** V1 logged a held-out AUROC of 0.920 at its selected step. Its pooled test AUROC is 0.894 and its calibration AUROC 0.918, so it did not select on test. Its notebook is not archived, so the dev set cannot be confirmed.
- **Fix the key before cutting V3 splits** ([MET-37](https://linear.app/meta26isik/issue/MET-37)). Fixing it changes which decisions are dropped, so V1 and V2 numbers would need recomputing to compare.

## Results

Run on 5 December 2026 on a Colab A100 (80 GB), full-precision weights. Colab had no G4 that night, so every timing here is for the A100. Scripts, jobs and scored outputs are in `scripts/bench/`. The run used the code and data at commit `9ff70ce`. Main has since corrected the fine in 16 cases of `data/cases.jsonl`, which the benchmark does not read. The exact bundle, `bundle-1c709b0fe241.zip`, and the raw model outputs are in the Drive folder `uyum_runs/bench-1205`. The protocol further down was written before the run and is unchanged, apart from the changes listed under each stage.

### Stage 1. Verdicts on the ad's own words

Calibration meetings 365–369, 437 decisions, thinking off. The prompt holds the medium, the description and the ad copy the Board quotes. It holds none of the Board's findings. The table gives AUROC against the Board's labels with a 95% bootstrap interval. Served rules are marked \*.

| Rule (violations/other ads) | Base | Probe on base | Base + retrieved decisions | V1 | V2 | Retrieval vote |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Undisclosed advertising \* (16/421) | 0.729 (0.63–0.81) | 0.814 (0.69–0.91) | 0.724 (0.63–0.81) | 0.950 (0.89–0.99) | 0.973 (0.94–0.99) | **0.985** (0.97–0.99) |
| Discounts and pricing \* (44/393) | 0.876 (0.82–0.93) | 0.909 (0.86–0.95) | 0.863 (0.81–0.91) | 0.932 (0.89–0.96) | **0.938** (0.90–0.97) | 0.914 (0.86–0.96) |
| Presentation \* (61/376) | 0.556 (0.48–0.63) | 0.757 (0.70–0.81) | 0.536 (0.46–0.61) | 0.854 (0.81–0.89) | **0.862** (0.82–0.90) | 0.780 (0.72–0.84) |
| Substantiation (156/281) | 0.548 (0.49–0.61) | 0.709 (0.66–0.76) | 0.530 (0.47–0.59) | 0.819 (0.78–0.86) | **0.860** (0.83–0.89) | 0.848 (0.81–0.88) |
| General (407/30) | 0.765 (0.67–0.85) | 0.650 (0.55–0.75) | 0.821 (0.76–0.88) | 0.870 (0.83–0.91) | **0.876** (0.83–0.92) | 0.802 (0.71–0.88) |

- **The adapters carry over to the ad's own words.** Against the findings prompts on the same meetings (504 decisions there, 437 here), V2 loses 0.01 to 0.03 per rule and V1 0.02 to 0.08. I expected them to lose most of their lead. The base model loses 0.15 on undisclosed advertising.
- **Decision rule 1 keeps the adapters as written, and the split below shows the rule measured the wrong thing.** V2 beats the best of base, probe and base with retrieved decisions by 0.158 on undisclosed advertising (interval 0.06 to 0.28) and by 0.105 on presentation (0.04 to 0.17). On discounts the gap is 0.029. V1 is behind V2 on every rule, by up to 0.04.
- **Retrieved decisions in the prompt do not help a yes or no.** The base model scores the same or slightly worse with five decisions in front of it, and each check takes twice as long.
- **The retrieval vote needs no GPU and matches V2 on undisclosed advertising and substantiation.** It trails V2 on presentation by 0.08. Stage 3 tests whether it can tell a fixed post from the original.
- **The probe did not transfer as well as the adapters.** It was fitted on findings prompts and falls below the base model on the general rule.

With the threshold set to keep 90% of calibration violations (measured in sample), the share of the other ads each scorer still holds is:

| Rule | Base | Probe | V1 | V2 | Retrieval vote |
| --- | ---: | ---: | ---: | ---: | ---: |
| Undisclosed advertising | 55% | 66% | 18% | 10% | 5% |
| Discounts and pricing | 33% | 23% | 11% | 10% | 21% |
| Presentation | 81% | 56% | 31% | 34% | 100% |

**What the per-rule scores measure.** This split was added after Stage 3, when the adapters turned out to flag most of the ads the Board cleared. In the table above, the "other ads" for a rule are every decision without that violation. Only 30 of them are ads the Board cleared. The rest broke a different rule, and most of those are not about discounts or disclosure at all. Scoring the two groups separately:

| Rule | Against | Violations/others | Base | V1 | V2 | Retrieval vote |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Undisclosed advertising | ads that broke another rule | 16/391 | 0.711 | 0.947 | 0.971 | 0.984 |
| | ads the Board cleared | 16/30 | 0.970 | 0.990 | 0.990 | 1.000 |
| Discounts and pricing | ads that broke another rule | 44/363 | 0.888 | 0.948 | 0.954 | 0.926 |
| | ads the Board cleared | 44/30 | 0.736 | 0.730 | 0.735 | 0.776 |
| Presentation | ads that broke another rule | 61/346 | 0.554 | 0.882 | 0.887 | 0.803 |
| | ads the Board cleared | 61/30 | 0.574 | 0.531 | 0.575 | 0.511 |
| General | ads the Board cleared | 407/30 | 0.765 | 0.870 | 0.876 | 0.802 |

- **The per-rule scores mostly tell which topic an ad is about.** The adapters' lead over the base model is against ads that broke a different rule. Against cleared ads V2 minus base is +0.02 on undisclosed advertising, 0.00 on discounts and 0.00 on presentation, with intervals of up to ±0.14.
- **Undisclosed advertising looks solved against cleared ads only because none of the 30 cleared ads is an influencer post.** Every scorer separates them, the retrieval vote perfectly.
- **The general rule is the one score that separates violating from cleared ads**, and there the adapters lead the base model by 0.11 (interval +0.05 to +0.18). The lead comes from violations we do not serve, such as health claims. For the 100 decisions with a served-rule violation, the general rule scores 0.67 for base, 0.69 for V1 and 0.71 for V2 against the cleared ads. For the other 307 it scores 0.80, 0.93 and 0.93.
- **Taken at their own yes or no, the adapters flag most cleared ads on some served rule**: 22 of 30 for V1 and 24 of 30 for V2, mainly on presentation (20 of 30 each). On the general rule they flag 3 and 1 of 30, and catch 37 and 18 of the 100 served-rule violations.
- **So on Board decisions, with only the ad's own words, nothing here tells a served-rule violation from a cleared ad.** With 30 cleared ads the intervals are wide. Stage 4 repeats the split on test meetings, which have 62.
- **The earlier results with the Board's findings in the prompt have the same shape.** In the V2 run's own calibration scores (504 decisions, 36 cleared), V2 against cleared ads is level with or below the base model on every per-rule score: 0.991 against 0.998 on undisclosed advertising, 0.854 against 0.880 on discounts, 0.560 against 0.633 on presentation. On the general rule V2 leads, 0.906 against 0.790. The per-rule AUROCs in `docs/status.md` are mostly a measure of topic. Its routing counts use the general rule and count cleared cases directly, so they are not affected. `python scripts/bench/analyze.py findings` reproduces this from the run logs with no GPU.

Timing on the A100, one request at a time, 30 ads, three served rules per ad, prompts of about 1,170 tokens:

| Arm | Per rule check, median / 95th | Per ad, median / 95th | Peak memory |
| --- | ---: | ---: | ---: |
| Base | 0.35 s / 0.39 s | 1.04 s / 1.15 s | 55.7 GB |
| V1 or V2 (adapter not merged) | 0.47 s / 0.52 s | 1.38 s / 1.53 s | 56.7 GB |
| Base + retrieved decisions (2,530 tokens) | 0.74 s / 0.84 s | 2.32 s / 2.53 s | 56.0 GB |
| Retrieval vote | CPU only, milliseconds | | |

Checks: V2's margins on 80 findings rows match the original V2 run (correlation 0.9998). The probe refit reproduces the logged dev AUROC of 0.919. V1's training meetings (343–364) do not overlap the calibration or test meetings.

Added after seeing these numbers, so treat it as a lead and not a result: the plain mean of the probe's probability and the retrieval vote scores 0.956, 0.931 and 0.792 on the three served rules with no training.

### Stage 2. Thinking for verdicts

240 calibration rows (80 per served rule), the ad's own words. Each row was scored twice by the same model: thinking off, and thinking on at reasoning strength medium with a 512-token cap, the margin read at the first answer token.

| Arm | Rule (violations/other ads) | AUROC, thinking off | AUROC, thinking on | Difference (95% interval) | Thinking tokens | Cap hit |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Base | Undisclosed advertising (16/64) | 0.717 | 0.836 | +0.119 (+0.02 to +0.22) | 436 | 30 of 80 |
| Base | Discounts and pricing (40/40) | 0.882 | 0.878 | −0.003 (−0.06 to +0.05) | 341 | 19 of 80 |
| Base | Presentation (40/40) | 0.447 | 0.489 | +0.042 (−0.09 to +0.16) | 418 | 29 of 80 |
| V1 | Undisclosed advertising (16/64) | 0.950 | 0.966 | +0.016 (−0.04 to +0.09) | 281 | 13 of 80 |
| V1 | Discounts and pricing (40/40) | 0.948 | 0.887 | −0.061 (−0.11 to −0.02) | 292 | 13 of 80 |
| V1 | Presentation (40/40) | 0.835 | 0.825 | −0.010 (−0.05 to +0.03) | 338 | 21 of 80 |
| V2 | Undisclosed advertising (16/64) | 0.968 | 0.975 | +0.007 (−0.02 to +0.04) | 310 | 10 of 80 |
| V2 | Discounts and pricing (40/40) | 0.931 | 0.921 | −0.010 (−0.05 to +0.02) | 306 | 18 of 80 |
| V2 | Presentation (40/40) | 0.845 | 0.797 | −0.048 (−0.10 to −0.01) | 358 | 25 of 80 |

- Thinking lifts the base model on undisclosed advertising and nowhere else. With thinking it is still 0.13 below V2 without thinking on the same rows, 0.836 against 0.968. On draft posts the same setting lifts it much further (Stage 3), because there the breach is in the post and not in facts the ad leaves out.
- **Thinking does nothing for the adapters and costs each of them on one rule.** V1 loses 0.06 on discounts and V2 0.05 on presentation. Neither gains outside its interval anywhere. They were trained only at the thinking-off answer position, so this runs them outside their training setup.
- **Time rules it out for a live verdict.** One rule check takes 42 s (95th percentile 53 s) against 0.35 s, and an ad with three rules takes 131 s. The model generates 9.8 tokens per second on the A100 with one request at a time. With thinking V1 takes 35 s a check and V2 45 s (95th percentile 90 s for both), and they generate 5.6 to 5.7 tokens per second with the adapter unmerged.
- The stop rule does not fire, because one served rule gains more than 0.05. The remaining thinking arms were run last.

### Stage 3. Draft posts with an image

82 draft posts written for this benchmark, each a caption and a rendered image: 31 pairs of a violating post and its fix (15 undisclosed advertising, 15 discounts, 1 presentation) and 20 clean posts. Every post is checked against its two routed rules. The brands are made up. One person wrote the posts and the labels, and the second check is still owed. The fixed and clean posts were written to pass the computed checks, so the computed-check rows are an upper bound.

Changes to the protocol:

- The reply prompt was revised once after a 6-post pilot: shorter quotes, and a question only for a fact the post cannot show. Every number below uses the revised prompt.
- Five no-thinking replies stopped before the closing bracket. They are counted after closing it, which the template can also do.
- Thresholds set on Board data flag nearly every draft post. The flag columns therefore use a threshold set on the other draft posts, leaving out the pair being scored.
- Added after seeing results: the two shorter thinking settings, the gate in front of a thinking reply, the two combined rows at the end of the cascade table, the thinking reply and the adapter rows on Board decisions, the thinking verdict as a gate, and the general rule as a gate.
- Timing uses 10 posts and one warm-up per arm, not 30. No rater has scored the replies yet. The sheet is `scripts/bench/results/rating_sheet.csv`.

**Verdict arms.** A pair is right when the violating version scores above its fix on the planted rule. AUROC sets the violating posts against the fixed and clean ones. "Fixed posts flagged" counts a flag on either routed rule.

| Scorer | Pairs ranked right | AUROC, disclosure | AUROC, discounts | Violations caught | Fixed posts flagged | Clean posts flagged | At the Board threshold: fixed, clean flagged |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 Base | 21/31 | 0.575 | 0.732 | 16/31 | 18/31 | 7/20 | 31/31, 20/20 |
| C2 Base + retrieved decisions | 9/31 | 0.452 | 0.594 | 17/31 | 17/31 | 6/20 | 31/31, 20/20 |
| A3 V1 | 30/31 | 0.994 | 0.883 | 30/31 | 14/31 | 7/20 | 31/31, 17/20 |
| A5 V2 | 30/31 | 0.968 | 0.798 | 23/31 | 12/31 | 1/20 | 31/31, 18/20 |
| A2 Base, thinking | **31/31** | 0.976 | **0.993** | 28/31 | 4/31 | **0/20** | |
| A4 V1, thinking | 29/31 | 0.994 | 0.938 | 29/31 | 8/31 | 4/20 | |
| A6 V2, thinking | 30/31 | **1.000** | 0.952 | 30/31 | **3/31** | 1/20 | |
| B2 Probe on base | 27/31 | 0.879 | 0.625 | 20/31 | 12/31 | 12/20 | 15/31, 5/20 |
| C1 Retrieval vote | 12/31 | 0.573 | 0.618 | 17/31 | 16/31 | 4/20 | 31/31, 20/20 |
| B3 Computed checks, post text only | 25/30 | | | 26/30 | 1/30 | 0/20 | |
| B3 Computed checks with the seller's answers | 28/30 | | | 28/30 | 0/30 | 0/20 | |

- **The adapters read a bare caption and an image, which they were never trained on.** Without thinking, both rank the violating version above its fix in 30 of 31 pairs. The base model manages 21, and 9 with retrieved decisions in the prompt.
- **Without thinking, disclosure works and discounts do not.** At the draft-post threshold V1 catches 14 of 15 undisclosed posts and flags 1 of 15 fixed ones. On discounts it catches 15 of 15 and still flags 7 of 15 fixed ones. V2 catches 9 and flags 9. A fixed discount post differs from the original by a number or a date. The computed check separates them, and so does thinking.
- **Board thresholds do not carry over to draft posts.** Set to keep 90% of Board violations, they flag every fixed post and 17 or 18 of the 20 clean ones. A gate needs its threshold set on posts like the ones it will see. The draft-post thresholds here come from 82 posts and are not a calibration.
- **With thinking, the base model matches the adapters on disclosure and beats them on discounts.** It ranks all 31 pairs right. At its own yes or no, with no threshold set, it catches 27 of 31 violating posts and flags 3 of 31 fixed posts and none of the 20 clean ones. V1 at its own yes or no flags 20 of 31 fixed posts and 9 of 20 clean ones. On discounts it flags 1 of 15 fixed posts where V1 flags 7. It is the only scorer whose own yes or no flags the presentation violation and not its fix, and it caught the faint disclosure label the computed checks miss. It used 426 thinking tokens a check. Timed afterwards on four of these posts, a check took 55 s and a post 104 s, or 58 s with the post's two checks in one batch.
- **Thinking helps the adapters on draft posts too, and leaves all three models level.** With thinking V2 ranks 30 pairs and V1 29. Flags on the 51 fixed and clean posts fall from 21 to 12 for V1 and from 13 to 4 for V2. The base model with thinking has 4. The adapters generate 5.6 tokens per second unmerged, so a check takes over a minute. On Board decisions thinking gave them nothing (Stage 2).
- **So the adapter's edge over the base model on draft posts is speed.** It gets most of the same separation in 3 s. The thinking verdict costs as much time as the thinking reply and writes no fix, so the reply is the better use of those tokens.
- **V1 and V2 trade places.** V2 leads on Board decisions by up to 0.04. V1 separates draft posts better. V2 flags fewer clean posts (1 against 7). With 31 pairs none of this is outside noise.
- **Retrieval cannot re-check a fix.** It ranks 12 of 31 pairs right, as expected.
- **The general rule does not work as a gate on draft posts.** Scored once per post, it ranks 20 of 31 pairs right for V1, 19 for V2 and 14 for the base model, with AUROC of 0.68, 0.64 and 0.60 over all 82 posts. On drafts the per-rule scores are what tell a post from its fix. On Board decisions it is the other way round (Stage 1).

**Reply arms.** One reply per post, covering both routed rules. The fix columns cover the 23 pairs whose fix is in the caption. Many corrected captions leave a slot such as `[toplam fiyat]` for a fact only the seller has. "As written" tests the caption with the slots left open, "facts filled" after filling them from the seller's answers.

| Arm | Planted issue found | Clean posts flagged | Fixed posts flagged | Corrected caption passes: as written, facts filled | Seconds per post, median (95th) | First word after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A7 Base, no thinking | 28/31 | 6/20 | 16/31 | 10/23, 18/23 | 20 (35) | 1.6 s |
| C3 Base + retrieved decisions | 22/31 | 2/20 | 12/31 | 10/23, 11/23 | 20 (24) | 2.1 s |
| B1 Base, thinking low, 160-token cap | 29/31 | 3/20 | 13/31 | 10/23, 20/23 | 27 (41) | 19 s |
| B1 Base, thinking medium, 256-token cap | 30/31 | 1/20 | 7/31 | 12/23, 22/23 | 33 (55) | 29 s |
| B1 Base, thinking medium, 512-token cap | **31/31** | 1/20 | 3/31 | 13/23, **23/23** | 60 (80) | 56 s |
| C4 Base + retrieved decisions, thinking medium, 512-token cap | 30/31 | 1/20 | 7/31 | 12/23, 19/23 | not timed | |
| B3 Computed checks and templates, with the seller's answers | 28/31 | **0/20** | **0/31** | 21/23, 21/23 | none | |
| B3 Computed checks and templates, post text only | 26/31 | **0/20** | 1/31 | 12/23, 12/23 | none | |

No arm made up a price or cited a decision it was not given. One arm cited an article that is not on the routed rule cards: C4 cited Article 18 in both versions of the presentation pair.

- **Without thinking the base model nags.** It flags 6 of 20 clean posts and 16 of 31 fixed ones. It reports facts it cannot check as violations (the lowest price of the last 10 days, "if stock is limited"), asks for the label in the image when the caption carries it, and objects to VAT wording.
- **Thinking removes the false alarms in step with the tokens it gets, and the time rises with it.** False alarms on the 51 fixed and clean posts fall from 22 to 16, 8 and 4 as the cap goes from 0 to 160, 256 and 512 tokens. 73 of 82 replies used the whole 512. Rule 2's quality test passes at 512 tokens and its time test fails at every setting.
- **Retrieved decisions make the reply more cautious, not better.** It flags fewer clean posts (2 against 6) and finds fewer planted issues (22 against 28, and 7 of 15 on discounts). Rule 4 needs more issues found or a win in the blind pick. The first fails and the second waits for raters. With thinking the decisions still do not help: C4 finds 30 of 31 against 31, raises 8 false alarms of 51 against 4, and 19 of 23 fixes pass against 23.
- **The computed checks beat every model arm on the cases they cover**, with the upper-bound caveat above. They miss what depends on how the image looks, such as a label or an exclusion that is present but too small or faint to read, and anything outside discounts and disclosure.

**Cascades.** The gate scores both routed rules in 3.0 s. The base model then writes a reply only for the flagged rules, without thinking. The last column is how many of the 82 posts need a generated reply.

| Setup | Planted issue found | Clean posts flagged | Fixed posts flagged | Corrected caption passes, facts filled | Replies generated |
| --- | ---: | ---: | ---: | ---: | ---: |
| A7 Base reply, no gate | 28/31 | 6/20 | 16/31 | 18/23 | 82/82 |
| A8 V1 gate, then base reply | 27/31 | 1/20 | 7/31 | 18/23 | 51/82 |
| A10 V2 gate, then base reply | 23/31 | 1/20 | 9/31 | 14/23 | 36/82 |
| B2 Probe gate, then base reply | 18/31 | 1/20 | 5/31 | 15/23 | 45/82 |
| Base gate, then base reply | 14/31 | 2/20 | 12/31 | 6/23 | 42/82 |
| C1 Retrieval gate, then base reply | 14/31 | 1/20 | 8/31 | 9/23 | 37/82 |
| A8 with V1's own yes or no | 27/31 | 2/20 | 10/31 | 18/23 | 60/82 |
| A10 with V2's own yes or no | 26/31 | 2/20 | 11/31 | 17/23 | 51/82 |
| Base with thinking as the gate, then base reply | 26/31 | 0/20 | 3/31 | 17/23 | 32/82 |
| A9 V1 with thinking as the gate, then base reply | 26/31 | 0/20 | 4/31 | 17/23 | 41/82 |
| A11 V2 with thinking as the gate, then base reply | 26/31 | 0/20 | 2/31 | 17/23 | 34/82 |
| V1 gate, then thinking reply, 256-token cap | 30/31 | 1/20 | 7/31 | 22/23 | 51/82 |
| V1 gate, then thinking reply, 512-token cap | 30/31 | 1/20 | 3/31 | 22/23 | 51/82 |
| V2 gate, then thinking reply, 512-token cap | 23/31 | 0/20 | 3/31 | 15/23 | 36/82 |
| Computed checks, then V1 on disclosure, then base reply | **29/31** | **0/20** | **1/31** | **21/23** | 3/82 |
| Computed checks, then V2 on disclosure, then base reply | **29/31** | **0/20** | 2/31 | **21/23** | 3/82 |

- **Rule 3 puts a gate in front of the no-thinking reply.** The reply alone flags 6 of 20 clean posts. Either adapter gate brings that to 1 and halves the flags on fixed posts.
- **V1 is the better gate on these posts.** It costs one found issue against no gate. V2 costs five, three of them on discounts.
- **A thinking verdict is the cleanest gate and the slowest, whichever model runs it.** In front of the no-thinking reply, base, V1 and V2 with thinking each find 26 of 31 issues, with 3, 4 and 2 false alarms of 51. The base gate takes about 100 s before the reply starts, or about 60 s with the post's two checks in one batch, and the adapter gates take longer. The thinking reply alone takes 60 s and finds 31 with 4 false alarms, so A9 and A11 have no case.
- **In front of a thinking reply the gate saves time and removes no false alarms.** With V1 in front, the thinking replies flag the same number of fixed and clean posts as without it. The gate spares 31 of 82 posts the wait and loses one found issue at 512 tokens. These rows give the flagged post the full two-rule thinking reply.
- **The combined rows are the best setup measured here.** The computed checks run first with the seller's answers and their template is the reply. Where they find nothing, an adapter checks disclosure and the base model writes that one reply. They were put together after the rows above were known, so they need a fresh set to confirm.

**Replies on Board decisions.** 60 calibration decisions with the ad's own words: 30 the Board cleared and 30 with a served-rule violation.

| Arm | Cleared ads flagged | Board's rule named on a violation | Any issue raised on a violation |
| --- | ---: | ---: | ---: |
| A7 Base reply, no thinking | 8/30 | 9/30 | 11/30 |
| C3 Base reply + retrieved decisions | 6/30 | 8/30 | 11/30 |
| B1 Base reply, thinking, 512-token cap | 10/30 | 12/30 | 14/30 |
| V1, yes on any served rule | 22/30 | 21/30 | 23/30 |
| V2, yes on any served rule | 24/30 | 21/30 | 23/30 |
| V1, yes on the general rule | 3/30 | | 14/30 |
| V2, yes on the general rule | 1/30 | | 8/30 |
| Base, yes on the general rule | 0/30 | | 3/30 |

- **No arm separates these 60 decisions.** The base reply raises an issue on 11 of the 30 violations and on 8 of the 30 cleared ads. Thinking moves both up, to 14 and 10. The adapters say yes on a served rule for 23 of the violations and 22 to 24 of the cleared ads.
- **The general rule is the only score with few false alarms here**, 1 to 3 of 30, and it catches 8 to 14 of the 30 violations.
- Some Board findings rest on facts that are not in the ad's own words, so no arm can reach 30 of 30. The seller has those facts, which is the case for asking.

**Timing** on the A100, one request at a time, posts with an image and two routed rules:

| Step | Median (95th) | Prompt tokens | Thinking tokens | Answer tokens |
| --- | ---: | ---: | ---: | ---: |
| Verdict, base, both rules | 2.5 s (3.3 s) | 3,360 per check | | |
| Verdict, V1 or V2, both rules | 3.0 s (4.0 s) | 3,360 per check | | |
| Verdict, base + retrieved decisions, both rules | 3.3 s (4.3 s) | 4,690 per check | | |
| Verdict, base with thinking, both rules | 104 s (longest 111 s), timed later on 4 posts | 3,360 per check | 470 per check on these posts, 426 over all | |
| Verdict, base with thinking, both rules in one batch | 58 s (longest 59 s), the same 4 posts | 3,360 per check | 491 per check | |
| Verdict, V1 or V2 with thinking, both rules | over 2 minutes, estimated from the tokens | 3,360 per check | 373 and 409 per check | |
| Reply, base, no thinking | 20 s (35 s) | 4,670 | 0 | 172 |
| Reply, base + retrieved decisions | 20 s (24 s) | 6,020 | 0 | 131 |
| Reply, thinking low, 160-token cap | 27 s (41 s) | 4,670 | 166 | 101 |
| Reply, thinking medium, 256-token cap | 33 s (55 s) | 4,670 | 262 | 105 |
| Reply, thinking medium, 512-token cap | 60 s (80 s) | 4,670 | 518 | 101 |
| Two single-rule replies, as a cascade writes them | 29 s (48 s) | 3,770 each | 0 | 112 each |

- **Reply time is tokens divided by 9.8 per second.** That is the generation speed for one request with the unmerged full-precision weights. The image adds 2,300 to 3,000 prompt tokens and about a second per check.
- **No generated reply meets the 15-second budget.** The verdict does, at 3 s. A no-thinking reply shows its first word at 1.6 s and ends at 20 s, so it has to stream or follow the verdict as a second message.
- Peak memory was 57 to 58 GB for verdicts with an image.
- **A G4 speeds up the verdict. Its effect on the reply is not measured.** In the 4 December training logs the G4 (RTX PRO 6000 Blackwell, 96 GB) scored 4.0 to 4.2 Board rule checks a second with the base model, in batches of 8, on prompts of about 1,250 tokens. The A100 scored 3.0 a second in Stage 1 on prompts of about 1,140 tokens. That is about 1.5 times the A100 per prompt token, on different prompts. No reply was generated on a G4. NVIDIA lists 1,597 GB/s of memory bandwidth for it and 2,039 GB/s for the A100 80GB, and generation for one request reads nearly all 60 GB of weights for every token, so the reply may gain less than the verdict.
- **One request at a time did not use the whole A100.** In batches of 8 the base model generated about 50 tokens a second in total and V2 about 30, against 9.8 and 5.7 for one request. A follow-up job (`scripts/bench/jobs/t20_batch_merge.py`) timed a post's two rule checks as one batch, on the posts of the table above. The plain verdict did not get faster: 2.4 s either way for the base model and 3.0 s for V1. The thinking verdict fell from 104 s to 58 s a post. Two single-rule replies fell from 29 s to 23 s, because the batch runs until the longer reply ends. One request still generates 9 to 10 tokens a second, so none of this brings a thinking reply near 20 s.
- **A merged adapter runs at the base model's speed and moves the margins a little.** With V1 merged into the weights a check takes 1.2 s against 1.5 s. Over the 164 draft-post checks the margin moved by 0.13 on average and 1.1 at most, and 2 yes or no answers changed. Running two checks in one batch moves a margin by up to 0.4. Thresholds would need a re-check before a merged adapter is served. A serving engine and 4-bit weights were not tested. With 4-bit weights the thresholds would have to be set again.

### Stage 4. Confirmation on test meetings

Test meetings 370–374, the ad's own words: 559 decisions, 62 of them cleared. Each arm ran once. Thresholds are the calibration ones from Stage 1 and nothing was tuned here. The split by cleared ads and the general-rule run were added after Stage 3, and the scorer was fixed before any test score was read. One test decision has no served-rule rows, so the served rules have 558.

**Verdicts against every other ad.** Calibration values are in brackets.

| Rule (violations/other ads) | Base | V1 | V2 | Probe on base | Retrieval vote | Probe + retrieval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Undisclosed advertising (44/514) | 0.776 [0.729] | **0.982** [0.950] | 0.946 [0.973] | 0.844 [0.814] | 0.964 [0.985] | 0.976 [0.956] |
| Discounts and pricing (103/455) | 0.891 [0.876] | **0.949** [0.932] | 0.942 [0.938] | 0.913 [0.909] | 0.923 [0.914] | 0.934 [0.931] |
| Presentation (105/453) | 0.611 [0.556] | 0.808 [0.854] | 0.800 [0.862] | 0.819 [0.757] | 0.792 [0.780] | **0.860** [0.792] |
| General (497/62) | 0.612 [0.765] | **0.792** [0.870] | 0.788 [0.876] | 0.668 [0.650] | 0.755 [0.802] | 0.746 [0.751] |

- **The ranking from calibration holds.** The adapters stay 0.05 to 0.21 above the base model.
- **V1 and V2 are level.** V2 led by up to 0.04 on calibration and V1 leads by up to 0.04 here.
- **The mean of the probe and the retrieval vote matches the adapters on the served rules with no fine-tuning**: 0.976, 0.934 and 0.860. It was a lead on calibration and it held. On the general rule it trails them by 0.05.

At the calibration thresholds, set to keep 90% of violations:

| Rule | V1: violations kept, other ads held | V2: violations kept, other ads held |
| --- | ---: | ---: |
| Undisclosed advertising | 43/44, 70/514 | 41/44, 53/514 |
| Discounts and pricing | 96/103, 68/455 | 86/103, 55/455 |
| Presentation | 95/105, 200/453 | 99/105, 211/453 |
| General | 406/497, 28/62 | 413/497, 31/62 |

**The same scores against the ads the Board cleared.**

| Rule (violations/cleared) | Base | V1 | V2 | V1 minus base (95% interval) |
| --- | ---: | ---: | ---: | ---: |
| Undisclosed advertising (44/62) | 0.972 | 0.998 | 0.960 | +0.027 (+0.00 to +0.06) |
| Discounts and pricing (103/62) | 0.830 | 0.857 | 0.852 | +0.027 (−0.01 to +0.06) |
| Presentation (105/62) | 0.549 | 0.594 | 0.580 | +0.045 (−0.04 to +0.12) |
| General (497/62) | 0.612 | 0.792 | 0.788 | +0.180 (+0.12 to +0.24) |

- **Confirmed: on the served rules the adapters' lead is against ads that broke another rule.** Against cleared ads V1 is within 0.05 of the base model on all three and V2 within 0.03. Against ads that broke another rule the gaps are 0.23, 0.06 and 0.22.
- **Presentation cannot be judged by anything here.** Against cleared ads the adapters score 0.58 to 0.59, and the best scorer, probe plus retrieval, 0.70.
- **The general rule is where fine-tuning paid.** The lead is 0.18 on test. Split by kind of violation, the general rule scores 0.50 for base, 0.66 for V1 and 0.64 for V2 on the 207 served-rule violations, and 0.69, 0.89 and 0.90 on the other 290. So the adapters do add something on served-rule violations here, which they did not on calibration (0.67, 0.69, 0.71), and it is not enough to decide on.
- **At their own yes or no** the adapters say yes on presentation for 79 (V1) and 76 (V2) of 105 violations and for 41 and 39 of the 62 cleared ads. On discounts, 76 of 103 and 14 of 62 each. On undisclosed advertising, 42 and 38 of 44 and none of the cleared ads, which again are not influencer posts.

**Replies on Board decisions.** All 62 cleared ads and 62 drawn from the 207 with a served-rule violation.

| Arm | Cleared ads flagged | Board's rule named on a violation | Any issue raised on a violation |
| --- | ---: | ---: | ---: |
| A7 Base reply, no thinking | 6/62 | 23/62 | 25/62 |
| B1 Base reply, thinking, 512-token cap | 14/62 | 28/62 | 31/62 |
| V1, yes on any served rule | 41/62 | 49/62 | 53/62 |
| V2, yes on any served rule | 39/62 | 47/62 | 51/62 |
| V1, yes on the general rule | 5/62 | | 18/62 |
| V2, yes on the general rule | 5/62 | | 13/62 |
| Base, yes on the general rule | 1/62 | | 2/62 |

- **Same picture as calibration.** The base reply names the Board's rule on a little over a third of the violations. Thinking adds five and more than doubles the cleared ads it flags. The adapters' per-rule yes catches most violations and two thirds of the cleared ads.
- **No arm is usable as a verdict on real cases from the ad's own words.** The cleanest are the no-thinking reply, with an issue on 25 of 62 violations against 6 of 62 cleared ads, and V1's general rule, with 18 against 5.

## Recommendation before any run

Kept as written on 4 December. The [recommendation](#recommendation) at the top replaces it.

- **The decision stops being the product. It does not go away.** Something still has to do three jobs: say "nothing to fix" on a clean post, ask the seller for a missing fact instead of guessing, and re-check the fixed caption and image before we send them back.
- **V1 and V2 are unlikely to be what does those jobs.** They were trained on the Board's findings, have never seen an image or a bare caption, and can only output one token. Stage 1 below tests this in about 30 GPU minutes.
- **Retrieval over Board decisions is the leading replacement for the adapters.** A nearest-neighbour lookup with no language model already matches V1 and V2 on two of five rules, needs no training, and updates when a new bulletin is indexed. It cannot tell a fixed ad from the original, so it supplies context and precedent, not the re-check.
- **Escalate becomes a question in the chat.** "Is this a paid collaboration?" and "What was the lowest price in the last 10 days?" replace most of the lawyer queue.
- **Run the benchmark in stages with stop rules.** The full matrix is 18 arms. Stage 1 can remove six of them.

## What we already know

**Verdict quality on Board findings** (AUROC, agreement with the Board, thinking off):

| Rule | Base | Probe on base | V1 | V2 |
| --- | ---: | ---: | ---: | ---: |
| General | 0.709 | 0.812 | 0.835 | 0.857 |
| Undisclosed advertising | 0.941 | 0.989 | 0.991 | 0.975 |
| Discounts and pricing | 0.932 | 0.944 | 0.967 | 0.962 |
| Substantiation | 0.583 | 0.778 | 0.854 | 0.838 |
| Presentation | 0.620 | 0.778 | 0.827 | 0.835 |

The probe is a linear head on the frozen base model's features, from the V2 run. It needs no adapter.

**Retrieval alone, on calibration meetings** (new, 4 December). Each calibration decision looks up its 10 nearest training decisions and takes a similarity-weighted vote of their labels. No language model is involved.

| Rule | Base | V1 | V2 | Retrieval, same input | Retrieval, ad's own words |
| --- | ---: | ---: | ---: | ---: | ---: |
| General | 0.790 | 0.900 | 0.906 | 0.831 | 0.802 |
| Undisclosed advertising | 0.883 | 0.988 | 0.991 | 0.986 | 0.985 |
| Discounts and pricing | 0.938 | 0.960 | 0.964 | 0.922 | 0.914 |
| Substantiation | 0.585 | 0.894 | 0.881 | 0.883 | 0.848 |
| Presentation | 0.573 | 0.877 | 0.875 | 0.774 | 0.780 |

All columns are AUROC against the Board's labels on meetings 365–369. The models and "same input" read the Board's findings (504 decisions). "Ad's own words" queries with only the medium, the description and the quoted ad copy (437 decisions), against an index of full decisions.

What this shows:

- Retrieval matches the adapters on undisclosed advertising and substantiation, and beats the base model on four of five rules.
- It drops by at most 0.04 when the query is only the ad's own words. The adapters have not been tested on that input.
- The closest decision is relevant. For a violating query, the top result shares a breached rule 68% of the time and one of the top five does 94% of the time. Chance is 36%.
- The retrieved context is one-sided. For cleared queries, 79% of the ten neighbours are violations, and 5 of 30 cleared queries retrieve nothing but violations. A model shown that context will lean towards finding a breach.
- Retrieval works here because topic predicts the cited article in Board files. A labelled and an unlabelled influencer post share a topic, so retrieval alone should score near chance on before and after pairs.

Method: character 3 to 5-gram TF-IDF, cosine similarity, index of 2,532 training decisions, settings fixed in advance, test meetings not read. Campaigns that recur across meetings would help retrieval and the adapters alike.

**Timing from existing logs:**

| Setup | Measured |
| --- | --- |
| Serving GPU (RTX PRO 6000, 95 GB, full precision), batches of 8, Board prompts of about 1,250 tokens | Base: 4.1–4.8 rule checks per second. With an adapter: 3.0–3.1 |
| Local RTX 5080 (16 GB, 4-bit model in llama.cpp), one request at a time | About 680 prompt tokens and 12 generated tokens per second, plus 1 s per request |

On the local card that means about 3 s for a yes or no on an image with its caption, about 23 s for a 250-token reply, and about 8 s more for every 100 tokens of thinking. Generation speed on the serving GPU has not been measured.

**Other facts that bear on the question:**

- On the eight image questions, the V1 adapter and the base model scored the same.
- The checker on the MET-7 branch lets the model decide at most three rules per ad: disclosure when sponsorship is confirmed, discounts when there is no campaign form, and presentation when there is an image. These are the **served rules** below. Substantiation always asks for records. The general rule is not served.
- An Instagram DM message holds at most 1,000 bytes of UTF-8. Turkish letters such as ş, ğ and ı take two bytes each.

## Arms

A **verdict** arm outputs a score per rule. A **reply** arm outputs the chat message.

| ID | Verdict by | Thinking | Reply by | State |
| --- | --- | --- | --- | --- |
| A1 | Base | off | none | Scored on Board findings. Needs timing |
| A2 | Base | on | none | New |
| A3 | V1 | off | none | Scored on Board findings. Needs timing |
| A4 | V1 | on | none | New |
| A5 | V2 | off | none | Scored on Board findings. Needs timing |
| A6 | V2 | on | none | New |
| A7 | Base, inside the reply | off | Base | New |
| A8 | V1 | off | Base | New |
| A9 | V1 | on | Base | New |
| A10 | V2 | off | Base | New |
| A11 | V2 | on | Base | New |
| B1 | Base, inside the reply | on | Base | Added. The main "no decision model" candidate |
| B2 | Probe on base | off | Base | Added. Scores already exist |
| B3 | Computed checks | none | Templates | Added. No language model. Discount and disclosure only |
| C1 | Retrieval vote | none | none | Added. Scored above. Milliseconds on CPU |
| C2 | Base with retrieved decisions | off | none | Added. New |
| C3 | Base with retrieved decisions, inside the reply | off | Base | Added. New |
| C4 | Base with retrieved decisions, inside the reply | on | Base | Added. Only if thinking survives Stage 2 |

Definitions, fixed before the run:

- **Thinking off.** The prompt ends at the answer position and we read the EVET minus HAYIR logit margin. This is today's method.
- **Thinking on.** Reasoning strength medium, capped at 512 reasoning tokens. The margin is read at the first answer token after the reasoning, so scores stay comparable. Count how often the cap is hit.
- **Reply.** One generation per ad, covering every routed rule. The model returns JSON: a list of issues (rule, article, the words from the ad, what to change), at most one question for the seller, and a corrected caption. A template renders that into the DM. People rate the rendered message.
- **Cascade (A8–A11, B2).** The gate scores each routed rule. The base model writes a reply only for flagged rules. An ad with no flag gets a fixed "no problem found in these rules" message with no generation.

- **Retrieved decisions (C2–C4).** The five closest Board decisions go into the prompt: what the ad said, what the Board found, the articles and the outcome. At least two of the five are cleared cases or fixed versions, so the context is not all violations. Decisions from before the 1 July 2026 amendment are marked as such. The reply may cite only a decision that was retrieved.

The adapters were trained only at the thinking-off answer position. A4, A6, A9 and A11 run them outside that setup, so a poor result there says nothing about the adapters at their trained task. They were also never trained with retrieved decisions in the prompt, so there is no adapter-plus-retrieval arm.

The regulation itself does not need retrieval. It is 41 articles and about 52,000 characters, which fits in Glimmer's context whole. Keep the rule cards for now.

### What a good reply contains

1. The outcome in the first line, in plain Turkish.
2. For each issue: the seller's own words quoted, what is wrong, and the article.
3. The exact change to make.
4. A corrected caption ready to copy.
5. At most one question when a fact is missing.
6. Under 1,000 bytes, or split into two messages.

## Test sets

| Set | Input | Size | Labels | Used for |
| --- | --- | --- | --- | --- |
| T1. Board findings | Today's prompts | 504 calibration and 621 test cases | Board | Continuity with earlier results |
| T2. Board, the ad's own words | Medium, description and the ad copy the Board quotes. No findings | 437 calibration cases (30 cleared) and 559 test cases (62 cleared) | Board | The closest thing we have to a caption |
| T3. Draft posts (to build) | Image and caption | 30 before and after pairs (15 disclosure, 15 discount) and 20 clean posts | By construction, checked by a second person | False alarms, fix success, reply rating |
| T4. Small-seller posts ([MET-22](https://linear.app/meta26isik/issue/MET-22)) | Real posts | 150 or more from 40 or more sellers | Two labellers | The final word. Not available this weekend |

Notes:

- T2 has 16 undisclosed-advertising violations and 44 discount violations in calibration. Only large differences will show on those rules.
- Among T2's Instagram cases, 1 of 196 in calibration was cleared. Board data cannot measure false alarms on Instagram posts. The 20 clean posts in T3 do that.
- T3 includes the four Muse Image mockup pairs. Its brands are made up, as in `docs/mockups.md`.
- Choose among arms on calibration meetings (365–369) and T3. Run the chosen setup once on test meetings (370–374). T3 is a development set. T4 is the test for real posts.

## Measures

**Verdict arms**

- AUROC per rule on T1 and T2.
- Pair accuracy on T3: the share of pairs where the violating version scores higher than the fixed one. A re-check needs this.
- False alarms: clean T3 posts with any rule flagged.

**Reply arms**, scored from the JSON fields without a judge

- Issue found: the reply names the planted rule (T3) or an article family the Board cited (T2).
- False alarms: clean posts that get any issue.
- Fix success: the corrected caption passes the computed check for its rule.
- Invented law: a cited article that is not in `data/regulation/articles.json` or not on a routed rule card.
- Invented precedent: a cited Board decision that was not among the retrieved ones.
- Fits a DM: rendered message of 1,000 bytes or less.

**Retrieval arms**, in addition

- Each measure with and without retrieved decisions, on the same posts. The one to watch is false alarms on the 20 clean posts.
- Prompt tokens added by the retrieved decisions, and the seconds they cost.

**People**

Two raters, blind to the arm, score 30 T3 posts for the three best reply arms: correct, specific, usable as sent (1 to 5 each), then pick the best of the three.

**Timing, every arm**

- One request at a time, warm model, temperature 0, three warm-up requests discarded, at least 30 ads per arm.
- Record prompt, thinking and answer tokens, time to first answer token, total seconds (median and 95th percentile) and peak memory.
- Report per ad with all its routed rules, on both the serving GPU and the local RTX 5080.
- For cascades, report each stage and the sum.
- Record Muse Image edit time and cost per image alongside.

### What this benchmark can and cannot show

With 30 pairs, a result of 27 right has a 95% interval of 74–97%. Differences under about 20 points between arms are noise. Zero false alarms on 20 clean posts only shows a rate under 16%. This picks between clearly different setups. It does not certify one.

## Run order

| Stage | Work | Cost | Stop rule |
| --- | --- | --- | --- |
| 0 | Collect what the logs already show | Done above | |
| 1 | Score T2 calibration with A1, A3, A5, B2 and C2. Time 30 ads each | About 45 GPU minutes | If neither adapter beats base, probe and base with retrieval on a served rule, drop A4, A6 and A8–A11 |
| 2 | Thinking verdicts (A2, and the better of A4 or A6 if it survived) on up to 80 rows per rule | Time 20 rows first, then size the run | If thinking adds less than 0.05 AUROC on every served rule, drop it for verdicts and drop C4 |
| 3 | Build T3. Run A7, B1, B3, C3 and the best cascade. Score automatically, then two raters | About 1.5 GPU hours and 3 person hours | |
| 4 | Pick a setup and confirm it once on test meetings | Under 1 GPU hour | |

Only the better gate per rule goes from Stage 1 into the cascades, so not every arm is run.

## Decision rules

Agree these before running. The thresholds are proposals. How each came out is in the [recommendation](#recommendation).

1. **An adapter stays in serving** only if it beats base, probe and base with retrieval by 0.05 AUROC or more on T2 for a served rule, or by 20 points or more on T3 pair accuracy.
2. **Thinking is used for the reply** only if it finds 20 points more issues, removes most false alarms, or wins the blind pick on at least 20 of 30 posts, and the total time fits the budget below.
3. **A gate sits in front of the reply** if the reply arm alone flags 4 or more of the 20 clean posts and the gate removes most of them.
4. **Retrieved decisions go into the reply** if they add no more than 2 false alarms on the 20 clean posts and either find more issues or win the blind pick. If they only fail on false alarms, keep retrieval for showing the closest decision ([MET-21](https://linear.app/meta26isik/issue/MET-21)) and leave it out of the prompt.
5. **Time budget:** an acknowledgement at once, the verdict and fix text within 15 seconds, the fixed image within 60 seconds, on the serving GPU.

## What I expect

Stated before the run so surprises are visible later.

| Expectation | What happened |
| --- | --- |
| Thinking does not help the adapters and may hurt them | Yes on Board decisions: no gain on any served rule, and V1 loses 0.06 on discounts and V2 0.05 on presentation. No on draft posts: thinking cut their false alarms, from 21 to 12 of 51 for V1 and from 13 to 4 for V2, which leaves them level with the base model with thinking |
| The adapters' lead over the base model shrinks on T2 | Half right. Against every other ad the lead stayed, 0.06 to 0.31 on calibration. Against cleared ads there is none on the served rules |
| A base-model reply with no gate finds something to fix on clean posts | Yes. It flags 6 of 20 clean posts and 16 of 31 fixed ones |
| Computed checks beat every model arm on the discount and disclosure cases they cover | On false alarms and fixes, yes: none of 51, and 21 of 23 corrected captions pass. Not on issues found: 28 of 31, against 31 for the thinking reply |
| Retrieval alone scores near chance on before and after pairs | Yes. 12 of 31 |
| Retrieved decisions make replies more specific and raise false alarms on clean posts unless the context includes cleared cases | The context included cleared cases and false alarms fell, 2 of 20 against 6. The reply also found fewer issues, 22 against 28. Nobody has rated how specific the replies are |

## Setup to build toward, pending results

Kept as written before the run. The [recommendation](#recommendation) has the setup to build. It differs in three places: retrieved decisions stay out of the prompt, an adapter gate decides when the model writes a reply, and the re-check uses the adapter's score.

1. Route rules from cheap cues (MET-7).
2. Run computed checks where they exist: the discount form asked in chat, and the disclosure label match.
3. Retrieve the closest Board decisions, with cleared cases among them.
4. The base model writes the reply JSON for whatever the computed checks did not settle, with those decisions in the prompt.
5. Templates render the DM and the corrected caption ([MET-20](https://linear.app/meta26isik/issue/MET-20)), with the closest decision attached ([MET-21](https://linear.app/meta26isik/issue/MET-21)).
6. Re-check the corrected version before sending. Retrieval cannot do this step.
7. Muse Image edits the image only when the breach is in the image. Read the edited image back and re-check its text.

The old routes map onto the chat as follows:

| Old route | In the DM |
| --- | --- |
| Publish | "No problem found in these rules", naming the rules checked |
| Fix | The issue, the change and the corrected version |
| Escalate | A question to the seller. A lawyer only when the seller cannot answer |
