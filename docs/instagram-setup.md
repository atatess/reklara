# Instagram DM bot setup

The `@reklara.demo` pilot runs on the VPS in Meta's Development mode. An authorized tester
got live Muse Ember replies to draft photos and shared posts on 6 December
([test](#6-december-vps-test)). The multimodal review described below went live after that test.
[MET-30](https://linear.app/meta26isik/issue/MET-30)

The pilot uses **Instagram API with Unified Login** with a system-user token,
`graph.facebook.com`, and the bot's Instagram account ID. The script also supports
Instagram Login with an Instagram User token and `graph.instagram.com`.
[Unified Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started),
[send messages](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/messaging-api),
[webhook setup](https://developers.facebook.com/documentation/instagram-platform/webhooks/setup),
[payload examples](https://developers.facebook.com/documentation/instagram-platform/webhooks/examples),
[business login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login).

## 1. The bot's Instagram account

1. Use the existing pilot account, or pick a dedicated account for another environment.
2. Switch it to a professional account: Settings → Account type and tools → Switch to professional
   account → Business.
3. Settings → Messages and story replies → Message controls → Connected tools → turn on
   **Allow access to messages**.

## 2. The Meta app

1. [developers.facebook.com/apps](https://developers.facebook.com/apps) → Create app → use case
   **Manage messaging & content on Instagram**. Business portfolio is optional for development.
2. In the app, open the setup for the login mode you use.
3. Note the **Instagram app ID** and **Instagram app secret** (section 3, Business login settings).
   Also note the Meta **App secret** under App settings → Basic. Either one may sign webhooks, so
   the server accepts both.
4. Under **Generate access tokens**, add the bot account. Copy its token directly into `.env`.
5. App roles → Roles → add every teammate who will DM the bot during the demo as a **Tester** (or
   Instagram Tester). They accept the invite in their Instagram settings → Apps and websites.

## 3. Secrets

Create `.env` in the repo root. It is gitignored. Never paste these into chat, Linear or a PR.

```
IG_VERIFY_TOKEN=<any random string>
IG_APP_SECRET=<Instagram app secret>
META_APP_SECRET=<Meta app secret>
IG_ACCESS_TOKEN=<long-lived token>
```

Check the token with `python scripts/08_instagram.py --unified-account <IG_ACCOUNT_ID> me`.
The Instagram account ID is shown next to the bot in the dashboard. For Instagram Login,
omit `--unified-account`. Use the same option for the Unified Login commands below.

## 4. The webhook

1. Run it: `python scripts/08_instagram.py serve --port 8080`. In setup mode it answers every DM
   with what arrived (text, attachment types, whether a caption came through) and logs raw
   deliveries to `runs/ig_payloads/`. Those files hold people's messages: they are gitignored;
   delete them after the event.
2. Give it a public HTTPS URL. Self-signed certificates are refused. Either:
   - `tailscale funnel 8080` (Tailscale is installed; Funnel must be allowed for the tailnet), or
   - `cloudflared tunnel --url http://localhost:8080` (a quick tunnel needs no account; the URL
     changes on every restart, so re-enter it in the dashboard).
3. For the pilot, open **API setup with Unified Login** → **Configure webhooks**.
   Set the callback to `https://reklara.com/webhook`, use `IG_VERIFY_TOKEN` from
   the VPS service's environment file, and select **Verify and save**. A local setup
   uses `https://<host>/webhook` and its own verify token. [VPS deployment](backend.md#deployment)
4. Subscribe to the fields `messages` and `messaging_postbacks`.
5. Turn on delivery for the bot account: `python scripts/08_instagram.py subscribe`.
6. Conversation starters: `python scripts/08_instagram.py ice-breakers`. They are not shown on desktop.

## 5. Test

From a tester's account, DM the bot:

- [ ] a text message
- [ ] a draft: one photo, then its caption
- [ ] a shared single-photo post (paper plane → bot)
- [ ] a shared carousel and a shared reel
- [ ] an ice breaker tap (on the phone app)

Locally, setup mode describes each delivery and logs it to `runs/ig_payloads/`. The VPS replies
with the live review and its coverage, and its service log records delivery and reply events.

### 6 December VPS test

Run in the morning of 6 December, before the multimodal review ([PR #61](https://github.com/tunabayramoglu/YTU-META-2026/pull/61))
went live. Meta verified the callback with `messages` and `messaging_postbacks` subscribed. The VPS
logs recorded a reply to each test from an authorized tester.

| Input | Observed reply |
| --- | --- |
| Text | Turkish greeting and invitation to send an ad. |
| Draft photo and separate caption | Asked for the prior price, campaign dates and proof of the discount. |
| Shared single-photo post (`ig_post`) | Quoted the original caption in its review and reported preview-only coverage. |
| Shared carousel (`ig_post`) | Reviewed the available preview. |
| Shared reel (`ig_reel`) | Used the caption in a suggested rewrite and reported that it could not read the video. |

The current build reads native media; its checks are in [status](status.md#instagram-dm-review-met-30).

## Review a share or draft

The DM can review a native share, draft photos, a caption or a Reel. Run the production entry point with
`python -m uyum.app`. Set the bot credentials above, `UYUM_KEY`, and `OPENROUTER_API_KEY` or
`OPENROUTER_KEY_FILE`. The separate webhook process also supports a current Ember service through
`--checker-url`. Install FFmpeg and ffprobe for video. A local multilingual whisper.cpp model is optional
(`WHISPER_MODEL` or `--whisper-model`).

A five-second pause ends a burst. Files sent within three seconds can supplement the same draft. Distinct
shared posts receive separate reviews. A review accepts up to 20 files, 12 MiB per draft image, 48 MiB
of downloaded media in total and 90 seconds per video. The seller can submit a draft or share without logging in.
If the webhook supplies only a thumbnail or caption, the reply describes that coverage.

Ember sees the question, caption and ordered media together. It can read small print from a crop and
inspect a video interval. When readings of speech disagree, the reply identifies the uncertainty.
Checked on-image prices and dates enter the Article 14 calculation. The seller can supply the ten-day
price history in a later DM. A new post gets its own evidence record.

### Optional Business or Creator login

1. Register the HTTPS callback ending in `/instagram/callback` and set `IG_LOGIN_REDIRECT_URI` to that exact URL.
   For Unified Login, create a dedicated Facebook Login for Business configuration with a system-user token,
   the required Instagram account asset and only `instagram_basic`. Set `IG_LOGIN_CONFIG_ID`, `META_APP_ID`
   and `META_APP_SECRET`. The bot's own messaging configuration is separate.
   Older apps using Instagram Business Login can set `IG_LOGIN_APP_ID` and `IG_APP_SECRET` for
   `instagram_business_basic`. [Meta’s Unified Login setup](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started)
2. A seller sends **Hesabımı bağla** or taps the quick reply on an incomplete share. They select one professional
   Instagram account. On return to Reklara, they copy the confirmation code into the initiating DM within ten minutes.
3. The bot searches that grant's own published media by ID or Instagram permalink. It reads matching
   photos, carousel children in order, and available video files. Completing login resumes the current
   share. Expired or inaccessible grants fall back to the available share.
4. This pilot keeps the grant in process memory for up to one hour. Reviewers need a professional tester
   account and the registered callback to verify the app's access. Access for external sellers needs
   confirmation in the Meta app. [Meta’s Instagram API collection](https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api)

### Delivery and limits

One conversation owns the typing indicator through batching, review and the final bubble. A failed send
keeps the unacknowledged bubble and its successors. Transient failures get a short retry. A repeated
webhook delivery or the next message resumes the queue. A provider timeout after Meta accepts a send
can still produce a duplicate. Conversation state, pending sends and grants are held in memory.

The defaults are 30 turns and 30 post checks per seller per day, with a shared $0.50 daily spend limit
(`IG_SENDER_TURNS`, `IG_SENDER_CHECKS`, `IG_DAILY_USD`). A post check can involve several model calls.
Production service logs record timing, costs and event shapes. Leave raw delivery logs off in review mode.

### Acceptance

Use a tester's phone for native share delivery, typing visibility, Business Login and media access.
Replay a synthetic Reel locally with `python scripts/rag/instagram_acceptance.py path/to/synthetic.mp4`.
This uses the configured OpenRouter key, the normal Ember reviewer and locally simulated Instagram
transport. [Verification results](status.md) · [Accepted design](instagram-review-decisions.md)
