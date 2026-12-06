# Reklara web app

Written 6 December 2026. [MET-10](https://linear.app/meta26isik/issue/MET-10). The pages, the small API they call and how to mount both in the server of [backend.md](backend.md).

## Run it

```bash
python scripts/web_dev.py                 # pages + the Article 14 discount checks (no model, no key)
python scripts/web_dev.py --ember         # every rule through Muse Ember (needs the OpenRouter key, as scripts/rag/serve_ember.py does)
python scripts/web_dev.py --port 8791     # default is 8765
```

Without `--ember` only discount posts get a real answer from the server. The three starter examples and the preview states below work either way, because they replay recorded output.

There is no build step. `web/` holds plain HTML, CSS and ES modules; Preact and htm are vendored in `web/assets/js/vendor-preact-htm.js`. A `git pull` on the server shows at once, since code and data are served with `no-cache`.

## Pages

| Path | File | What it is |
| --- | --- | --- |
| `/` | `web/index.html` | Landing page |
| `/kontrol` | `web/app.html` | New check: images, caption, three starter examples |
| `/kontrol/<id>` | `web/app.html` | One check. "Sohbet" (questions, progress, result) beside "Dosya" (marked caption, rules, suggested caption, similar Board decisions). A phone shows one pane at a time |
| `/gecmis` | `web/app.html` | The checks kept in this browser |
| `/kurallar` | `web/app.html` | The five rule families with the article text |
| `/karsilastir` | `web/app.html` | For the jury: Reklara against a general chat tool on the same Board decisions |
| `/r/<token>` | `web/app.html` | A shared result. Shows the caption and findings, never the images |
| `/gizlilik` | `web/gizlilik.html` | What happens to a post and its result |
| `/cevrimdisi` | `web/offline.html` | Shown by the service worker when the network is gone |
| any other page | `web/404.html`, `web/500.html` | Error pages, served only to a browser asking for HTML |

Bands in the UI: "Düzelt" (`fix`), "Kontrol et" (`escalate`) and "Bulgu yok" (`publish`). The pages never show a probability, and a result with no evaluated rule is shown as "Kontrol et", not "Bulgu yok".

History lives in the browser (IndexedDB, with an in-memory fallback). The server keeps no account and no list of a visitor's checks.

## Answers that stay answered

A check reviews every rule again after each answer, so a rule the seller has already answered can come back with another band or another question. An answered rule is therefore settled: the chat keeps the band, the reason and the question it had when the seller answered. The seller is not asked the same thing twice, and a later round cannot take an answer back — a flip between "Bulgu yok" and "Kontrol et" stays hidden. A rule the server skips on a later round — it already has its answer — stays in the file at its settled band, so an answered rule never drops out of the list.

Two things still come from the newest round. A rule that is still at "Düzelt" takes the newest suggested caption and its recheck, because the caption may have been edited since the fix was written. And a rule that comes back worse than it was settled — now at "Düzelt" — is shown as it is, and stays at "Düzelt" from then on ([MET-61](https://linear.app/meta26isik/issue/MET-61)).

A shared link (`/r/<token>`) is built from what the server stored for that round, so it shows the server's own result and not the merged view of the chat. That is a known limit, left as it is.

## Mounting in the server

`uyum/app/server.py` does this for the deployed app, with the checker behind the same gate as the DM.

```python
from uyum import webui
webui.mount_api(app, checker.check, store=my_store)   # POST /api/chat, GET /api/results/{token}, POST /api/feedback
webui.mount_pages(app)                                # the pages, /assets, error pages
```

- `check` has the signature of `Checker.check` (`EmberReviewer().check` fits).
- `store` is anything with `put(dict) -> token` and `get(token) -> dict | None`. The default `MemoryStore` keeps 2,000 results for 14 days and loses them on restart. The SQLite store of [MET-57](https://linear.app/meta26isik/issue/MET-57) can replace it without a change to the pages.
- The client address for the rate limit is `request.client.host`. Behind Caddy, run uvicorn with `--proxy-headers` and `--forwarded-allow-ips` set to the proxy, or every visitor shares one limit. `python -m uyum.app` reads `FORWARDED_ALLOW_IPS` from the environment.
- `mount_pages` leaves JSON errors alone for `/api/`, `/assets/`, `/check`, `/webhook` and `/health`, and calls the exception handlers the app had before it.

## API

`POST /api/chat` takes `caption`, `images_b64`, `discount`, `evidence`, `sponsorship_confirmed`, `brand`, `answer` and `reply_to`, and passes them to `channels.web.respond`. The reply is the web reply of [backend.md](backend.md) with two additions when it holds a result: `latency_ms` and `token`. A round that only asks a question costs nothing; a round that runs the check counts once per image.

| Status | `detail` | When |
| --- | --- | --- |
| 400 | `bad_request`, `too_long`, `too_many_images`, `invalid_image` | A payload the pages would not send, a caption over 10,000 characters, more than 10 images, an unreadable image |
| 413 | `too_large` | A request body over 15 MB |
| 429 | `rate_limited`, `daily_limit` | Over 10 checks an hour for one client, or over the daily total for everyone. `Retry-After` holds the seconds |

The browser saves a `request_id` for each live round before sending it. On this single-process server, overlapping requests from the same client with the same ID and inputs share one check, quota charge and result token. The server keeps the public response for ten minutes after a charged round finishes. Reusing an ID with different inputs returns 409 `request_conflict`.

A recent interrupted check sends `resume_only: true`. This can retrieve a result, join a running check or reconstruct a free question. If recovery would start another billable check, the server returns 409 `round_unknown`. A known failed check returns 409 `round_failed` on recovery. The browser explains when starting again could use another check. A server restart clears these records. Older clients can still send a request without an ID.

`GET /api/results/{token}` returns `{caption, reply, created, has_images}` or 404 `gone`. The boolean lets the shared page explain when images were withheld. Older results can omit it. The stored item holds no image.

`POST /api/feedback` takes `{token, reason, rule}` with `reason` one of `false_flag`, `missed`, `unrelated`. It appends one line to `runs/web_feedback.jsonl`: the time, the reason and the bands of that result. The line holds no caption, no image, no free text and no token.

Settings: `REKLARA_WEB_CHECKS_PER_HOUR` (10), `REKLARA_WEB_CHECKS_PER_DAY` (2000) and `REKLARA_FEEDBACK_FILE`. The limits are read when the app is built, so a `.env` file works too. The team kept 2,000 a day on 6 December. A check through the site cost about $0.0055 with a cold cache, so a full day comes to about $11. The OpenRouter key stops at $50.

## Names in Board decisions

The similar decisions come from the Board's public bulletins, which name the advertiser. The pages never get those names. `webui.public_reply` drops the `respondent` and `line` fields and replaces names, account handles and web addresses inside the summaries with `[gizlendi]`, which the pages draw as a black bar. The compare page's stored chatbot answer and the collaboration example went through the same step, and the brand account in that example is renamed (`HANDLES` in `scripts/web_build_data.py`).

## Data files

```bash
python scripts/web_build_data.py
```

writes `web/assets/data/`:

- `rules.json`: the rule families with the article text of `data/regulation/articles.json`.
- `examples.json`: the three starter examples. Each is recorded output, not a mock-up. The two discount examples are what `channels.web.respond` returns for that caption and those answers. The collaboration example is the stored reviewer output for draft `d03_before`.
- `compare.json`: the numbers of [reviewer.md](reviewer.md) for `/karsilastir`. They measure agreement with the Board's findings on the Board's own descriptions, and the page says so.

Rerun it when the rules, the reviewer results or the example captions change. Product photos in `web/assets/img/` are generated; `img/gen/manifest.json` keeps the prompts. The example shop accounts (`@ornek.*`) do not exist.

## New check and the move into a check

`/kontrol` is one box, as on the first screen of a chat app. It holds the caption, the images and a round send button. Images come from the + button, a paste, or a drop anywhere on the page. On a computer Enter sends and Shift+Enter starts a new line. The three examples sit under the box. On a phone the box sits at the bottom, where the chat composer will be, and the examples sit above it.

Sending runs a view transition. `withTransition` in `ui.js` starts it, and the "view transitions" block in `app.css` names the moving parts and sets their motion:

- The box becomes the post in Sohbet.
- Its first image lands on the Dosya sheet. On a phone, where Dosya is a separate tab, it lands in the post.
- Dosya slides in from the right.

The old view stays on screen until the check page has the post in its thread (`viewReady`, at most 1.2 s). On a phone the Sohbet and Dosya tabs slide sideways. Browsers without the View Transitions API, and visitors who prefer reduced motion, get an instant switch. While a check runs, a highlighter sweeps along the caption on the Dosya sheet and a light passes down the photo.

## Preview states

For screenshots and for checking a state without waiting for it:

| URL | Shows |
| --- | --- |
| `/kontrol?ornek=mum` (`sabun`, `saat`) | The new-check page filled with a starter example |
| `/kontrol/ornek-mum?at=soru` | The example stopped at its first question (`soru2` for the second) |
| `/kontrol/ornek-mum?at=ilerleme` | The progress checklist, frozen |
| `/kontrol/ornek-mum?at=sonuc` | The result. `at=bitti` also answers the follow-up question |
| `...&gorunum=dosya` | The "Dosya" pane first, on a phone |
| `/kontrol/ornek-mum?hata=rate_limited` | An error state: `rate_limited`, `daily_limit`, `offline`, `timeout`, `too_large_total` and the others in `copy.js` |
| `/kontrol?taslak=<id>` | The new-check page filled from an earlier check in this browser |
| `/gecmis?ornekler=1` | History filled with the three examples |
| `/kontrol?bellek` | Keeps this visit out of IndexedDB |
| `/_hata/500` | The 500 page (`web_dev.py` only) |

## Tests

`tests/test_webui.py` covers the routes, the limits, the store, name redaction and the error pages. It also checks that the recorded examples follow the same rules as a live reply, that every page carries the notice that this is not legal advice, and that pages link only to files that exist.

The MET-60 browser pass covered phone, tablet and desktop layouts from 320 to 1440 CSS pixels. It exercised the landing examples, mixed valid and corrupt uploads, the Instagram caption warning, check recovery across a reload and a second tab, the result sheet, shared links, history, rules, comparison, privacy and error pages. A delayed local Article 14 check completed after a reload with the original answers and a rechecked caption. Fault-injected responses covered missing and date-form Retry-After headers, an unavailable chat route and an expired result. No hosted model calls were needed.

At 320 px the landing example buttons wrapped inside the viewport. On a 390 px phone layout a caption-only result showed the corrected price and dates without reserving a square for an absent photo. Stopping the local server exercised the service worker fallback with the browser still online. It displayed “Sayfa yüklenemedi”. The history deletion check used only the three in-memory demo records.

The landing page's corrected soap caption comes from the cached paired draft `d03_after`, which cleared the disclosure check. The app and jury comparison replay the original reviewer response to `d03_before` apart from the public redactions and example account name.

`tests/test_flow_recheck.py` runs `web/assets/js/app/flow.js` in Node (skipped without `node`) against a fake `/api/chat`: four rounds of an image-only check, where each answer must be sent again in every later round and a rule settled by its answer must not flip or get a new question ([MET-61](https://linear.app/meta26isik/issue/MET-61)). The same file also runs `tests/js/settled_rules.mjs`, which drives `keepSettled` case by case: a rule that comes back at "Düzelt" is shown, a rule already at "Düzelt" takes the newest fix text, a skipped rule stays skipped after a recheck, a rule the server skips on a later round is still shown with its settled verdict and not under `skipped` either, and the stored question reads from `{question, answer}` as well as from a plain string.

## Open

- Real-creative evaluation is pending, as everywhere else in the repo.

## Privacy page against the deployment

Checked on reklara.com on 6 December ([MET-59](https://linear.app/meta26isik/issue/MET-59)):

- **Images are not kept.** The web channel writes each image to a temporary file and deletes it after the check, error or not. No such file was left on the server. A stored result holds the caption and the reply, never an image.
- **Result links last at most 14 days.** `RESULT_TTL` ends them. Results are kept in memory, so a restart ends them sooner, and stopping the service at the end of the trial deletes them all.
- **Logs.** The service's journal holds one line per step: bands, times, cost and a hashed DM sender. It holds no caption, image, IP address or result token. Caddy keeps no access log for reklara.com. Caddy's error log, shared with the other project on the server, records the IP address, path and headers of a download the visitor broke off. It rotates at 3 × 50 MB. These lines come from Caddy's runtime logs, which are set per logger for the whole server, not per site. Dropping them would change the other project's logs too, so section 7 of the privacy page says they exist. The pages send `Referrer-Policy: no-referrer`, so a result address never reaches that log in a header.
- **Feedback.** "Bu sonuç yanlış mı?" writes the reason and the bands only. On the server the file is `~/runs/web_feedback.jsonl`, outside the code copy, so it survives a restart and a redeploy.

`/karsilastir` stays linked from the landing page. The landing page already shows the comparison numbers, and the details page carries the caveat that they measure agreement with the Board's findings.
