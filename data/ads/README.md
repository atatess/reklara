# Team-collected ads

Real creatives, labelled by the team. This is the only data that measures Uyum on
ads as they actually look, so it decides the thresholds used in the demo.

1. Copy `ads_example.csv` to `ads.csv` and delete the two example rows.
2. Put each creative in `images/` (PNG or JPG, one image per ad).
3. One row per ad:

| column | meaning |
| --- | --- |
| `id` | unique, e.g. `ig_0042` |
| `image_path` | `images/<file>`; leave blank for text-only ads |
| `caption` | native posted caption and hashtags only |
| `ocr_text` | Turkish OCR output from the original image. Run OCR before the paired comparison. An empty cell means OCR recognized no text. |
| `description` | one neutral line on what it is (optional) |
| `medium` | Instagram, Facebook, TikTok, İnternet, Afiş... |
| `advertiser`, `campaign` | used to keep one campaign inside one split |
| `split` | `train`, `dev`, `calib` or `test` (default `test`). Keep each advertiser, campaign and its variants together. |
| `label_<rule>` | `1` violation, `0` compliant, blank = not labelled |
| `source_url`, `labeler`, `notes` | provenance |

Rules: `genel`, `ortulu_reklam`, `indirim_fiyat`, `ispat`, `sunum`, `haksiz_uygulama`.

Label only what the creative lets you decide. Two people label each ad; keep the ads
they disagree on in a separate sheet, since those are the escalate cases.

For the first image experiment, label disclosure on confirmed sponsored placements
and presentation at the intended display size. Keep evidence and adjudicator notes
outside the caption. Section 7 compares caption, OCR and pixel inputs on the same
development IDs. To compare the frozen base and the downloaded G4 adapter directly
on the Colab GPU, run from the extracted bundle:

```sh
python scripts/05_creative_ablation.py --csv data/ads/ads.csv --adapter /content/g4/adapter --output creative_dev.json
```

The [December 4 review queue](review_20261204/README.md) includes 24 sourced web
banners with OCR and blank labels. The Colab bundle includes the training scripts.
Upload the adjudicated manifest and its image directory to use your own creatives.

After selecting an input recipe on development campaigns, compare two initializations
on the same labelled train and dev groups. For example, if the pixel arm wins:

```sh
python scripts/06_train_creative.py --csv data/ads/ads.csv --arm caption_pixels --output runs/creative_base
python scripts/06_train_creative.py --csv data/ads/ads.csv --arm caption_pixels --adapter /content/g4/adapter --output runs/creative_g4
```

Each run saves a PEFT adapter and the restored checkpoint's development margins.
Fit thresholds separately on reserved creative calibration campaigns before using
the adapter for automated decisions.
