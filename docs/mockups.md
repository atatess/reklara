# Concept mockups with Muse Image (MET-11)

Required deliverable. The concept section needs mockups made with Muse Image.

## Where they're used

| Mockup | Used in |
| --- | --- |
| P1, P2 influencer before/after | Pitch slide 4, demo "fix" step |
| P3 discount before/after | Pitch slide 5, demo "fix" step |
| P4 footnote before/after | Slide 6 or 9 only. Not in the live demo, which covers two rule families. |
| C1 concept hero | Pitch slide 1 or 8 |

The before/after pairs are also **minimal pairs** for MET-16: the same ad with only the
breach fixed.

## Rules

- **Made-up brands, products and people only.** The public submission repo (MET-13) can't
  carry third-party ads. Search each brand name before you use it, to check it isn't real.
- **No Meta or platform logos in generated images.** Draw the Ads Manager or Instagram
  frame in Figma and label it "concept".
- **Muse Image renders the Turkish text itself.** It got every string right in the 4 Dec
  test, including ı, ş, ğ and İ (`mockups/raw/texttest_*`). Still check each image
  letter by letter, because the breach *is* the text. If one is wrong, regenerate it. Use
  Figma only as a fallback.
- **Make the "after" first, then edit it into the "before".** Pass the "after" image as
  `--ref` and ask Muse Image to remove only the disclosure or price details. The scene stays
  identical, so the pair differs only in the breach (`mockups/raw/edittest_p1_before_1.png`).
- **Record every generated image in `mockups/manifest.csv`.** If any go into the dataset,
  tag them `synthetic` and keep them out of the test split.

## Shot list

Brands are made up: `@nurlukozmetik` (P1), `@kuzeyspor` (P2), `Peri Ev` (P3),
`Mavikule` (P4). A web search on 4 Dec found no store with these names, but that isn't
proof none exists. Mark them "kurgusal marka" (fictional brand) on the slides.

### P1: Influencer story, missing disclosure (`ortulu_reklam`, Art. 23/A)

- **Scene:** a young woman holds a skincare serum bottle in a bright bathroom, selfie
  angle, vertical 9:16 story format, blank label on the bottle.
- **Before:** caption sticker "Bu serumu çok sevdim 😍 Link profilimde" and a small
  `@nurlukozmetik` tag. No "Reklam" or "Tanıtım" label.
- **After:** a high-contrast **"Reklam"** label at the top of the story, visible without
  scrolling, plus "@nurlukozmetik ile işbirliği". Art. 23/A(3) needs "Reklam" or "Tanıtım"
  together with the advertiser's name. 23/A(4) needs it legible and visible at first sight.

### P2: Influencer feed post, label buried in hashtags (`ortulu_reklam`, Art. 23/A(4))

- **Scene:** sneakers on a running track at sunset, square 1:1 feed post.
- **Before:** the caption ends "... #koşu #spor #motivasyon #reklam" with the label hidden
  after "daha fazla" (more).
- **After:** the caption starts with "Reklam | @kuzeyspor ile işbirliği", followed by the
  same text.
- The image is the same in both. The fix is in the caption, so present it as a phone
  frame in Figma.

### P3: Discount banner (`indirim_fiyat`, Art. 14)

- **Scene:** product shot of a ceramic dinner set on a kitchen table, 1:1 or 4:5,
  empty space on the right for the price block.
- **Before:** "%70'e varan indirim!" with a crossed-out price and no previous price,
  dates or stock limit.
- **After:** "Önceki fiyat: 2.499 TL → 1.499 TL (%40 indirim)", "4–10 Aralık 2026",
  "Stokla sınırlı: 200 adet". Art. 14(1) requires the pre-discount price, start and end
  dates, and the quantity if it's limited.

### P4 (optional): Footnote that cancels the main promise (`sunum`, Art. 18)

- **Scene:** a modern smartphone on a pastel background, 4:5.
- **Before:** large "0 faiz, 12 taksit!" and a tiny grey footnote saying it applies only
  to selected cards and orders above 50.000 TL.
- **After:** the condition moves into the main message at a readable size: "Seçili
  kartlarla, 50.000 TL üzeri alışverişte 0 faiz, 12 taksit". Art. 18(4) requires
  readable footnotes. Art. 18(6) says conditions can't largely cancel the main promise.

### C1: Concept hero

- **Scene:** a marketer at a desk in an Istanbul office at dusk reviews an ad on a large
  monitor. A soft green check and an amber "review" marker float beside the ad.
  Cinematic, warm light, no readable text, no logos.

## Prompt templates

Write the prompt in English and put each Turkish string in quotes with "spelled exactly",
as in the 4 Dec tests (the full prompts are in `mockups/manifest.csv`). The scene
descriptions below are a starting point. Add the "after" text from the shot list to them,
then make the "before" with an edit:

```sh
python scripts/muse_image.py p1_after "<scene> ... exactly this Turkish text: \"Reklam | @nurlukozmetik ile işbirliği\"" --aspect 9:16 --n 3
python scripts/muse_image.py p1_before "Edit this image: remove the label at the top ... keep everything else exactly the same" --ref mockups/raw/p1_after_1.png --aspect 9:16
```

Scene descriptions:

```text
P1  Vertical 9:16 smartphone selfie photo of a young woman in a bright minimal bathroom
    holding a frosted glass skincare serum bottle with a blank white label toward the
    camera, natural daylight, authentic influencer story look, shallow depth of field.
    No text, no letters, no logos, no watermarks.

P2  Square 1:1 photo of white-and-orange running sneakers on a red running track at
    sunset, low angle, golden light, lifestyle sports photography.
    No text, no letters, no logos, no watermarks.

P3  Square 1:1 product photo of a minimalist white ceramic dinner set on a light oak
    kitchen table, soft window light, clean e-commerce style, empty plain space on the
    right third of the frame. No text, no letters, no price tags, no logos.

P4  4:5 product photo of a sleek unbranded smartphone floating on a pastel peach
    background, soft studio shadow, large empty area at the top.
    No text, no letters, no logos.

C1  Cinematic photo of a marketing professional at a desk in an Istanbul office at dusk,
    reviewing a colourful product ad on a large monitor, a soft green check mark and an
    amber marker glowing beside the screen, warm practical lights, Bosphorus faintly
    visible through the window. No readable text, no logos.
```

## Files

```text
mockups/
  manifest.csv        id, variant, prompt, model, access, date, seed, synthetic, notes
  raw/                Muse Image output, untouched
  final/              Figma exports with the Turkish overlays: p1_before.png, p1_after.png, ...
```

## Checklist

- [x] Access: OpenRouter, $0.01/image. About $0.27 spent on 4 Dec.
- [x] Brand names: no store found under these names (see above).
- [x] Generate P1–P4 and C1 (3 variants each), pick the best, edit each into its "before".
- [x] Check every string letter by letter. P4 variant 2 was rejected for a broken line.
- [x] Finals and side-by-side boards in `mockups/final/` (`python scripts/mockup_boards.py`).
- [ ] Ask a mentor or lawyer if the "after" texts are compliant.
- [ ] Add them to the deck (MET-12) and the demo fix step (MET-10).
- [ ] Optional: run the checker on each pair. "Before" should route to fix, "after" to publish.
