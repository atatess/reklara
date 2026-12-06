# Issue #22 audit: do the older bulletins leak into calib or test?

5 December 2026, on `main` at `26801b4`. No model was loaded or trained. `data/dataset/`, calib
and test are unchanged. Input: `old_cases.jsonl` from the issue #22 research (12,137 cases, meetings 227–342,
SHA-256 `8d9b316c…faec0c3b`), read only.

## Verdict

- **Yes, they leak through the repo's advertiser key.** Of 11,585 older cases with findings
  (meetings 234–342), 2,149 share an advertiser, brand group, own site or social account with
  a calib or test case. `advertiser_key` catches 1,596 and misses **553**.
- **The released `board-citations-v2` train split already leaks.** 98 of its 2,532 cases
  (588 rows) match calib or test. Seen from the other side, **83 of 621 test cases** and 36 of
  504 calib cases share something with a v2 train case. For 40 of those test cases it is the
  same name written differently, not a parent-brand judgement. The G4 test results include them.
- **A filtered, train-only candidate is built**: 68,132 rows, with calib and test copied byte
  for byte. It is not committed (train is 142 MB against 22 MB today).
- **Not settled:** the matching is heuristic, and older labels look under-cited (see Risks).

## 1. Advertiser overlap

### Why `advertiser_key` misses

| Cause | Example that gets different keys |
| --- | --- |
| "A. Ş." with a space leaves an extra word | `Yeni Mağazacılık A. Ş.` / `Yeni Mağazacılık A.Ş.` |
| `"İ".lower()` adds a combining dot that splits the word | `BİM Birleşik…` → `bi m birleşik` |
| Spacing, spelling, word order | `Aksu Vital` / `Aksuvital`, `Maatbacılık` / `Matbaacılık` |
| Subsidiary, owner or trade name | `Vodafone Net`, `LC Waikiki` / `Lcw`, `Glaxosmithkline Tüketici` / `Haleon`, `Doğuş Planet` / `N11` |
| Complaint text glued into the respondent field | 898 older and 62 current cases |
| Name or URL glued into the file number | 9 older and 5 current cases |
| Empty respondent: the check is skipped | 33 older (234–342) and 9 current cases |
| URL respondents collapse to `https www instagram` | unrelated accounts share a key; one account can get two |

The last row matters for any fix. `data/cases.jsonl` has the same gambling accounts in meeting
364 and in calib. The released train drops them only because every lowercase Instagram URL
has one key. The new filter matches the account itself.

### What the filter matched

Each case is counted once under a main signal: copied text first, then the order below.

| Main signal | Meaning | Older 234–342 | Released v2 train |
| --- | --- | ---: | ---: |
| `near_text` | copied findings | 0 | 4 |
| `repo_key` | existing `advertiser_key` | 1,596 | 0 |
| `name` | first three words, after Turkish-aware cleaning | 161 | 29 |
| `core` | same distinctive words, any order or spacing | 31 | 11 |
| `person` | same surname, one name set inside the other | 9 | 1 |
| `trade_name` | same parenthetical trade name | 7 | 2 |
| `fuzzy` | near-identical company spelling | 7 | 1 |
| `brand` | curated owner and brand groups | 302 | 39 |
| `domain` | same own website (marketplaces and portals excluded) | 14 | 4 |
| `handle` | same social account, named or tagged | 21 | 7 |
| `linked_redecision` | another decision of a matter that leaks | 1 | 0 |
| **Total** | | **2,149** | **98** |

Empty respondents are recovered from the file-number field ("Şikayet Edilenler: …") or from the
decision ("reklam veren X hakkında"). Three older cases have no name, site or account at all and
are dropped as unverifiable.

**Calib against test** (both frozen, so reported only): 18 of 504 calib cases also match a test
case beyond the repo key. Five are Flo Mağazacılık and two Tab Gıda; others include Arçelik,
Turkcell, Watsons, L'Oréal and Ebebek. Calibration therefore shares some advertisers with test.

## 2. Near-duplicate ad text and findings

The filter compares findings as 4-word shingles with URLs and numbers masked: Jaccard ≥ 0.6, or
≥ 0.6 containment with at least 20 shared shingles. It also matches identical masked
description + findings.

- No older case copies the findings of a calib or test case at these thresholds.
- Four released train cases do. One is a real repeat (the `kirsehirhabernet` account, meetings
  359 and 369). The other three are caught by text alone, read as clinic boilerplate, and are
  removed to be safe.
- Independent check, not used by the filter (character 5-gram TF-IDF cosine over description +
  findings): no candidate case reaches 0.7 against calib or test. Six score 0.60–0.67, all
  templated findings about clinics on Google search from different advertisers.
- No candidate row has the same clipped model input as a calib or test row.

## 3. Repeated file numbers and conflicting labels

Across older (234–342) and released train cases, before filtering, 165 file numbers appear in
more than one meeting. **Only 23 contain a second decision of the same matter. The other 142 are
unrelated files sharing a number.**

- 21 numbers are "violation" in one meeting and "cleared" in another. None of these conflicts is
  between decisions of the same matter. `2023/168` is an eye surgeon at meeting 331 and
  Şikayetvar at meeting 340.
- This corrects the research note: deduplicating by file number, or keeping the latest decision
  per number, would delete unrelated decisions. The candidate links decisions only when the
  findings overlap too.
- 21 earlier decisions of re-decided matters are removed. Within those matters, one `ispat` and
  one `haksiz_uygulama` label changed; the later one is kept.
- No training file number appears in calib or test.

## 4. Duplicate case IDs and rows

| | Repeated case IDs | Extra records | Exact copies |
| --- | ---: | ---: | ---: |
| Older (234–342) | 29 | 31 | 1 |
| Current (343–374) | 28 | 29 | 0 |

Almost all are separate decisions for several respondents in one file. Deduplicating by
meeting and file number would delete them.

Rows are deduplicated per rule on the clipped model input instead: 694 duplicates removed, and
8 rows where identical input carries opposite labels (for example, at meeting 273 one retailer
is cleared and another found in breach on the same findings text).

## 5. Date errors

| Error | Where | Action |
| --- | --- | --- |
| Meeting 330 is dated 14 February 2022 in its own bulletin; 329 is January 2023, 331 March 2023 | 138 older cases | corrected to 2023-02-14 in the candidate |
| Ad date after the meeting | 20 older, 19 current | left; not a model input |
| Impossible ad dates (`1202-05-23`, `2047-04-16`, `3023-11-01`, `3026-03-30`) | 2 older, 2 current (one in calib) | left |
| File number with no readable year (`20187/4974`) | 7 older, 1 current | left |
| File year after the meeting (`2027/907` at meetings 355 and 356) | 2 current | left |

## 6. Other integrity problems

- **`data/dataset/release.json` does not match the files in Git.** Its hashes were taken on CRLF
  files; Git stores LF. The contents agree after converting line endings, and a test checks this.
- 55 older case IDs carried stray spaces, labels, names or URLs from the file-number field and
  are rebuilt from the number. The released train has 7 decisions with such IDs; the candidate
  keeps 6 of them unchanged.
- In 898 older cases the ad description is stuck inside the respondent field, so
  `ad_description`, which the prompt shows the model, is empty. Not repaired here.
- 25 older findings mention an earlier stop order or fine, which hints at the verdict (2 in
  meetings 343–364, 1 in calib, 0 in test).

## 7. Candidate dataset

`data/dataset-v3-candidate/`, version `board-citations-v3-candidate`. Only `release.json` is
tracked; the JSONL files are ignored and rebuilt by the script.

| File | Rows | SHA-256 |
| --- | ---: | --- |
| `train.jsonl` | 68,132 | `37a80348c6c8f9b3640577138fde7332ccee468172d2f2592a25098c96e2d718` |
| `calib.jsonl` | 3,024 | `85f31cd1698a7b84a046413243619ddfa4227151ae3e35f1686729ea4525bbb6` |
| `test.jsonl` | 3,721 | `eac8f083cfd264ef7bc9db34c23e448b28113510e58b1036f2502a520a6319d0` |
| `exclusions.jsonl` | 2,973 records | `4ab282b53fb168edfd2e5de44ef987dd016c4bbfc6c59143270b24c762cc1b1d` |

- Meetings 234–342: 57,468 rows after the repo key alone, **53,586** in the candidate.
- Released v2 train: 15,182 rows, **14,546** kept (588 leaking rows and 48 duplicate inputs removed).
- 11,582 case IDs. The `group` field is rewritten so that spellings of one advertiser share a
  group (8,729 groups) and a dev holdout cannot split them.

### Unique rare-class cases per rule

| Rule | Rare class | v2 train | Older part | v2 part kept | **Candidate** | Advertiser groups |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `genel` | cleared | 174 | 686 | 155 | **841** | 617 |
| `ortulu_reklam` | violation | 165 | 350 | 158 | **508** | 405 |
| `indirim_fiyat` | violation | 269 | 638 | 242 | **880** | 716 |
| `ispat` | violation | 1,016 | 3,892 | 971 | **4,863** | 3,790 |
| `sunum` | violation | 213 | 312 | 198 | **510** | 392 |
| `haksiz_uygulama` | violation | 209 | 1,167 | 202 | **1,369** | 1,190 |

"Unique" counts case IDs. Rows exceed cases by at most 19 per rule. The research note's older-only
counts (858 / 390 / 367 / 757 for `genel`, `ortulu_reklam`, `sunum`, `indirim_fiyat`) become
**686 / 350 / 312 / 638** after the stronger filter and deduplication.

What the G4 sampler would see (counting only, after its 300-row grouped dev holdout):

| | v2 | Candidate |
| --- | ---: | ---: |
| Rare rows: `genel` / `ortulu_reklam` / `indirim_fiyat` / `sunum` / `ispat` | 171 / 157 / 261 / 205 / 1,002 | 830 / 506 / 872 / 503 / 4,846 |
| `balanced_sample(4000)` returns | 3,140 | 4,000 |

## Guarantees and tests

`tests/test_leakage.py` checks that:

- calib and test are byte-identical to `data/dataset/`, and `data/dataset/` still matches its v2 manifest;
- the build refuses to write into `data/dataset/` or to start from files that differ from the release;
- train row IDs are unique, share no row ID or case ID with calib or test, and come from meetings 234–364;
- no (rule, model input) repeats, and no training input equals a calib or test input;
- no training case fires any signal against calib or test, plus separate plain checks on names,
  the repo key and file numbers;
- rebuilding from the same inputs reproduces the tracked manifest byte for byte;
- changing calib and test labels does not change the candidate.

The tests on built files skip without them, so CI runs only the fixture tests and the manifest check.

Result on 5 December with the older bulletins available: all 25 tests in that file pass. The full
suite on this machine gives 59 passed, 2 failed and 7 errors. The 9 are in older test files and
come from the local setup (`fastapi` is missing and `transformers` is 5.0.0, not the pinned
5.15.0), so run the full suite again before a PR.

```bash
python scripts/08_build_train_candidate.py --old-cases path/to/old_cases.jsonl
UYUM_OLD_CASES=path/to/old_cases.jsonl python -m pytest tests/test_leakage.py
```

## Risks

1. **The matcher is not entity resolution.** The brand list is hand-made and incomplete. Unlisted
   subsidiaries, franchises and renamed companies can still pass. 273 candidate cases name a
   calib/test brand group somewhere in their findings (booking channels, operators, resellers);
   they are kept because the respondent is someone else.
2. **It also over-removes.** Bosch Termoteknik removes BSH appliance cases, İstikbal removes
   Bellona, dealers go with their operator, and some person matches (a name with and without a
   middle name) may be two different people with common names.
3. **Older labels differ.** Positive rate in the older part against v2 train: `ortulu_reklam`
   4.0% vs 6.5%, `indirim_fiyat` 7.2% vs 10.6%, `sunum` 3.5% vs 8.5%, `haksiz_uygulama` 13.2% vs
   8.3%. Some older "0" labels are probably under-citation or older rules. Run the ablation the
   research note proposes before adopting all older negatives.
4. **Concentration.** One publisher (Hürhaber) supplies 49 of 509 `ortulu_reklam` positive rows.
   Cap rows per advertiser group.
5. **Published v2 numbers include the leak.** Its size is unmeasured. Re-scoring the archived
   margins without the 83 affected test cases would estimate it without a model run.
6. **Calib shares 18 cases' advertisers or text with test.** Fixing that changes frozen splits,
   which is a team decision.
7. **Provenance.** `old_cases.jsonl` comes from scripts that were not committed, with different
   text extraction from the current pipeline. The candidate can only be rebuilt from that file.
8. Calib and test text (never labels) was used to choose what to drop and to set the similarity
   thresholds.
