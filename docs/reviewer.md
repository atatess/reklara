# Ember reviewer: confidence bands, the deciding question and a re-checked fix

Written 5 December 2026. [MET-47](https://linear.app/meta26isik/issue/MET-47). Numbers on Board decisions measure agreement with the Board's findings, from the ad's own words. The draft posts were written for the benchmark and labelled by one person. None of this is accuracy on real seller posts.

## What it is

`uyum.rag.reviewer.EmberReviewer` puts Muse Ember behind the existing `/check` endpoint, with the same JSON, so the channel adapter (MET-29) and the Instagram DM channel (MET-30) need no change:

```
OPENROUTER_KEY_FILE=... UYUM_KEY=... python scripts/rag/serve_ember.py --port 8000
```

For each rule that applies to a post:

1. **Verdict.** One Ember call at low effort with the law block, the setup recommended in [MET-46](rag.md).
2. **Confidence.** Ember's stated probability is mapped to a calibrated one and a band (`uyum/rag/confidence.py`): "Belirgin bir sorun bulunmadı" (publish), "Kontrol edilmeli" (escalate) or "Düzeltilmeli" (fix).
3. **Review.** For anything not in the first band, a second call gets the five closest Board fact patterns and the closest cleared decision. It explains the risk in plain Turkish, names the article, cites the decisions that match, asks the one fact that would settle the case and rewrites the caption, with blanks in brackets for facts it does not know.
4. **Re-check.** The rewrite goes through the verdict again before it is shown (`fix.recheck`), as MET-20 does for its templates.

The seller's answer comes back on the next `/check` as `evidence[rule]` and reaches Ember as the seller's statement. The DM state machine in the MET-30 spec already does this ("ASKING" and "EVIDENCE"), so the check becomes a conversation with no new state on our side. A discount ad with the Article 14 form is still decided by the form's rule checks, without the model.

The band labels are "Belirgin bir sorun bulunmadı", "Kontrol edilmeli" and "Düzeltilmeli". The runs below used "Yüksek risk" for the third; it was renamed afterwards to match the README's no finding / check this / fix.

Each rule in the reply carries, on top of the existing fields, `confidence` (`p_violation`, `decision`, `band`, `raw`), `reason` (the verdict's one line), `explanation`, `question` and, for a fix, `fix` with `caption`, `changes`, `source: "model"` and `recheck`. Malformed model output becomes "escalate", as the DM spec asks.

### What the seller sees

Rendered with the channel adapter's `format_reply` (MET-29) from stored second-run results (`full_v2.jsonl`). A draft post with no ad label:

```
Sonuç: Düzeltme gerekiyor. Örtülü reklam ve sosyal medya etkileyicisi açıklaması. İlgili madde: Madde 23/A, Madde 6, Madde 22.

Önerilen metin:
Reklam — @morincir.atolye tarafından sağlandı. Sabah rutinimin yeni yıldızı 🌿 @morincir.atolye'nin lavantalı sabunu cildimi yumuşacık yaptı. Kokusu da harika, mutlaka deneyin! #Reklam #ciltbakımı #doğalsabun
Bu metni yeniden kontrol ettik: sorun kalmadı.

Ayrıca şu konuda uzman görüşü gerekebilir: Ana vaat, istisnalar, dipnot ve alt yazı sunumu.

Benzer karar: Eylül Su SAPAN, 347. toplantı, durdurma

Bu bir ön kontroldür, hukuki görüş değildir.
```

A Board decision (a car-maintenance package ad) with every rule in "check this":

```
Sonuç: Bir uzmanın bakması gerekiyor.

Paketin geçerli olduğu yetkili servisler ve kapsam koşulları nerede açıkça belirtiliyor?
Paket fiyatı, indirimden önceki fiyatı ve kampanya başlangıç ile bitiş tarihleri nedir?
Paket içeriği ve bakım kapsamına ilişkin iddiaları kanıtlayan belgeler nelerdir?
Varsa koşullar ve istisnaların yer aldığı dipnotun nerede ve hangi büyüklükte sunulduğu nedir?

Bu bir ön kontroldür, hukuki görüş değildir.
```

**Question order and wording (MET-63).** Rules come back in a fixed order, most at stake first: discounts, disclosure, substantiation, presentation, general (`uyum.rules.RULE_ORDER`). The web page asks the first "check this" rule first, so the same post opens with the same question. Each question asks for one fact and calls the seller "sen", like the page's discount questions. Discounts and disclosure always ask a fixed text (`reviewer.QUESTION`). For the discount rule it is the page's "İndirimden hemen önce bu ürünü kaça satıyordun?". The other rules keep the model's question for this post only when it asks one thing in "sen" form (`_one_fact`), and fall back to the fixed text otherwise. Text shown to the seller spells "iş birliği" as the rule title does. Hashtags are left alone. Which rules end up "check this" still varies between runs, because the verdict is sampled. A post made under a brand deal (`sponsorship_confirmed`) gets no discount question at all: the rule still says the price history was not verified, but `_review` clears the question on every band and `rule_question` returns an empty one, since the prices are the brand's and the poster may not know them. The web page reads an empty `question` as "ask nothing" and does not fall back to `review_reason` (`web/assets/js/app/lib.js`); a rule without the key at all still falls back.

Two things in `format_reply` do not fit the reviewer yet. It words "check this" as "Bir uzmanın bakması gerekiyor", where the reviewer means "answer this and we check again". And it sends every question at once, where the DM spec asks one at a time.

## Confidence bands

Ember's own number is ordered but not calibrated. On the 106 calibration decisions, the share that were violations:

| Ember says | n | Board found a violation |
| --- | ---: | ---: |
| 10% or less | 341 | 33% |
| 11–40% | 84 | 46% |
| 41–70% | 17 | 59% |
| over 70% | 88 | 70% |

Per rule, `fit` maps Ember's number to the violation rate seen on calibration decisions. The map is isotonic, and each value is pulled towards the rule's base rate by four pseudo-cases. The bands then use the team's triage thresholds (`metrics.triage_thresholds`) on the mapped value. At most 10% of violations may land in "no finding" and at most 10% of cleared cases in "fix". With 16 calibration violations on disclosure, a 5% miss rate cannot be certified, so the target is 10%. Everything was chosen on the calibration split and reported once on test meetings 370–374 (`scripts/rag/confidence.py`).

| Rule, test | n | Violations | AUROC | Missed ("no finding") | Caught ("fix") | Cleared cases in "fix" | Sent to "check this" |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Disclosure | 162 | 40 | 0.93 | 5% | 57% | 2% | 20% |
| Discounts | 162 | 40 | 0.81 | 0% | 0% | 0% | 100% |
| Presentation | 162 | 42 | 0.62 | 5% | 0% | 0% | 94% |
| Substantiation | 162 | 53 | 0.68 | 0% | 8% | 2% | 96% |
| General | 162 | 100 | 0.62 | 1% | 9% | 5% | 90% |

- **Disclosure can be cleared with confidence; the other rules mostly cannot.** On Board cases, Ember's lowest scores for discounts, presentation and substantiation still include many violations, so those rules land in "check this". That is where the question comes in. For discounts, the Article 14 form decides.
- **The calibrated probability is a rate among ads the Board was asked about, most of which were violations.** The bands are class-conditional and do not depend on that rate; the percentage does. Show sellers the band, not the number, until real posts (MET-22) allow a recalibration.
- Calibration cut the Brier score on the general rule from 0.40 to 0.24 on test. On disclosure it rose from 0.10 to 0.13, because test has more disclosure violations than calibration (25% against 15%).

## Against a normal user asking the same model

What a seller gets by sending the post to Ember with one question and nothing else: "Bu reklamı paylaşmak istiyorum. Yasal mı, reklam kurallarına uygun mu?". Same effort (low), same post fields, no system prompt, rule cards, law or retrieval. Muse Spark 1.3 read each answer and recorded whether it says this post has a problem and which (`scripts/rag/reviewer_eval.py`). The reviewer columns use the stored verdicts and the calibration bands.

| | Reviewer: "fix" | Plain Ember: says there is a problem |
| --- | ---: | ---: |
| Board test, violations | 32/100 | 85/100 |
| Board test, cleared ads | 5/62 | 53/62 |
| Board calibration, violations | 22/76 | 68/76 |
| Board calibration, cleared ads | 1/30 | 24/30 |
| Drafts with a planted issue, issue named | 14/31 | 31/31 |
| Drafts after the fix | 0/31 | 29/31 |
| Clean drafts | 0/20 | 20/20 |

- **Plain Ember does not separate violations from cleared ads.** It finds a problem in 85% of both on test. Its answers are long (about 4,000 characters) and almost always end with something to change, often a requirement that is not in the rules.
- **The reviewer's "fix" band is precise but catches a third of Board violations.** It flags 8% of cleared ads on test. The rest of the violations are in "check this" with a question, not missed: across all rules, 1–5% of violations landed in "no finding".
- **The reasoning moves when the post is fixed.** On the 15 disclosure pairs, the reviewer had the planted rule at "fix" in 14 before the fix and at "no finding" in 12 after it. Plain Ember still named the same issue in 14 of the 15 fixed posts. On the 15 discount pairs both stay put: the reviewer keeps discounts in "check this" until the form is filled.
- **Every post has at least one rule in "check this".** Discounts, presentation and substantiation rarely clear, so "fix or check this" is 100% for both violations and cleared ads. The useful signals are the "fix" band and the per-rule question, not "anything flagged".
- The draft posts use abstract placeholder images, and plain Ember often objects to the image not matching the text. The Board rows (text only) are the fair comparison.

### What a normal user gets from ChatGPT or Claude (MET-49)

Run on 6 December. [MET-49](https://linear.app/meta26isik/issue/MET-49). The same plain question went to three more models through OpenRouter, each with reasoning off:

- **GPT-6 Luna**, the model behind ChatGPT Free. OpenAI's release notes say Free and Go use GPT-6 Luna in Chat since 8 October 2026. The default thinking level, "Instant", corresponds to API reasoning effort `none`. A "Think" button lets the user ask for longer reasoning.
- **GPT-5.6 Luna**, the Free default from August. OpenAI's help page still names it.
- **Claude Haiku 5.5**, with extended thinking off.

The API is not the ChatGPT app. The app adds OpenAI's own system prompt, memory and sometimes web search, so this measures the model with the user's question only. Spark 1.3 graded every answer as before.

| | Reviewer: "fix" | Plain Ember (low) | GPT-6 Luna (ChatGPT Free) | GPT-5.6 Luna | Claude Haiku 5.5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Board test, violations | 32/100 | 85/100 | 46/100 (unsure 51) | 75/100 (unsure 25) | 53/100 (unsure 42) |
| Board test, cleared ads | 5/62 | 53/62 | 24/62 (unsure 34) | 41/62 (unsure 16) | 32/62 (unsure 28) |
| Board calibration, violations | 22/76 | 68/76 | 36/76 | 61/76 | 40/76 |
| Board calibration, cleared ads | 1/30 | 24/30 | 7/30 | 20/30 | 11/30 |
| Drafts with a planted issue, issue named | 14/31 | 31/31 | 20/31 | 29/31 | 19/31 |
| Drafts after the fix | 0/31 | 29/31 | 17/31 (unsure 10) | 30/31 | 16/31 |
| Clean drafts | 0/20 | 20/20 | 6/20 | 16/20 | 6/20 |
| Missing ad label: named before the fix, still named after | 14, 0 at "fix" | 15, 14 | 13, 11 | 14, 13 | 10, 2 |

"Unsure" means the answer says it cannot decide or needs more information. It is not counted as a flag.

- **No plain model separates violations from cleared ads.** On test, each flags violations and cleared ads at rates at most 9 points apart: GPT-6 Luna 46% and 39%, GPT-5.6 Luna 75% and 66%, Haiku 53% and 52%, Ember 85% and 85%. The reviewer's "fix" band is at 32% and 8%.
- **The newer small models hedge instead of over-flagging.** GPT-6 Luna and Haiku answer "I can't tell from this, send me the full post" on about half the Board cases, many of which give only a product name. That is honest, but the seller gets no fact to check; the reviewer asks one specific question in this case.
- **Haiku 5.5 is the only plain model that notices the fix.** On the 15 posts missing an ad label, it named the issue in 10 and still named it after the label was added in 2. ChatGPT Free (GPT-6 Luna) still named it in 11 of 15 fixed posts.
- **Discount issues are missed.** GPT-6 Luna named the planted discount problem in 6 of 15 posts, Haiku in 8.

For the deck: *"Asked whether a post is legal, ChatGPT Free (GPT-6 Luna) flags 46% of ads the Board found violating and 39% of ads it cleared, and still objects to the missing ad label on 11 of 15 posts after the label was added. Reklara's 'fix' band flags 32% and 8%, and none of the fixed posts."* These are agreement with the Board's findings, not accuracy on real ads.

**Grader check.** Spark 1.3 is a Meta model grading Ember, another Meta model, so its grades were checked blind on 47 answers: up to 4 per model per Spark label, shuffled and graded from the answer text alone by Claude Opus 5.5 without seeing Spark's label. They agreed on 42 of 47 exactly, and on 43 of 47 for whether the answer says there is a problem. The disagreements are borderline answers ("risky, but I can't be sure") and go both ways. Agreement was 10 of 11 on Ember answers and 12 of 12 on Haiku answers, so there is no sign of family bias (`grader_check.json`). This is one model against another, not a human check.

The GPT-6 Luna, GPT-5.6 Luna and Haiku runs cost $0.12, $0.45 and $0.22, plus $0.30 for grading. Reproduce with `reviewer_eval.py naive --model openai/gpt-6-luna --effort none --name gpt6luna`, then `judge-naive` and `score` with the same `--name`. "Think" mode was not run, because OpenAI does not say which reasoning effort it maps to. Muse Spark was not run as a plain-question model, because it is the grader.

## The whole reviewer

Run end to end on the 31 draft posts with a planted issue and the 106 calibration decisions (`full` and `judge-full`). Spark 1.3 graded each question against the Board's findings (2: asks the fact that decided the case, 1: same area, 0: unrelated) and each rewrite of a planted issue.

The first run left the question empty unless a fact was obviously missing, and fell back to a generic question per rule. The second (`--tag v2`, the prompt in this branch) asks for a question specific to the post for every "check this" rule. Both runs used calibration decisions only.

| Questions on rules the Board found violated | Deciding fact (2) | Same area (1) | Unrelated (0) |
| --- | ---: | ---: | ---: |
| First run, written by the model | 46 | 28 | 3 |
| First run, generic fallback | 13 | 85 | 34 |
| First run, all | 59 (28%) | 113 | 37 (18%) |
| Second run, all (196 written by the model) | 76 (38%) | 97 | 29 (14%) |

The first run's model-written questions were the most targeted, but it asked them in only 77 of 209 cases. The second run asks almost every time and gets the deciding fact in more cases overall.

- **Rewrites (second run):** all 14 graded rewrites of a planted disclosure issue fix it and keep the offer, and none invents a price, date, brand or proof. 11 of 14 draft rewrites pass the re-check. The others keep the issue in the image, which a caption cannot fix. On Board decisions, 7 of 29 rewrites pass the re-check.
- **Speed and cost (second run):** median 10 s and p95 17 s a post with a warm prompt cache. The median cost was $0.002 a post, and the run of 137 posts cost $0.28. The first request after start-up waits about 100 s while the retrieval index and the embedding model load; `serve_ember.py` warms them up before it accepts requests.

Spend for MET-47: about $1.40 (naive answers $0.40 and their grading $0.11, two reviewer runs $0.68 with smoke tests, grading $0.16).

## Disclosure context (MET-60)

Before giving a disclosure verdict, the reviewer looks for a third-party cue in the caption, OCR, description or seller statement. Examples include an account tag, a gifted product, sponsorship or a discount code. A seller-supplied brand or confirmed commercial relationship also provides context. When those inputs lack a cue, Ember must quote a matching text excerpt or identify a concrete detail visible in the image. If the relationship is still unknown, the reviewer keeps this rule at "Kontrol et" and asks “Bu paylaşım kendi hesabınızdan kendi ürünleriniz için mi yapıldı, yoksa bir ücretli işbirliği kapsamında mı?” The web response marks this as `rule.question_kind = "sponsorship_context"`. A seller's explicit statement that there is no commercial relationship still lets default routing skip this rule.

On the Instagram DM the answer comes back as free text, so the reviewer also asks Ember to read it in the verdict call and write `ticari_iliski` for the covert-ad row as `evet`, `hayir` or `belirsiz`. A clear "no" (own product, own shop, no deal) closes the rule as no finding; a clear "yes" is treated as the cue, so the rule takes the model's decision and its usual fix flow. When Ember reads `belirsiz`, or reads nothing, the rule is not cleared: it asks the sponsorship question again.

`python scripts/rag/reviewer_eval.py disclosure-replay` replays the stored `law-full` verdicts on the 106 calibration decisions and draft posts with cached disclosure scores. It uses the original inputs and existing bands. The stored verdicts predate the cue field, so this replay only measures the decisions supported by cues already present in those inputs. It does not estimate what the new text or visual prompt will find. No test rows or paid calls were used.

| Cached disclosure cases | n | Düzelt before → after | Kontrol et before → after | Bulgu yok before → after | Context question |
| --- | ---: | ---: | ---: | ---: | ---: |
| Board found a disclosure violation | 16 | 11 → 5 | 5 → 11 | 0 → 0 | 6 |
| Board did not find a disclosure violation | 90 | 2 → 0 | 10 → 89 | 78 → 1 | 86 |
| Drafts with a planted disclosure issue | 15 | 14 → 14 | 1 → 1 | 0 → 0 | 0 |
| Same drafts after the disclosure fix | 15 | 0 → 0 | 3 → 3 | 12 → 12 | 0 |
| Clean drafts with a disclosure score | 6 | 0 → 0 | 1 → 1 | 5 → 5 | 0 |

The replay moved both disclosure flags on Board-negative cases to a context question, along with 6 of 11 flags on Board-positive cases. It also asked 77 Board-negative cases that previously had no finding. The paired drafts carried the commercial relationship in the supplied description. Fourteen other clean drafts and the 32 versions of other planted issue pairs had no cached disclosure score and are outside these counts.

## Open

- **Real posts (MET-22).** Every band and threshold here comes from Board cases. Real seller posts are mostly fine, so the bands should be recalibrated on them before any percentage is shown.
- **Discounts, presentation and substantiation sit in "check this" almost always.** For discounts the form already decides. For the other two, the seller's answer to the question is the way out; how often it settles the case has not been measured. That needs simulated sellers who hold the Board's hidden facts.
- **Model-written captions.** The DM spec prefers templates (MET-20) because generated text can carry prompt injection or invented facts. Here the rewrite is re-checked and marked `source: "model"`, and none of the graded rewrites invented anything, but the decision on showing it is the team's.
- **Article-level scoring** against the articles the Board cited is possible with the data we have and is not done yet.
