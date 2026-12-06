# Backend architecture

Written 5 December 2026. [MET-57](https://linear.app/meta26isik/issue/MET-57). This is the design for the hackathon deployment on a VPS. The [status table](#status) says what exists today.

## Shape: a modular monolith

One Python process serves the Instagram webhook, the web dashboard and `/check`. Reklara is a prototype, so one service to deploy and one log stream matter more than scaling the parts separately. The modules talk through function calls, so one of them can be split out later.

```
Internet -> Caddy (TLS, size limit) -> reklara (one process, :8000)
                                        |- dm        /webhook
                                        |- web       /, /api/*, /r/*
                                        |- check     /check (internal only)
                                        |- reviewer  EmberReviewer + retrieval
                                        |- store     SQLite results
                                        |- core      config, logging, limits
```

| Module | Code | Job |
| --- | --- | --- |
| `dm` | `uyum/instagram.py`, `uyum/instagram_checks.py` | Verify Meta webhooks, keep each chat, download media, reply |
| `web` | `uyum/channels/web.py`, new routes | Serve the dashboard and its API |
| `check` | `uyum/serve.py` | Decode the input and run one check. `dm`, `web` and `/check` share its gate (`gated`) |
| `reviewer` | `uyum/rag/` | Muse Ember verdict, calibrated bands, retrieval, suggested fix |
| `store` | new, `uyum/app/` | The only code that touches SQLite |
| `core` | new, `uyum/app/` | Settings, logging, rate limits, startup |

`dm` and `web` never import each other. Both use `check` and `store`.

## Routes

| Route | Public | Purpose |
| --- | --- | --- |
| `GET /webhook`, `POST /webhook` | yes | Meta verification and incoming DMs. Signature checked |
| `GET /` | yes | Dashboard page |
| `POST /api/chat` | yes, rate limited | `channels.web.respond()`. Returns the reply and a result token |
| `GET /api/results/{token}` | yes | The data behind a result link |
| `GET /r/{token}` | yes | Result page |
| `GET /health` | yes | Uptime check |
| `POST /check` | no | The raw check, for use on the server. Caddy must block it, and it needs `x-uyum-key`; `serve_ember.py` does not start without `UYUM_KEY` |

### Web reply

`text`, `decision`, `question`, `caption`, `similar`, `discount` and `result`. `result` is the `/check` response without probabilities, cost or backend (`uyum.channels.web.public_result` lists what passes): per rule `confidence`, `explanation`, `question`, `fix.recheck` and `similar_decisions`. It is `null` while a discount question is open. A post sent with `sponsorship_confirmed: true` gets no discount questions. It promotes a brand's product, so only the brand knows the price history. Its discount is judged from the ad alone, and the rule's `note` says the 10-day lowest price was not verified. With several images, each rule says which `slide` decided it. Sellers see the band, not the probability ([reviewer.md](reviewer.md)).

## Concurrency

- One process with one worker. DM chat state and the list of seen message IDs live in memory.
- Ember runs up to 4 checks at once and further ones wait. A local Glimmer checker gets one at a time. In-process callers go through `gated`, so they share the cap with `/check`.
- The local embedding model takes one request at a time.
- Messages from one seller are handled in order.

## Data and privacy

- Results go to SQLite under a random token, and are deleted after the event.
- Chat state is lost on restart.
- Service logs never hold captions, images, tokens or raw Instagram user IDs. The webhook's optional raw delivery log (`--log-dir`) holds whole messages: keep it off on the server.

## Logging

Logs go to stderr, one JSON line per step, collected by `journald`.

- One request ID for each DM or web check, on every line from arrival to reply.
- Steps: message received, media downloaded, each model call, reply sent.
- Each model call: duration, tokens, cost and error.
- One summary line per DM check: band per rule, total time and cost.
- Users appear only as a short hash.

`journalctl --user -u reklara -f`, run as the service account, follows the service. Filtering on a request ID traces one check.

## Limits

- 10 web checks per IP per hour, and a daily total cap. Each image is one check, so a 10-slide post uses all 10. A check cost a median $0.002 in the [reviewer run](reviewer.md); DM conversation calls add to that.
- 15 MB per upload.
- 10,000 characters of seller text per check (the Ember reviewer).
- No Ember request may exceed an estimated 180,000 input tokens (`EMBER_MAX_INPUT_TOKENS`). Over 200K, Ember bills the whole request at three times the price.

A [credit system](credits.md) for DM sellers is proposed and not built.

## Running it

`python -m uyum.app` serves `/webhook`, `/check`, `/health`, the web pages and their API (`/api/*`, `/r/*`) on `127.0.0.1:8000`. The DM and the web pages call the checker in the same process, behind one gate. The settings are listed in `uyum/app/__main__.py`. Daily limits per seller and a spending cap over everyone are in `uyum/budget.py` ([setup](instagram-setup.md)); they restart with the process.

## Deployment

- Ubuntu with an estimated 4 GB RAM and 10 GB free disk. No GPU.
- Python venv, CPU-only torch, `transformers`, the `serve` extras and `ffmpeg`.
- Live at https://reklara.com since 6 December, on a Hetzner Cloud VPS shared with another project. `www` redirects to the bare domain.
- `reklara` is a `systemd` user service of an unprivileged account, with automatic restart. The account is capped at 4 GB RAM and 2 CPUs and cannot reach the other project's internal ports. Caddy in front for HTTPS forwards everything except `/check` to the service.
- Secrets in `~/reklara.env` (mode 600), loaded by the unit's `EnvironmentFile`: the model key, `UYUM_KEY` and the Instagram settings from [instagram-setup.md](instagram-setup.md).
- Install CPU-only torch from the PyTorch CPU index, then `pip install -e ".[serve]"` and `transformers`. Run from the checkout.
- The first start downloads the embedding model (about 1 GB) and builds the retrieval index, which takes minutes. The service user needs a writable `data/rag/cache` and home folder.
- Set `UYUM_THREADS` to the service's CPU cap. Retrieval otherwise uses all cores but one as the machine reports them, which oversubscribes a capped user.
- Caddy blocks `/check` and keeps no access log for `/webhook`: Meta's verification request carries the verify token.
- The DM gives the calibrated checker 90 s. Media inspection and writing the DM run outside that deadline. Native and detail reads use a 45 s provider timeout.
- Set `FORWARDED_ALLOW_IPS` to Caddy's network, so the web rate limit sees each visitor's address and not Caddy's. On the server it is Caddy's Docker network, `172.18.0.0/16`. To check it, request `https://reklara.com/gizlilik/`: the redirect must point to `https://`, which uvicorn only knows from Caddy's forwarded headers. On demo day `REKLARA_WEB_CHECKS_PER_HOUR=60`: the jury shares one venue address.
- `REKLARA_WEB_CHECKS_PER_DAY=2000` and `REKLARA_FEEDBACK_FILE=~/runs/web_feedback.jsonl` (written out in full in `reklara.env`). The feedback file sits outside the code copy, so a redeploy keeps it. [web.md](web.md#privacy-page-against-the-deployment) checks the privacy page against this setup.
- A restart ends every open result link: results stay in memory until the SQLite store exists.
- The code on the server is a copy, not a checkout. Update it, then run `systemctl --user restart reklara`.
- The webhook callback URL in the Meta app dashboard is `https://reklara.com/webhook`.

## Trade-offs

- A restart reloads the model, so expect up to about 100 s of downtime. Don't restart during the demo. Develop against a stub checker.
- A crash takes down the DM bot and the web page together.

## Status

| Step | Work | State |
| --- | --- | --- |
| 1 | Ember reviewer behind `/check` ([PR #44](https://github.com/tunabayramoglu/YTU-META-2026/pull/44)) | merged |
| 2 | `result` in the web reply, capped concurrent checks for Ember, input limits | merged |
| 3 | One process (`uyum/app/`) with logging, on top of the DM work ([PR #48](https://github.com/tunabayramoglu/YTU-META-2026/pull/48)) | in review |
| 4 | Deploy to the VPS and test a real DM | deployed at https://reklara.com; real DM test next |
| 5 | Web routes, result links and rate limits (`uyum/webui.py`, [PR #49](https://github.com/tunabayramoglu/YTU-META-2026/pull/49)), served by the one process | done, results in memory |
| 6 | `store`: SQLite results | not started |

## Decisions

- Server and domain: a Hetzner Cloud VPS and https://reklara.com (6 December).
- Model key: a dedicated OpenRouter key with a $50 spending limit.
- A stored result keeps no image ([web.md](web.md)).

## Open

- Delete stored results and the feedback file after the event, as the privacy page promises.

## Not in scope

Account linking, automatic review of new posts, login and a mobile app. See the [roadmap](roadmap.md).
