# Issue #22: older Board bulletins as rare-class training data

Research note, 4 December 2026. This is a data assessment, not a training run. No model labelled any row, and `data/cases.jsonl`, `data/dataset/` and `runs/` were not changed.

## Summary

- The official index publishes **225 meeting-numbered entries, 150–374**. Meetings 343–374 are already in the repo. Meetings **227–342** are older files in DOCX/PDF; I downloaded and parsed 227–342 into a separate file.
- **12,137 cases parsed** from 12,511 `Dosya No` markers across 116 meeting numbers. Two numbers (295, 296) are reasoned-decision files, not bulletins, and contain no case list. 346 blocks had no `Değerlendirme/Karar` field (mostly postponed) and are correctly skipped.
- After removing advertisers that appear in calib or test (365–374), the older meetings add **858 `genel` cleared**, **391 `ortulu_reklam` violations**, **367 `sunum` violations** and **760 `indirim_fiyat` violations** before the dev holdout.
- V2’s reported counts are reproduced exactly: `grouped_dev_split(..., 300)` on the current train file gives **171/157/205/261**. With the older data, the same pipeline gives **1,028/553/577/1,025**; the gain is **+857/+396/+372/+764**.
- `balanced_sample` is currently capped by `genel`/`ortulu` at **314 examples per bucket** (3,140 rows). With the older data every rare bucket exceeds 400, so the full **400 per bucket / 4,000 rows** can be used.
- **Recommendation:** add meetings **234–342 to train only**, dedupe case IDs, keep calib/test byte-identical, and run an ablation between “all old data” and a conservative post-amendment subset. Do not use meetings 150–233 (pre-2015 regulation) or commercial legal databases.

## 1. What is published, and what was downloaded

The official page is [Reklam Kurulu Kararları](https://ticaret.gov.tr/tuketici/ticari-reklamlar/reklam-kurulu-kararlari) (viewed 4 December 2026). It lists meeting 374 down to 150. The first part is HTML paragraphs with direct links; the oldest meetings (150–198) are in a table at the bottom of the same page.

| Meetings | Dates | Format | Status in this note |
| --- | --- | --- | --- |
| 343–374 | Mar 2024 – Oct 2026 | PDF | already in `data/cases.jsonl` |
| 337–342 | Sep 2023 – Feb 2024 | PDF | downloaded, parsed, used |
| 234–336 | Mar 2015 – Aug 2023 | DOCX (289 is PDF) | downloaded, parsed, used |
| 232–233 | Jan–Feb 2015 | DOCX | downloaded, parsed, **not used** (transitional) |
| 227–231 | Aug–Dec 2014 | DOCX | downloaded, parsed, **not used** (pre-2015 regulation) |
| 199–226 | before 2014 | .doc | listed; not downloaded (pre-2015) |
| 150–198 | before 2014 | .doc / .zip | listed; not downloaded (pre-2015) |

Why 2015 matters: the current **Ticari Reklam ve Haksız Ticari Uygulamalar Yönetmeliği** was published in Resmî Gazete 29232 on **10 January 2015** ([mevzuat.gov.tr](https://www.mevzuat.gov.tr/File/GeneratePdf?mevzuatNo=20435&mevzuatTur=KurumVeKurulusYonetmeligi&mevzuatTertip=5)). Meetings 227–231 are 2014 files and cite the previous regulation: the parser found **0 article citations** in all 339 parsed 2014 cases. Meetings 232–233 are the first 2015 meetings but still mostly use the old citation style; I excluded them to keep the cut clean at 234 (10 March 2015).

Representative direct links (the full 227–342 list is in Appendix A):
- [Meeting 342, 13 Feb 2024, PDF](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_342_Basın_Bülteni 08.03.2024.pdf>)
- [Meeting 337, 12 Sep 2023, PDF](https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_337_Reklam_Kurulu_Basin_Bulteni.pdf)
- [Meeting 300, 11 Aug 2020, DOCX](https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/300_Reklam_Kurulu_Bulteni.docx)
- [Meeting 289, 8 Oct 2019, PDF](https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_289_Reklam_Kurulu_Basin_Bulteni.pdf)
- [Meeting 231, 9 Dec 2014, DOCX (not used)](https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_231_Bulten.docx)
- [Meeting 226, 15 Jul 2014, .doc (not used)](https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/a3823f54c8c24c46cd329afbe3e99004.doc)
- [Meeting 198, .doc (not used)](https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/592252cf253e55b92007b5c89501a47d.doc)
- [Meeting 150, .doc (not used)](https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/e9807bc0d0ed63f73b79dfc29a4eee30.doc)

## 2. Method, and how each number was produced

**Download.** One request at a time, `User-Agent: Mozilla/5.0`, 3-second pause, into `data/raw/bulletins-old/` (not committed). The server reset one connection after a long uninterrupted run; I resumed in batches of 7–8 with a 10–20 s pause. No login, paywall or commercial site was used. `https://ticaret.gov.tr/robots.txt` returns HTTP 500 and the page has no explicit scraping licence; this is public government material, so keep the PDFs local and do not redistribute them.

**Text conversion.** DOCX: read `word/document.xml` with the standard library, one paragraph per line, tables as tab-separated rows. PDF: `pdfminer.six 20260107` (`pdf2txt.py`), because `pdftotext` (poppler) is not installed on this machine. This differs from `scripts/01_fetch_and_parse.py`, which uses `pdftotext -layout`; it is a residual formatting risk, not a label change.

**Parsing.** No change to `uyum/bulletins.py`. Before calling `parse_bulletin`, the text was normalised for common DOCX/PDF artefacts: double spaces inside field labels (`Şikayet  Edilen`), `Değerlendirme / Karar`, `Reklamın Yayınlandığı Mecra`, and missing list numbers (insert a `1)` marker before each `Dosya No` when the DOCX lost its automatic numbering). Output: `data/raw/old_cases.jsonl`, one case per line, same schema as `data/cases.jsonl`.

**Advertiser exclusion.** The old and current cases were combined and passed through `uyum.dataset.build_examples`. Because every old meeting is ≤342, `build_examples` maps it to `train` and drops any row whose `advertiser_key` appears in calib (365–369) or test (370–374). After the 2015 cutoff this removed 1,601 of 11,622 old cases. The calib and test files were not touched.

**V2 baseline.** The issue’s 171/157/205/261 are not the raw `data/dataset/train.jsonl` counts (174/165/214/269). They are the counts after the notebook’s 300-row grouped dev holdout. I reproduced them exactly with `grouped_dev_split(rows, 300)` on the five trained rules, which validates the comparison method.

**Counts.** A “row” is one `(case, rule)` example. “Unique cases” de-duplicates by `case_id`; cross-meeting repeats of the same `file_no` are discussed in 4.1. The tables below use unique cases where the issue says “unique”; the within-meeting difference is at most 3 rows.

## 3. Parse results

Overall: **12,137 parsed / 12,511 `Dosya No` markers = 97.0%**. The gap is mostly undecided files: 346 blocks have no `Değerlendirme/Karar` field and are skipped by design. The parser missed 68 blocks that do have a decision field; after de-duplication and the 2015 cutoff this is **47 unique files** (0.4% of decided files). Their citation lists were mostly 26/32/7 or empty; only **one** would add an `indirim_fiyat` positive (`rk304-2019-8494`, cited 13) and none would add `ortulu_reklam` or `sunum`.

| Year | Meetings | Expected | Parsed | Parse % | Violations | Clears | With articles |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2014 | 5 | 339 | 339 | 100.0% | 328 | 10 | 0 |
| 2015 | 12 | 921 | 918 | 99.7% | 760 | 156 | 449 |
| 2016 | 12 | 865 | 859 | 99.3% | 731 | 101 | 672 |
| 2017 | 12 | 911 | 883 | 96.9% | 772 | 100 | 730 |
| 2018 | 12 | 1103 | 1077 | 97.6% | 942 | 99 | 886 |
| 2019 | 12 | 1008 | 953 | 94.5% | 860 | 69 | 800 |
| 2020 | 11 | 938 | 875 | 93.3% | 765 | 96 | 742 |
| 2021 | 12 | 2010 | 1921 | 95.6% | 1697 | 209 | 1647 |
| 2022 | 13 | 2163 | 2096 | 96.9% | 1828 | 264 | 1809 |
| 2023 | 11 | 1906 | 1871 | 98.2% | 1646 | 225 | 1639 |
| 2024 | 2 | 347 | 345 | 99.4% | 297 | 48 | 297 |

The “with articles” column shows the under-citation problem: 2015 has 449/918 parsed cases with a usable citation list (48.9%); 2023 has 1,639/1,871 (87.6%). Family labels are therefore a **lower bound** for older meetings, especially 2015–2016.

### Spot checks against the bulletin text

- **`rk330-2022-1801`** (meeting 330, 14 Feb 2022, Instagram account `vegan_tariflerim`). The findings quote the `@itznutz` recommendation; the decision calls it “örtülü reklam”. Parsed label: violation. Parsed articles include `22/1`, `22/2`, `23/1-a`, `23/1-b`, `23/1-c`. Match.
- **`rk330-2022-4673`** (Vodafone “Redli Fırsat 18GB Sosyal Paket”). The decision says the ad showed 209 TL instead of 79 TL but only the first 3 months were discounted; the later 99 TL was behind “Kullanım koşulları”. Parsed label: violation. Parsed articles include `13/1`, `13/2`, `13/10`, `18/1`–`18/7`. Match.
- **`rk330-2022-4984`** (TTNet “İlk Ay Bizden”). The decision says the complaints were “aykırı olmadığına”. Parsed label: clear; parsed articles: `[]`. Match.
- **`rk342-2023-7280`** (meeting 342, 13 Feb 2024, PDF). The decision says the campaign ran 14 April–6 September 2023 but the poster did not show the validity period. Parsed label: violation; parsed articles include `13/1`, `13/2`, `13/9`, `18/1`–`18/7`. Match.

A fifth check on a clear PDF case (meeting 338, 139/140 parsed) and a DOCX case (meeting 300, 61/65) also matched. The four cases above are the ones to re-open if a reviewer wants a manual audit trail.

## 4. New rare-class examples

### 4.1 Counts after calib/test advertiser exclusion

| Rule | Rare class | V2 fit (reproduced) | Current train file | Old rows | Old unique cases | Combined fit | Gain |
| --- | --- | --- | --- | --- | --- | --- | --- |
| genel | cleared | 171 | 174 | 858 | 858 | 1028 | +857 |
| ortulu_reklam | violation | 157 | 165 | 391 | 390 | 553 | +396 |
| sunum | violation | 205 | 214 | 367 | 367 | 577 | +372 |
| indirim_fiyat | violation | 261 | 269 | 760 | 757 | 1025 | +764 |

“Old rows” is the pre-dev holdout count: old examples with `meeting ≤ 342` after the calib/test advertiser exclusion. “Combined fit” applies the same 300-row grouped dev holdout to the combined pool; the gain is the difference from V2. The raw old rows are 858/391/367/760 (unique cases 858/390/367/757); the fit gains are slightly different because the dev holdout moves a few groups.

**Cross-meeting duplicates.** 130 `file_no`s appear in more than one old meeting (267 rows, usually a re-decision or appeal). The table above counts each decision, matching how the current dataset counts rows. Keeping only the **latest** decision per `file_no` gives **851/379/359/750** (combined fit 1,021/542/572/1,015); keeping the earliest gives 853/382/362/743. The 400-per-bucket cap is reached either way.

### 4.2 By year (old rows, after advertiser exclusion, before dev)

| Year | All old rows | genel cleared | ortulu violation | sunum violation | indirim violation |
| --- | --- | --- | --- | --- | --- |
| 2015 | 3250 | 101 | 3 | 11 | 20 |
| 2016 | 4257 | 71 | 4 | 19 | 27 |
| 2017 | 4478 | 65 | 14 | 53 | 60 |
| 2018 | 5420 | 67 | 18 | 39 | 54 |
| 2019 | 4766 | 50 | 20 | 26 | 60 |
| 2020 | 4582 | 71 | 56 | 13 | 58 |
| 2021 | 9640 | 131 | 85 | 29 | 146 |
| 2022 | 10424 | 155 | 90 | 82 | 165 |
| 2023 | 9121 | 116 | 87 | 82 | 142 |
| 2024 | 1530 | 31 | 14 | 13 | 28 |

Meeting 330’s bulletin says “14 Şubat 2022” (a source typo; meeting 329 is January 2023 and 331 is March 2023), so its 138 cases are counted under 2022 in this table. This does not affect the split because every old meeting is `train`.

### 4.3 Advertiser diversity and concentration

| Rule | Distinct advertisers | Not in current train | Largest advertiser | Rows from it |
| --- | --- | --- | --- | --- |
| genel | 601 | 572 | `yeni mağazacılık a101` | 22 |
| ortulu_reklam | 295 | 285 | `hürhaber medya matbaa` | 49 |
| sunum | 288 | 270 | `faal kargo taşımacılık` | 10 |
| indirim_fiyat | 604 | 565 | `yeni mağazacılık a101` | 13 |

One publisher dominates the old `ortulu_reklam` positives: `hürhaber medya matbaa` accounts for 49/391 rows (12.5%), because a single meeting decided many files against the same publisher. The `genel` top row is A101 under two normalized keys (22 + 16 rows), so its effective concentration is 38/858 (4.4%). These are not 391 independent advertisers; dedupe and cap per-advertiser contribution before training.

### 4.4 Training-budget effect

|  | Current data | With 234–342 |
| --- | --- | --- |
| Fit-pool rows | 12352 | 60285 |
| Smallest rare bucket | 157 | 553 |
| `balanced_sample` quota per bucket | 314 | 400 |
| Total sampled training rows | 3140 | 4000 |

V2 is limited by the `ortulu_reklam` bucket (157 rows), so `balanced_sample` uses 314 per bucket and 3,140 rows total. With the old data the smallest rare bucket is 553, so the 400-per-bucket cap is reached and the run can use 4,000 rows. This is the main modelling benefit: the rare buckets stop being the bottleneck and no longer need heavy oversampling.

### 4.5 Conservative variant

If historical rule drift is a concern, keep the old data only where the current article text is closest to the decision date:

| Rule | Filter | Old rows kept |
| --- | --- | --- |
| genel | all 2015–2024 | 858 |
| ortulu_reklam | meeting date ≥ 2019-07-01 (after 23/A took effect) | 345 |
| sunum | all 2015–2024 | 367 |
| indirim_fiyat | meeting date ≥ 2022-03-01 (after the 2022 amendment) | 277 |

This still gives **858/345/367/277**. The smallest bucket is 277, so `2 × 277 > 400` and `balanced_sample` still reaches its 400-per-bucket cap. It is a reasonable first ablation, not a reason to discard the rest.

## 5. Label risk

### 5.1 Regulation amendments and article numbering

The 2015 regulation has been amended several times: 25/12/2015, 4/1/2017, 31/12/2017, 31/8/2018, 28/12/2018, 12/10/2019, 3/2/2021, 1/2/2022 and 1/7/2026. The **base article numbers used by the rule families did not change** between 2015 and 2024: 22/23 for undisclosed advertising, 13/14 for price, 8/9 for substantiation, 18–21 for presentation, 28–31 for unfair practices. The changes are additive or textual:
- **23/A** (social-media influencers) was added by RG 28/12/2018-30639 and took effect **30 June 2019**. Pre-2019 influencer cases were decided under 22/23; they are still valid `ortulu_reklam` examples, but the specific disclosure duty in 23/A did not exist yet.
- **28/A, 28/B, 28/C** were added by RG 1/2/2022-31737 and took effect **1 March 2022**. This affects `haksiz_uygulama`, not the four rules here.
- **Article 14** gained the 10-day prior-price rule and stock/date requirements in the 2022 amendment; the 1/7/2026 amendment changed it again (effective 1/8/2026). A 2016 `indirim_fiyat` positive was decided under a narrower Article 14 than the card the model sees today.

The practical risk is **rule-content drift**, not renumbering: the label says “the Board found this article breached at the time”, while the rule card quotes the current text. This is why I would run the conservative variant as an ablation and not assume the 2015–2021 discount cases teach the current Article 14.

### 5.2 Under-citation and negative noise

Older decisions often cite Article 7 (truthfulness) and Article 32 (sanction) rather than the specific family. That makes old **positives a lower bound**, but it also makes old **negatives noisy**: a 2016 ad that would today be cited under Article 14 may appear as `indirim_fiyat = 0` because the Board did not cite 14 at the time. Adding all old cases therefore adds a lot of old negatives, not just rare positives. The training run should compare:
- (a) all old rows, as `build_examples` produces them; and
- (b) old rare positives + the existing current negatives.
The second option avoids teaching the model that older ad styles are clean, at the cost of a smaller, less diverse negative pool.

### 5.3 Parser and duplication risks

- **47 unique decided files missed** by the parser after the 2015 cutoff (68 blocks overall). Only one potential `indirim_fiyat` positive; the rest cite 26/32/7. Low impact, but fix the whitespace-tolerant field labels before a production rebuild.
- **29 duplicate `case_id`s** in the old parse (e.g. `rk273-2018-1020` three times). De-duplicate by `(meeting, file_no)` before counting; the tables above already report unique cases where it matters.
- **130 `file_no`s appear in more than one old meeting** (267 rows). These are usually re-decisions or appeals; keeping both inflates the “unique” count. **19 of the 130 change label** between meetings (for example `2023/168` is a violation at meeting 331 and clear at 340). Keeping both would give the model contradictory labels for the same ad. Keeping the latest decision gives 851/379/359/750, still above the cap. Decide explicitly before training.
- **33 old cases have an empty respondent** after parsing, so the calib/test advertiser check cannot be applied to them. They stay in the pool as `group = case_id`. Manually check or drop them.
- **Advertiser normalisation is a heuristic.** `advertiser_key` strips company suffixes and keeps the first three tokens. It removed 1,601 old cases because the advertiser appears in calib/test, which is conservative, but it can miss spelling variants. Spot-check the largest advertisers before the next run.
- **Meeting 330’s bulletin says “14 Şubat 2022”** although meeting 329 is January 2023 and 331 is March 2023. This is a typo in the source, not a parser error; it only matters for date-filtered variants. All old data is train, so it does not affect the split.

### 5.4 Cleared cases are still disputes, not clean ads

The old pool has 1,351 clear cases (858 after advertiser exclusion). Only 5 mention “itiraz”, 18 mention the old 4077 law and 21 mention “mülga”; most are ordinary Board clearances, but the same README caveat applies: these are **disputes the Board cleared**, not a random sample of compliant ads. They help the `genel` cleared class but will not fix the missing compliant look-alikes.

## 6. Other sources of labelled examples

| Source | What it gives | Licence / terms | Fit for this task |
| --- | --- | --- | --- |
| Official Reklam Kurulu bulletins | Board decisions, findings, cited articles, verdict | Public government press releases; no explicit licence found; robots.txt returns 500; do not redistribute PDFs | Best source; used here |
| mevzuat.gov.tr regulation text | Current and historical article text | Official legislation; public | Already used for rule cards |
| RÖK (Reklam Özdenetim Kurulu) | Advisory self-regulatory opinions and case summaries | Public site, no bulk dataset or reuse licence found | Different (advisory) labels; ask permission; not a substitute for Board labels |
| RTÜK decisions | Broadcast-advertising violations under law 6112 | Public decisions; no bulk export; terms unclear | Different legal regime and medium; not directly comparable |
| Yargı PRO, LEXPERA and similar | Searchable legal decisions | Commercial/login; terms prohibit automated collection | Do not scrape; not a dataset |
| Kaggle / Hugging Face | Turkish complaint, court and review datasets | Varies (CC-BY-SA, unknown, custom) | No Turkish ad-compliance dataset found; complaint/court labels are not Board labels |
| Academic studies | e.g. a 2011–2015 study of 873 TV-ad Board decisions | Usually no released dataset | Contact authors; not a turnkey source |
| Team-collected `data/ads/` | Team-labelled compliant and violating creatives | Own work; consent still needed for public use | Best source for compliant look-alikes and minimal pairs; not a rare-class Board substitute |

Search date 4 December 2026; not exhaustive and not legal advice. The only source I would use without a new permission is the official bulletin archive.

## 7. Recommendation

1. **Add meetings 234–342 to `train` only.** Keep the calib/test files and their advertisers byte-identical. Do not use 150–233.
2. **Use a new dataset version (`board-citations-v3`)** and record the counts in `release.json`; do not overwrite `board-citations-v2` in place.
3. **Dedupe duplicate case IDs**, decide how to handle the 130 `file_no`s repeated across meetings (latest decision gives 851/379/359/750), and audit the 33 empty-respondent rows.
4. **Run two ablations:** all old rows vs the conservative subset (genel all; `ortulu` ≥2019-07; `sunum` all; `indirim` ≥2022-03). The main risk is old negative noise, not the rare positives.
5. **Manually audit 50 random old positives and 50 old clears** before training, with special attention to the top advertisers and the 2015–2016 under-citation period.
6. **Fix the parser** to accept flexible whitespace in field labels and to de-duplicate `Dosya No` repeats. This is a small change to `uyum/bulletins.py` and should come with a regression test on one DOCX and one PDF.
7. **Do not start a training run in this issue.** The expected effect is already clear: the rare bucket rises from 314 to 400 per bucket, and the fit pool from 12,352 to 60,285 rows; whether that improves test AUROC is a V3 run decision.

## Appendix A: parsed meetings 227–342, with links

All links are from the official index on 4 December 2026. “Parsed/expected” is `parse_bulletin` output over `Dosya No` occurrences. Meetings marked “no” were downloaded but excluded from the counts; 295 and 296 are reasoned-decision files with no case list.

| Meeting | Date | Source | Parsed/expected | Viol. | Clear | With articles | Used |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 227 | 2014-08-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_227_Bulten.docx>) | 61/61 | 61 | 0 | 0 | no (pre-2015) |
| 228 | 2014-09-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_228_Bulten.docx>) | 65/65 | 65 | 0 | 0 | no (pre-2015) |
| 229 | 2014-10-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_229_Bulten.docx>) | 64/64 | 63 | 0 | 0 | no (pre-2015) |
| 230 | 2014-11-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_230_Bulten.docx>) | 72/72 | 72 | 0 | 0 | no (pre-2015) |
| 231 | 2014-12-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_231_Bulten.docx>) | 77/77 | 67 | 10 | 0 | no (pre-2015) |
| 232 | 2015-01-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_232_Bulten.docx>) | 81/81 | 74 | 7 | 0 | no (transitional) |
| 233 | 2015-02-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_233_Bulten.docx>) | 95/95 | 86 | 9 | 2 | no (transitional) |
| 234 | 2015-03-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_234_Bulten.docx>) | 73/73 | 55 | 18 | 24 | yes |
| 235 | 2015-04-22 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_235_Bulten.docx>) | 106/106 | 89 | 17 | 54 | yes |
| 236 | 2015-05-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_236_Bulten.docx>) | 73/73 | 58 | 15 | 31 | yes |
| 237 | 2015-06-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_237_Bulten.docx>) | 54/54 | 41 | 13 | 34 | yes |
| 238 | 2015-07-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_238_Bulten.docx>) | 119/119 | 99 | 20 | 79 | yes |
| 239 | 2015-08-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_239_Bulten.docx>) | 72/72 | 65 | 6 | 52 | yes |
| 240 | 2015-09-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_240_Bulten.docx>) | 56/56 | 40 | 16 | 34 | yes |
| 241 | 2015-10-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_241_Bulten.docx>) | 60/61 | 48 | 12 | 45 | yes |
| 242 | 2015-11-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_242_Bulten.docx>) | 56/57 | 48 | 7 | 43 | yes |
| 243 | 2015-12-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_243_Bulten.docx>) | 73/74 | 57 | 16 | 51 | yes |
| 244 | 2016-01-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_244_Bulten.docx>) | 85/85 | 78 | 7 | 73 | yes |
| 245 | 2016-02-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_245_Bulten.docx>) | 65/65 | 51 | 5 | 46 | yes |
| 246 | 2016-03-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_246_Bulten.docx>) | 89/89 | 73 | 12 | 68 | yes |
| 247 | 2016-04-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_247_Bulten.docx>) | 103/103 | 90 | 11 | 76 | yes |
| 248 | 2016-05-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_248_Bulten.docx>) | 93/94 | 76 | 13 | 64 | yes |
| 249 | 2016-06-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_249_Bulten.docx>) | 52/57 | 40 | 8 | 37 | yes |
| 250 | 2016-07-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_250_Bulten.docx>) | 47/47 | 44 | 2 | 43 | yes |
| 251 | 2016-08-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_251_Bulten.docx>) | 41/41 | 32 | 8 | 32 | yes |
| 252 | 2016-09-20 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_252_Bulten.docx>) | 108/108 | 99 | 9 | 92 | yes |
| 253 | 2016-10-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_253_Bulten.docx>) | 72/72 | 58 | 13 | 54 | yes |
| 254 | 2016-11-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_254_Bulten.docx>) | 51/51 | 45 | 6 | 42 | yes |
| 255 | 2016-12-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_255_Bulten.docx>) | 53/53 | 45 | 7 | 45 | yes |
| 256 | 2017-01-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_256_Bulten.docx>) | 65/65 | 55 | 9 | 53 | yes |
| 257 | 2017-02-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_257_Bulten.docx>) | 55/55 | 44 | 10 | 41 | yes |
| 258 | 2017-03-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_258_Bulten.docx>) | 83/84 | 71 | 12 | 68 | yes |
| 259 | 2017-04-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_259_Bulten.docx>) | 65/67 | 61 | 3 | 56 | yes |
| 260 | 2017-05-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_260. RK. Basın Bülteni.docx>) | 54/55 | 48 | 6 | 45 | yes |
| 261 | 2017-06-20 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_261. RK Basın Bülteni.docx>) | 95/97 | 81 | 12 | 78 | yes |
| 262 | 2017-07-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_262. RK Basın Bülteni.docx>) | 90/103 | 78 | 12 | 73 | yes |
| 263 | 2017-08-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_263_Bulten.docx>) | 50/50 | 45 | 4 | 43 | yes |
| 264 | 2017-09-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_264. RK Basın Bülteni.docx>) | 41/41 | 37 | 4 | 33 | yes |
| 265 | 2017-10-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_265_Bulten.docx>) | 107/114 | 94 | 12 | 89 | yes |
| 266 | 2017-11-21 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_266_Bulten.docx>) | 85/85 | 79 | 6 | 74 | yes |
| 267 | 2017-12-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_267_Bulten.docx>) | 93/95 | 79 | 10 | 77 | yes |
| 268 | 2018-01-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_268_Bulten.docx>) | 68/71 | 56 | 11 | 54 | yes |
| 269 | 2018-02-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_269_Bulten.docx>) | 76/76 | 58 | 14 | 53 | yes |
| 270 | 2018-03-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_270_Bulten.docx>) | 99/103 | 87 | 5 | 85 | yes |
| 271 | 2018-04-17 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_271_Bulten.docx>) | 69/70 | 62 | 6 | 61 | yes |
| 272 | 2018-05-16 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_272_Bulten.docx>) | 69/70 | 54 | 8 | 50 | yes |
| 273 | 2018-06-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_273_Bulten.docx>) | 167/169 | 160 | 5 | 160 | yes |
| 274 | 2018-07-03 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_274_Bulten.docx>) | 109/111 | 101 | 8 | 93 | yes |
| 275 | 2018-08-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_275_Bulten.docx>) | 78/80 | 68 | 9 | 65 | yes |
| 276 | 2018-09-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_276_Bulten.docx>) | 61/63 | 56 | 4 | 47 | yes |
| 277 | 2018-10-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_277_Bulten.docx>) | 124/131 | 100 | 18 | 87 | yes |
| 278 | 2018-11-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_278_Bulten.docx>) | 106/107 | 95 | 7 | 89 | yes |
| 279 | 2018-12-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_279_Bulteni.docx>) | 51/52 | 45 | 4 | 42 | yes |
| 280 | 2019-01-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_280_Bulteni.docx>) | 69/74 | 56 | 5 | 52 | yes |
| 281 | 2019-02-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_281_Bulten.docx>) | 84/89 | 79 | 5 | 79 | yes |
| 282 | 2019-03-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_282_Bulten.docx>) | 82/84 | 73 | 7 | 60 | yes |
| 283 | 2019-04-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_283_Bulten.docx>) | 99/103 | 88 | 10 | 81 | yes |
| 284 | 2019-05-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/284_Bulten.docx>) | 73/74 | 63 | 7 | 63 | yes |
| 285 | 2019-06-18 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/285_RK_BULTEN.docx>) | 53/54 | 48 | 3 | 48 | yes |
| 286 | 2019-07-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/286_RK_Bulten.docx>) | 78/85 | 73 | 5 | 64 | yes |
| 287 | 2019-08-20 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/287_RK_Bulten.docx>) | 46/50 | 42 | 1 | 41 | yes |
| 288 | 2019-09-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/288_Bulten.docx>) | 91/96 | 84 | 6 | 70 | yes |
| 289 | 2019-10-08 | [PDF](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_289_Reklam_Kurulu_Basin_Bulteni.pdf>) | 78/84 | 74 | 3 | 72 | yes |
| 290 | 2019-11-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/290_RK_Basin_Bulteni.docx>) | 92/103 | 83 | 8 | 78 | yes |
| 291 | 2019-12-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/291_RK_Basin_Bulteni.docx>) | 108/112 | 97 | 9 | 92 | yes |
| 292 | 2020-01-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/292_RK_Basin_Bulteni.docx>) | 83/91 | 74 | 9 | 73 | yes |
| 293 | 2020-02-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/293_Bulten.docx>) | 91/101 | 77 | 13 | 69 | yes |
| 294 | 2020-03-03 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/294_Reklam_Kurulu_Bulten.docx>) | 57/61 | 52 | 5 | 47 | yes |
| 295 | — | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/295_Bulten_3.docx>) | 0/0 | 0 | 0 | 0 | no (not a bulletin) |
| 296 | — | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/296_Reklam_Kurulu_Bulten.docx>) | 0/0 | 0 | 0 | 0 | no (not a bulletin) |
| 297 | 2020-05-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/297_Reklam_Kurulu_Bulten.docx>) | 52/54 | 49 | 3 | 48 | yes |
| 298 | 2020-06-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/298_Reklam_Kurulu_Bulteni.docx>) | 27/28 | 21 | 6 | 20 | yes |
| 299 | 2020-07-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/299_Reklam_Kurulu_Bulteni.docx>) | 139/145 | 122 | 14 | 120 | yes |
| 300 | 2020-08-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/300_Reklam_Kurulu_Bulteni.docx>) | 61/65 | 45 | 16 | 45 | yes |
| 301 | 2020-09-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/301_Bulten.docx>) | 77/87 | 72 | 3 | 72 | yes |
| 302 | 2020-10-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/302_Bulten.docx>) | 70/79 | 66 | 3 | 66 | yes |
| 303 | 2020-11-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/303_RK_Basin_Bulteni.docx>) | 112/118 | 94 | 12 | 92 | yes |
| 304 | 2020-12-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/304_RK_Bulten.docx>) | 106/109 | 93 | 12 | 90 | yes |
| 305 | 2021-01-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/305_RK_Basin_Bulteni.docx>) | 120/123 | 109 | 10 | 103 | yes |
| 306 | 2021-02-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/306_RK_Bulten.docx>) | 176/182 | 159 | 12 | 150 | yes |
| 307 | 2021-03-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/307_Reklam_Kurulu_Bulteni.docx>) | 193/203 | 168 | 22 | 156 | yes |
| 308 | 2021-04-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/308_RK_Bulten.docx>) | 186/194 | 171 | 12 | 164 | yes |
| 309 | 2021-05-04 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/309_RK_Bulten.docx>) | 129/131 | 113 | 16 | 113 | yes |
| 310 | 2021-06-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/310_RK_Bulten_Yeni.docx>) | 159/170 | 136 | 23 | 134 | yes |
| 311 | 2021-07-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/311 Basın Bülteni.docx>) | 213/220 | 195 | 18 | 192 | yes |
| 312 | 2021-08-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/312_RK_Bulten.docx>) | 134/134 | 122 | 12 | 119 | yes |
| 313 | 2021-09-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_313. _Reklam_Kurulu.docx>) | 176/182 | 153 | 23 | 152 | yes |
| 314 | 2021-10-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/314. RK Basın Bülteni.docx>) | 173/186 | 143 | 28 | 138 | yes |
| 315 | 2021-11-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/315 RK Basın Bülteni.docx>) | 150/154 | 127 | 22 | 127 | yes |
| 316 | 2021-12-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_316_Basin_ Bulteni_.docx>) | 112/131 | 101 | 11 | 99 | yes |
| 317 | 2022-01-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_317_Reklam_Kurulu_Basin_Bulteni.docx>) | 166/171 | 150 | 16 | 150 | yes |
| 318 | 2022-02-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_318_Reklam_Kurulu_Basin_Bulteni.docx>) | 200/204 | 186 | 14 | 183 | yes |
| 319 | 2022-03-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_319_Reklam_Kurulu_Basin_Bulteni.docx>) | 199/207 | 168 | 29 | 168 | yes |
| 320 | 2022-04-12 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_320_Reklam_Kurulu_Basin_Bulteni.docx>) | 200/209 | 164 | 36 | 161 | yes |
| 321 | 2022-05-17 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_321_Reklam_Kurulu_Basin_Bulteni.docx>) | 115/118 | 99 | 15 | 98 | yes |
| 322 | 2022-06-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_322_Reklam_Kurulu_Basin_Bulteni.docx>) | 151/155 | 118 | 33 | 115 | yes |
| 323 | 2022-07-05 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_323_Reklam_Kurulu_Basin_Bulteni.docx>) | 70/76 | 64 | 6 | 63 | yes |
| 324 | 2022-08-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_324_Reklam_Kurulu_Basin_Bulteni..docx>) | 130/136 | 112 | 18 | 111 | yes |
| 325 | 2022-09-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_325_Reklam_Kurulu_Basin_Bulteni..docx>) | 117/119 | 104 | 13 | 104 | yes |
| 326 | 2022-10-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_326_Reklam_Kurulu_Basin_Bulteni..docx>) | 198/202 | 179 | 18 | 175 | yes |
| 327 | 2022-11-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_327_Reklam_Kurulu_Basin_Bulteni..docx>) | 177/181 | 162 | 15 | 161 | yes |
| 328 | 2022-12-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_328_Reklam_Kurulu_Basin_Bulteni..docx>) | 235/240 | 202 | 33 | 201 | yes |
| 329 | 2023-01-10 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_329_Reklam_Kurulu_Basin_Bulteni..docx>) | 158/160 | 138 | 20 | 137 | yes |
| 330 | 2022-02-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_330_Reklam_Kurulu_Basin_Bulteni..docx>) | 138/145 | 120 | 18 | 119 | yes |
| 331 | 2023-03-14 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_331_Reklam_Kurulu_Basin_Bulteni..docx>) | 245/256 | 213 | 32 | 213 | yes |
| 332 | 2023-04-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_332_Reklam_Kurulu_Basin_Bulteni..docx>) | 205/209 | 191 | 14 | 191 | yes |
| 333 | 2023-05-09 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_333_Reklam_Kurulu_Basin_Bulteni..docx>) | 195/198 | 171 | 24 | 171 | yes |
| 334 | 2023-06-13 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_334_Reklam_Kurulu_Basin_Bulteni..docx>) | 219/225 | 200 | 19 | 200 | yes |
| 335 | 2023-07-11 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_335_Reklam_Kurulu_Basin_Bulteni..docx>) | 94/94 | 80 | 14 | 79 | yes |
| 336 | 2023-08-08 | [DOCX](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_336_Reklam_Kurulu_Basin_Bulteni..docx>) | 136/139 | 116 | 20 | 115 | yes |
| 337 | 2023-09-12 | [PDF](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_337_Reklam_Kurulu_Basin_Bulteni.pdf>) | 135/137 | 120 | 15 | 116 | yes |
| 338 | 2023-10-10 | [PDF](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_338_Reklam_Kurulu_Basin_Bulteni.pdf>) | 139/140 | 125 | 14 | 125 | yes |
| 339 | 2023-11-14 | [PDF](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/339 RK Basın Bülteni.pdf>) | 176/177 | 153 | 23 | 153 | yes |
| 340 | 2023-12-12 | [PDF](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_340_Reklam_Kurulu_Basin_Bulteni.pdf>) | 169/171 | 139 | 30 | 139 | yes |
| 341 | 2024-01-09 | [PDF](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_341_Reklam_Kurulu_Basin_Bulteni.pdf>) | 160/162 | 140 | 20 | 140 | yes |
| 342 | 2024-02-13 | [PDF](<https://ticaret.gov.tr/data/5d1c9edd13b87615344cd4c8/_342_Basın_Bülteni 08.03.2024.pdf>) | 185/185 | 157 | 28 | 157 | yes |

## Appendix B: reproduction notes

The temporary scripts used for this report were `scripts/_tmp_*.py` and are not committed. They used only the standard library plus `pdfminer.six`; the repo’s parser and dataset code were not modified. The core steps are:

```python
import json
from pathlib import Path
from uyum.bulletins import parse_bulletin
from uyum.dataset import build_examples, grouped_dev_split, balanced_sample
RULES_ON = ["genel", "ortulu_reklam", "indirim_fiyat", "ispat", "sunum"]

# 1. download the official file for each meeting into data/raw/bulletins-old/
# 2. convert DOCX/PDF to text; normalise field labels; parse_bulletin(text, meeting)
# 3. old_cases = [json.loads(line) for line in open("data/raw/old_cases.jsonl")]
# 4. current = [json.loads(line) for line in open("data/cases.jsonl")]
# 5. rows = build_examples([c for c in old_cases if c["meeting"] >= 234] + current)
# 6. train = [e for e in rows if e["split"] == "train" and e["rule"] in RULES_ON]
# 7. fit, dev = grouped_dev_split(train, 300); sample = balanced_sample(fit, 4000)
```

The exact numbers above were produced with Python 3.13, `pdfminer.six 20260107`, and the repo’s `uyum` package on 4 December 2026. The source files are in the local, untracked `data/raw/bulletins-old/` and `data/raw/text-old/` directories and are not part of the commit.

## Appendix C: sources consulted

- [Official bulletin index](https://ticaret.gov.tr/tuketici/ticari-reklamlar/reklam-kurulu-kararlari)
- [Regulation on mevzuat.gov.tr](https://www.mevzuat.gov.tr/File/GeneratePdf?mevzuatNo=20435&mevzuatTur=KurumVeKurulusYonetmeligi&mevzuatTertip=5)
- [2022 amendment summary (RG 1/2/2022-31737)](https://www.alomaliye.com/2022/02/01/ticari-reklam-ve-haksiz-ticari-uygulamalar-01-02-2022)
- [RÖK](https://www.rok.org.tr/) and [RTÜK decisions](https://www.rtuk.gov.tr/ust-kurul-kararlari)
- [LEXPERA Reklam Kurulu search](https://www.lexpera.com.tr/ictihat/reklam-kurulu-kararlari) (commercial; not scraped)

## What is unverified

- I did not visually inspect every PDF page; parse checks are text-based plus four hand spot checks.
- Meetings 150–226 are listed but not downloaded or parsed; their pre-2015 labels are outside this assessment.
- The old labels are not lawyer-reviewed. The regulation timeline is from the official text and secondary summaries, not a legal opinion.
- Advertiser de-duplication relies on the repo’s name heuristic; no manual entity resolution was done.
- The training-impact numbers assume the current `build_examples` / `grouped_dev_split` / `balanced_sample` behaviour. No model was run.
