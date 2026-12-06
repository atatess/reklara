# Final mockups (MET-11)

All images are synthetic, made with Muse Image (`meta/muse-image` on OpenRouter) on
4 Dec 2026. Brands are made up. Prompts and source files are in `../manifest.csv`.
Rebuild this folder with `python scripts/mockup_boards.py`.

Each "before" is an edit of its "after", so each pair differs only in the breach.

| Pair | Rule | Before (flagged) | After (compliant) | Use |
| --- | --- | --- | --- | --- |
| `p1` | `ortulu_reklam`, Art. 23/A | Story with only a small `@nurlukozmetik` tag, no "Reklam" | "Reklam \| @nurlukozmetik ile işbirliği" at the top | Slide 4, demo |
| `p2` | `ortulu_reklam`, Art. 23/A(4) | Feed post: disclosure collapsed behind "daha fazla" | Caption starts with "Reklam \| @kuzeyspor ile işbirliği" | Slide 4, demo |
| `p3` | `indirim_fiyat`, Art. 14 | "%70'e varan indirim!" + price only | Previous price, %40, dates 4–10 Aralık 2026, stock 200 | Slide 5, demo |
| `p4` | `sunum`, Art. 18 | "0 faiz, 12 taksit!" with the condition in a tiny footnote | Condition in the headline | Slide 6 or 9 only |

`*_board.jpg` puts each pair side by side, labelled, for the deck. `c1_concept.jpg` is the
concept image (slide 1 or 8).

A mentor still has to check the "after" texts. If these images go into a dataset, tag
them `synthetic` and keep them out of the test split.
