# Label audit: Board bulletins before meeting 343 (issue #22)

5 December 2026. An independent check of the old-bulletin parse proposed as extra training data
(`docs/data/issue-22-training-data.md` on branch `data/issue-22-training-data`, commit `0847b66`,
called "the data note" below). No model was trained or run on these rows. `data/cases.jsonl`,
`data/dataset/` and `runs/` are unchanged.

## Verdict

**Don't add `old_cases.jsonl` as it stands. A repaired, filtered subset of meetings 234–342 is safe
to add to `train`.**

Verdicts and rule labels held up: **0 errors in 239 rows** checked by hand against the original
bulletins (95% upper bound 1.6%). The defects are in the fields around the labels:

| Defect in the parsed file or proposed pool | Size | Filter |
| --- | --- | --- |
| PDF bulletins (289, 337–342): word order scrambled in the findings | 264 of 1,042 findings (25%) | re-extracts |
| Respondent field swallowed the ad description | 911 of 12,137 cases (7.5%) | repairs |
| Advertisers from calib/test still in the proposed pool | 208 cases, 1,218 rows | removes |
| Board's verdict wording inside findings | 8.6% of old violations, 3.7% in 343–364 | drops those cases |
| "Cleared" with scope or procedure wording, not on the ad | 30 of 1,351 clears; 2 of 318 in 343–364 | drops |
| Meeting 330 dated 2022 (it is February 2023) | 138 decisions | fixes |

## What is safe to add

| Meetings | Use | Reason |
| --- | --- | --- |
| 227–233 | no | pre-2015 regulation or the changeover; almost no usable article lists |
| 234–288, 290–294, 297–336 (DOCX) | yes, through the filter | findings match the originals |
| 289, 337–342 (PDF) | only with re-extracted text (`--bulletins`) | the existing conversion scrambles word order |
| 295, 296 | no | not bulletins |

| Rows (before the dev holdout) | v2 train | Filter adds | Recommendation |
| --- | ---: | ---: | --- |
| `genel` cleared | 174 | 710 | add |
| `ortulu_reklam` violation | 165 | 301 | add, capped at 10 rows per advertiser (one publisher had 43 eligible) |
| `indirim_fiyat` violation | 269 | 683 | add; before March 2022 Article 14 was different (below) |
| `sunum` violation | 214 | 327 | add with care: half the sampled ones cite Article 18 for a price, delivery or claim problem |
| `haksiz_uygulama` violation | 209 | 1,183 | add |
| `genel` violation | 2,358 | 7,709 | add, as the matching class |
| family negatives: ortulu / indirim / sunum / haksiz | 2,365 / 2,261 / 2,316 / 2,321 | 4,314 / 5,741 / 3,539 / 6,898 | add only these matched amounts |
| `ispat`, both classes | 1,028 / 1,502 | 0 | don't add: not rare, and old negatives are noisier |

**Add both classes, not only the rare one.** The data note's option (b), old positives with only
current negatives, would make about two thirds of `ortulu_reklam` positives old and none of the
negatives. "Reads like a 2019 bulletin" would then predict a violation. The filter keeps the old
share about equal across the two labels of each rule (57–79% in a sampled training set).

With the filtered rows, `balanced_sample` on the five V2 rules goes from 314 to 400 rows per bucket
(3,140 to 4,000), and the smallest bucket after the 300-row dev holdout grows from 157 to 459.

## How the audit was done

1. **Independent extraction.** All 116 original files were read again (DOCX with the standard
   library, PDF with `pypdfium2`, PDF also with xpdf `pdftotext` 4.00) and split with separate
   code (`uyum/oldaudit.py`). All 12,137 parsed cases were matched to their originals.
2. **Stratified sample, seed 22, 239 rows**, one per case: 48 cleared and 23 violation `genel` rows;
   24 positives each for `ortulu_reklam`, `indirim_fiyat`, `sunum` and `haksiz_uygulama`; 12 for
   `ispat`; and 12 family negatives on violation cases for each of those five rules. Eras: A
   227–233, B 234–285 (to June 2019), C 286–318 (to February 2022), D 319–342. One AI reviewer read
   each row against the original text.
3. **Targeted review.** 55 family negatives whose decision uses the family's wording were read
   (45 old, 10 from 343–364).
4. **Regulation.** The amending regulations were read in the Official Gazette.

An error means: the parsed verdict differs from the Board's (*verdict*); the sampled (case, rule)
label differs from what the decision finds, including a breach the reasoning states but the citation
list omits (*rule row*); a base article is missing or invented (*articles*); the findings or
respondent differ from the bulletin's own field.

## Results: hand-checked sample

| Check | Errors | 95% interval | Notes |
| --- | --- | --- | --- |
| verdict | 0/239 | 0–1.6% | |
| rule row | 0/239 | 0–1.6% | clears 0/48, positives 0/131, negatives on violations 0/60 (≤6.0%) |
| cited articles (violation rows) | 2/191 | 0.3–3.7% | both `28-B/4` read as Articles 28 and 4; no family changed |
| findings text | 4/239 | 0.7–4.2% | all four are among the 18 PDF rows |
| respondent | 16/239 | 4.2–10.6% | 7 of 18 PDF rows, 9 of 221 DOCX rows |

By rule and era, errors/rows (95% Wilson interval, %):

| Rule row errors | A | B | C | D | All |
| --- | --- | --- | --- | --- | --- |
| genel | 0/11 [0–26] | 0/20 [0–16] | 0/20 [0–16] | 0/20 [0–16] | 0/71 [0–5] |
| ortulu_reklam, indirim_fiyat, sunum, haksiz_uygulama (each) | – | 0/12 [0–24] | 0/12 [0–24] | 0/12 [0–24] | 0/36 [0–10] |
| ispat | – | 0/8 [0–32] | 0/8 [0–32] | 0/8 [0–32] | 0/24 [0–14] |
| all | 0/11 [0–26] | 0/76 [0–5] | 0/76 [0–5] | 0/76 [0–5] | 0/239 [0–2] |

| Respondent errors | A | B | C | D | All |
| --- | --- | --- | --- | --- | --- |
| genel | 1/11 [2–38] | 1/20 [1–24] | 1/20 [1–24] | 3/20 [5–36] | 6/71 [4–17] |
| ortulu_reklam | – | 0/12 [0–24] | 0/12 [0–24] | 0/12 [0–24] | 0/36 [0–10] |
| indirim_fiyat | – | 0/12 [0–24] | 0/12 [0–24] | 3/12 [9–53] | 3/36 [3–22] |
| sunum | – | 0/12 [0–24] | 3/12 [9–53] | 1/12 [1–35] | 4/36 [4–25] |
| haksiz_uygulama | – | 0/12 [0–24] | 1/12 [1–35] | 0/12 [0–24] | 1/36 [0–14] |
| ispat | – | 0/8 [0–32] | 1/8 [2–47] | 1/8 [2–47] | 2/24 [2–26] |
| all | 1/11 [2–38] | 1/76 [0–7] | 6/76 [4–16] | 8/76 [5–19] | 16/239 [4–11] |

Findings errors by rule are 2/12 for `indirim_fiyat` and 2/12 for `haksiz_uygulama` in D [5–45], 0
elsewhere. Article errors are one `sunum` and one `haksiz_uygulama` row in D. All cells, and
estimates weighted back to stratum sizes, are in
[error_rates.json](audit-old-labels/error_rates.json). A zero in 12 rows only says the rate is
below about 24%.

Three further things the sample shows, which are not parse errors:

- 45/239 findings (19%, 14–24%) carry verdict wording (10) or state the fact that decides the case,
  such as a missing licence, notice or sale (35).
- 3/48 clears turn on scope or procedure (for example, material not aimed at consumers, with the
  claims never assessed).
- 13/108 family positives cite the family's article for something else: 12 of 24 `sunum` rows and
  one `indirim_fiyat` row. The label is what the Board cited; Article 18 is broad.

## All 12,137 cases against the originals

| Field that differs | DOCX (11,095) | PDF (1,042) |
| --- | ---: | ---: |
| verdict | 0 | 0 |
| cited articles | 0 | 0 |
| findings | 0 | 266 |
| respondent | 301 | 565 |
| ad description | 325 | 569 |
| decision (not a model input) | 136, of which 103 are a stray next-sector heading "GIDA" | 305 |

Verdicts and articles were compared by running the repo's own `parse_outcome` and `parse_articles`
on the independently extracted text, so this tests the text, not those two functions. The hand
sample tests the functions.

**PDF word order.** `pypdfium2` and xpdf agree with each other and not with the parsed file in 264
findings and 301 decisions. A rendered page confirms it (meeting 337, file 2023/5913: the penalty
sentence is broken apart). Findings end in fragments such as "sorunundan çarpıklığı bacak"
(`rk289-2019-2567`), and decision words move into findings (`rk337-2023-960`).

**Respondent.** The next field label is often not recognised. In 530 of the 911 cases it has extra
spaces ("Şikayet  Edilen  Reklam", only partly normalised before parsing); others are spelled
"Reklâm" or "Reklam/TU", have no colon or do not start a line. The respondent then absorbs the ad
description, `ad_description` is left empty, and the model loses the description. "Şikayet
Edilenler" lands in the file number instead.

**Advertiser exclusion.** In the proposed pool, 208 cases (1,218 rows) belong to advertisers that
appear in calib or test, among them 78 of 858 `genel` clears, 50 of 760 `indirim_fiyat`, 21 of 367
`sunum` and 9 of 391 `ortulu_reklam` positives. The largest are A101 (Yeni Mağazacılık), Migros,
BİM and Vodafone. Causes: the absorbed text above, `str.lower()` turning "İ" into two code points,
"A. Ş." written with a space, and spelling variants.

**Repeated file numbers.** 130 file numbers appear in several old meetings and 16 of them change
verdict, but never for the same advertiser (2023/168 is a doctor at 331 and Şikayetvar at 340).
They are not conflicting labels for one ad. Keeping only the latest decision per file number would
delete unrelated cases; the filter drops an earlier decision only for the same advertiser (14).

**Under-cited negatives.** A family negative on a violation case can hide a breach the Board
described without citing the family's article.

| Rule | Old negatives with the family's wording | Read / under-cited | Rough share of old negatives |
| --- | --- | --- | --- |
| ortulu_reklam | 9 / 9,235 | 9 / 8 | 0.1% |
| sunum | 107 / 9,115 | 8 / 2, 2 borderline | 0.3–0.6% |
| indirim_fiyat | 19 / 8,508 | 8 / 1 | under 0.1% |
| haksiz_uygulama | 33 / 8,093 | 8 / 0 | about 0 |
| ispat | 298 / 4,824 (6.2%) | 12 / 9 | about 5% (343–364: about 1%) |

Among decisions that say a claim was not proven, the share citing neither Article 8 nor 9 is 2.5%
(234–285), 6.5% (286–318), 17.6% (319–342), 6.2% (343–364) and 0 of 56 (365–374). The eight-of-nine
`ortulu_reklam` misses include six decisions from one batch in meeting 299. Violations with no
parsed article list (15.9% in 2015–16, 0.7% in 319–342) produce only a `genel` row, so they cost
rows without mislabelling any.

**Smaller parser points.** 134 decisions are "unknown", most of them with verdict wording the
pattern misses (lost rows, not wrong ones). The last decision of a bulletin can absorb an appended
annex
(`rk309-2021-1478` contains the influencer guideline). The source itself has typos such as "71" for
7/1.

## Do old findings leak the verdict more than meetings 343–364?

**Yes, moderately.** Quoted ad copy was cut out, and markers counted in what the Board wrote
around it. Share of cases, violations / clears:

| Findings from | Verdict wording | Advertiser's defence | Text after the closing phrase | Any marker |
| --- | --- | --- | --- | --- |
| B 234–285 | 12.7 / 3.4% | 0.6 / 1.7% | 0.3 / 0.8% | 19.3 / 8.8% |
| C 286–318 | 9.5 / 3.8% | 1.7 / 1.9% | 1.6 / 1.6% | 17.2 / 9.8% |
| D 319–342 | 3.5 / 1.0% | 0.4 / 1.4% | 4.2 / 1.4% | 13.5 / 6.1% |
| all old 234–342 | 8.6 / 2.6% | 0.9 / 1.6% | 2.0 / 1.3% | 16.7 / 8.1% |
| 343–364 (current train) | 3.7 / 1.3% | 0.2 / 0.6% | 0.0 / 0.0% | 9.5 / 4.1% |

"Any marker" also counts statements that something is missing (7.0 / 3.8% old, 5.9 / 2.2% current)
and field labels or decision openings inside findings. For old violations the verdict-wording rate
is 8.6% (95% interval 8.0–9.1) against 3.7% (3.1–4.5). Typical wording is "procedures that must be
done by doctors", "not permitted in beauty salons" and "creating demand". Of 15 hits read from each
side, 13 were the Board's own wording; the other two were ad copy that the quote removal missed.
Text after the closing phrase in era D is mostly the PDF scrambling.

A bag-of-words model predicting the overall verdict (10 draws of 300 clears and 1,500 violations,
folds grouped by advertiser; AUROC):

| Input | B | C | D | all old | 343–364 |
| --- | --- | --- | --- | --- | --- |
| findings with quoted ad copy removed | 0.862 | 0.862 | 0.860 | 0.846 | 0.818 |
| quoted ad copy only | 0.841 | 0.798 | 0.737 | 0.780 | 0.744 |
| findings as trained | 0.881 | 0.872 | 0.868 | 0.859 | 0.840 |

The gap is small, and quoted ad copy alone is also easier to classify in B and C, so part of it is
a different mix of cases. The marker rates are the clearer evidence. Current train has the same
kinds of wording at a lower rate; this audit leaves it alone.

## Article numbering and amendments

Read from the Official Gazette (resmigazete.gov.tr, `eskiler/YYYY/MM/YYYYMMDD-N.htm`).

| Published (gazette no.), item | Changes that touch the rule families |
| --- | --- |
| [10/1/2015 (29232)](https://www.resmigazete.gov.tr/eskiler/2015/01/20150110-5.htm) | the regulation |
| [25/12/2015 (29573)](https://www.resmigazete.gov.tr/eskiler/2015/12/20151225-1.htm), [31/12/2017 (30287)](https://www.resmigazete.gov.tr/eskiler/2017/12/20171231-3.htm) | commencement of 8(2) only |
| [4/1/2017 (29938)](https://www.resmigazete.gov.tr/eskiler/2017/01/20170104-2.htm) | Article 8 amended; Article 9 rewritten; 20(1) subtitle timing |
| [31/8/2018 (30521)](https://www.resmigazete.gov.tr/eskiler/2018/08/20180831-13.htm), [3/2/2021 (31384)](https://www.resmigazete.gov.tr/eskiler/2021/02/20210203-2.htm) | annex items 19 and 20 |
| [28/12/2018 (30639)](https://www.resmigazete.gov.tr/eskiler/2018/12/20181228-10.htm) | new 8(1)(a), later letters shift; **24/A added**, in force 30/6/2019 |
| [12/10/2019 (30916)](https://www.resmigazete.gov.tr/eskiler/2019/10/20191012-2.htm) | Articles 15, 24/A, 27 |
| [1/2/2022 (31737)](https://www.resmigazete.gov.tr/eskiler/2022/02/20220201-6.htm), in force 1/3/2022 | 13(10); 14(1) prior price must be shown; 14(3) lowest price of the previous 30 days; **28/A–C added** |
| [1/7/2026 (33297)](https://www.resmigazete.gov.tr/eskiler/2026/07/20260701-9.htm), in force 1/8/2026 | 14(3) now 10 days, 14(5)–(7); 18(8); **23/A added**; 28/B rewritten; 28/C |

Base article numbers used by the rule families did not move between 2015 and 2026. Letters inside
8(1) did.

Corrections to the data note:

- **23/A (influencers) was added on 1/7/2026, in force 1/8/2026**, not on 28/12/2018. The 2018
  amendment added 24/A (food advertising and children). The data note's cut of `ortulu_reklam` at
  July 2019 has no basis. No decision in meetings 227–364 cites 23/A; 32 in meeting 374 do. Influencer
  cases before then were decided under Articles 22 and 23 (26 of 275 such violations in meetings
  309–342 also cite the Board's May 2021 influencer guideline). So old and current training rows are
  alike on 23/A.
- The 30-day prior-price rule came in 2022 and the 10-day rule in 2026. Stating stock and dates was
  required from 2015.
- 12 decisions at meetings 284 and 291 cite "28/A" before that article existed, all as "28, 28/A",
  mostly about 2018 tax cuts not passed on to prices. It appears to mean Article 28 with annex part
  A. The family is unaffected.

The rule cards quote today's text, including 23/A and the 10-day rule, which no training decision
applied, old or current. For discounts there is an extra gap before March 2022: an old ad not found
in breach may have omitted the prior price that is now required. This audit did not re-judge old ads
under current law.

## The filter

```
python -I -X utf8 scripts/09_filter_old_cases.py --cases old_cases.jsonl \
    --bulletins bulletins-old --out dist/old_train_rows.jsonl
```

`uyum/oldcases.py` holds the rules. Cases, 12,137 in, 8,595 kept: outside 234–342 515; advertiser in
calib/test 1,782; verdict wording, defence or structural bleed in findings 1,031; no verdict 133;
no findings 32; scope or procedural clear 26; decided again later for the same advertiser 14; PDF
original without findings 4; no respondent 3; duplicate 2. Rows: a family negative gets no row when
the violation's reasoning uses that family's wording (`ortulu_reklam`, `sunum`, `indirim_fiyat`,
`ispat`); 10 rows per advertiser per bucket; classes matched as above.

Output: 31,405 `train` rows (written with LF), sha256
`bf7f7dd7d84654758aa047c3c50eb12730975edb7319a89d09f060e0a7e0c373`, with no calib/test advertiser,
case ID or identical findings text. Without `--bulletins` the PDF meetings are left out (28,155
rows). The rows are written to `dist/` and are not merged into `data/dataset/`.

Advertiser matching errs towards dropping rows. It cannot see brand groups under different legal
names (TTNet and Türk Telekom, for example).

## Found in existing files, not changed

- `data/dataset/train.jsonl` (board-citations-v2): 234 rows from 39 cases share an advertiser with
  calib or test, for the same name-normalisation reasons.
- 61 cases in `data/cases.jsonl` have a respondent with the ad description attached; in most the
  label has extra spaces that `uyum.bulletins` does not allow.
- `release.json` hashes the CRLF form of the dataset files. A git checkout gives LF, so a plain
  hash check fails although the content matches.

## Limits

- One AI reviewer, no lawyer. Per-rule intervals are wide.
- The wording screens find only what they name, and the under-citation shares rest on 8–12 reads
  per rule.
- The leakage markers are heuristics.
- Nothing was trained. Whether the rows help is unknown; compare with and without them, choose
  thresholds on calibration only, and report agreement with the Board's findings.

## Reproduce

Inputs are the parsed old cases and original files from the data-note checkout; both are untracked.
DOCX needs only the standard library; PDF needs `pypdfium2`.

```
python -I -X utf8 scripts/08_audit_old_labels.py sample    --cases old_cases.jsonl
python -I -X utf8 scripts/08_audit_old_labels.py compare   --cases old_cases.jsonl --bulletins bulletins-old
python -I -X utf8 scripts/08_audit_old_labels.py packets   --cases old_cases.jsonl --bulletins bulletins-old --out DIR
python -I -X utf8 scripts/08_audit_old_labels.py summarize
python -I -X utf8 scripts/08_audit_old_labels.py leakage   --cases old_cases.jsonl --bulletins bulletins-old
python -I -X utf8 scripts/10_old_label_checks.py --cases old_cases.jsonl --extra dist/old_train_rows.jsonl
python -m pytest tests/test_oldcases.py
```

The full suite on the audit machine: 43 passed; 2 endpoint tests failed because `fastapi` is not
installed, and the 7 model tests could not load Muse Glimmer on `transformers` 5.0.0 (the project
pins 5.15.0). Run it again in the project environment before merging.

In [audit-old-labels/](audit-old-labels/): `sample.jsonl`, `judgments.jsonl` (my reading of each
sampled row), `targeted_negatives.jsonl`, and the generated `error_rates.json`, `fidelity.json`,
`leakage.json`, `checks.json` and `filter.json`. The xpdf cross-check and the rendered page were
one-off and are not scripted.
