# Roadmap

Last updated 6 December 2026, 08:34 Istanbul. Linear holds who is doing what
([Hackathon MVP](https://linear.app/meta26isik/project/hackathon-mvp-417bf431de85)). This page holds the order of work and why.
Results and decisions are in [status.md](status.md).

**Reklara** checks a small seller's ad against Turkish advertising law before
it goes live. The seller shares their own Instagram post with our business account in a DM.
In seconds they get, for each rule, one of three bands: no finding, check this, or fix. They
also get the reason, the cited article, the closest Board decisions and a fixed caption. The
result is a suggestion (öneri), not a legal decision.

## 1. Hackathon: until Sunday 6 December, 13:00

### What is already on `main`

| Piece | Where | Issue |
| --- | --- | --- |
| Instagram DM webhook: signed Meta webhooks, drafts, shared posts, video frames | `uyum/instagram.py`, [instagram-setup.md](instagram-setup.md) | [MET-30](https://linear.app/meta26isik/issue/MET-30) |
| DM flow spec and DM types | [dm-workflow-spec.md](dm-workflow-spec.md), [dm-types-quota.md](dm-types-quota.md) | [MET-30](https://linear.app/meta26isik/issue/MET-30) |
| One input shape and a short Turkish reply for every channel | `uyum/channels/` | [MET-29](https://linear.app/meta26isik/issue/MET-29) |
| Fixed caption from templates, re-checked | `uyum/fixtext.py` | [MET-20](https://linear.app/meta26isik/issue/MET-20) |
| Article 14 discount checks from a campaign form | `uyum/discount.py` | [MET-19](https://linear.app/meta26isik/issue/MET-19) |
| Closest Board decision with each verdict | `uyum/similar.py` | [MET-21](https://linear.app/meta26isik/issue/MET-21) |
| Ember with the law in the prompt, retrieval for explanations | `uyum/rag/`, [rag.md](rag.md) | [MET-46](https://linear.app/meta26isik/issue/MET-46) |
| Benchmarks: Glimmer Gate V1 and V2, hosted models, retrieval | [model-benchmark.md](model-benchmark.md) | [MET-44](https://linear.app/meta26isik/issue/MET-44), [MET-45](https://linear.app/meta26isik/issue/MET-45) |

### What ships by Sunday

| Lane | Owner | Work | Issues |
| --- | --- | --- | --- |
| Reviewer and UI | Ata | Ember reviewer behind `/check` with calibrated bands, the deciding question and a re-checked fix. A chat-first, responsive dashboard. The bare-prompt baseline for "why not just ask a chatbot?" | [MET-47](https://linear.app/meta26isik/issue/MET-47), [MET-10](https://linear.app/meta26isik/issue/MET-10), [MET-49](https://linear.app/meta26isik/issue/MET-49) |
| Instagram DM | Tuna | Wire the DM to `/check`, the "share from your own account" reply, run everything on the VPS, backup video. Cut the public repo after the freeze. | [MET-30](https://linear.app/meta26isik/issue/MET-30), [MET-13](https://linear.app/meta26isik/issue/MET-13) |
| Pitch and demo | Barış | Study winning decks, then build the deck from them. Organizer questions, legal wording, fines in USD, 10 real seller posts, testing as a seller, rehearsals. | [MET-18](https://linear.app/meta26isik/issue/MET-18), [MET-12](https://linear.app/meta26isik/issue/MET-12), [MET-50](https://linear.app/meta26isik/issue/MET-50) to [MET-54](https://linear.app/meta26isik/issue/MET-54) |

| When | What |
| --- | --- |
| Sat 21:00 | `/check` response contract frozen. The DM and the dashboard build against it. |
| Sat 23:00 | Slide plan from the deck study |
| Sun 08:00 | DM and dashboard screenshots, plus the backup video |
| Sun 09:00 | Deck done |
| Sun 10:00 | Freeze: fixes only. Barış tests the demo as a seller. |
| Sun 11:00, 12:00 | Timed dry runs |
| Sun 13:00 | Submission: public repo, deck, demo |
| Sun 14:00 | Presentations: 5 minutes, then 5 minutes of Q&A |

**Not for the hackathon:** a mobile app (the web dashboard is responsive instead), linking an
account with a verification code, automatic review of new posts, the golden set, reels and WhatsApp. They are below.

## 2. Next: the first month after the hackathon

In this order, because each step unlocks the next.

1. **Measure on real seller posts and recalibrate the bands.** The bands are calibrated on
   Board decisions, which started as complaints and are mostly violations. Real seller posts
   are mostly fine, so the same score means less risk. Collect and double-label real posts, then
   recalibrate on a calibration split of them.
   [MET-22](https://linear.app/meta26isik/issue/MET-22), [MET-43](https://linear.app/meta26isik/issue/MET-43), [MET-16](https://linear.app/meta26isik/issue/MET-16)
2. **Consent, data use and the legal framing.** KVKK consent for what sellers send us, the
   data terms of the hosted model tier, and the "suggestion, not a legal decision" wording.
   Needed before any public launch. [MET-34](https://linear.app/meta26isik/issue/MET-34), [MET-51](https://linear.app/meta26isik/issue/MET-51)
3. **Public launch of the DM bot.** Meta app review and business verification. Quotas and
   payment mechanics are described in [dm-types-quota.md](dm-types-quota.md).
   The [business plan](business-model.md) proposes the customer offer for the paid pilot.
4. **Accounts.** A seller proves they own an Instagram account with a code we send by DM,
   without handing us their login. Their DM history moves to a web account, where they can
   also check ads for other platforms and see the status of their existing posts.
   [MET-31](https://linear.app/meta26isik/issue/MET-31)
5. **Automatic review.** Once an account is connected, new posts are checked as they go up,
   and the result comes back as a DM or a notification. Use an event trigger rather than a
   polling cron job.
6. **Keep the law current.** Add the 1 July 2026 amendment to the rules, and load new Board
   bulletins into the retrieval index every month.
   [MET-26](https://linear.app/meta26isik/issue/MET-26)
7. **More formats and channels.** Reels and video, all carousel slides, then WhatsApp.
   [MET-33](https://linear.app/meta26isik/issue/MET-33), [MET-32](https://linear.app/meta26isik/issue/MET-32)
8. **Seller features.** A scan of an account's existing posts, an influencer collaboration
   kit, one-click lawyer review and a dated check log.
   [MET-28](https://linear.app/meta26isik/issue/MET-28)

## 3. Later: our own models

The product runs on hosted Muse models with prompting. We are not tied to them: if a better
model comes out, we switch. Training our own model is not planned for now. On 5 Dec the team
canceled the Glimmer Gate V3 work ([MET-37](https://linear.app/meta26isik/issue/MET-37) and related issues) and closed PR #36; the branch
`tuna/MET-37-v3-image-data` and the V1 and V2 results stay as a starting point.

We would come back to it for two reasons:

- **Local deployment.** A model that runs inside a customer's own infrastructure, so their ads
  never leave it. The B2B step below needs this.
- **Cost and speed at volume.** In the benchmarks, the fine-tuned model answered a rule in about
  1.5 s without generated reasoning ([model-benchmark.md](model-benchmark.md)).

Before training again, label real seller posts (section 2, step 1). Every V1 and V2 number
measures agreement with Board descriptions, not accuracy on what sellers send.

## 4. Growth path

| Step | Customer | How they reach us | Why they pay |
| --- | --- | --- | --- |
| 1 | Small sellers on Instagram, Turkey first | A DM, then the web dashboard | No legal team, and Board fines are large for a small shop (numbers in the deck, [MET-52](https://linear.app/meta26isik/issue/MET-52)) |
| 2 | Individual influencers | The same DM and dashboard | Paid posts without a clear ad label are fined as undisclosed advertising |
| 3 | Sellers on store platforms and marketplaces | An app in the ikas, Shopier and Ticimax app stores; Trendyol and Hepsiburada later, through a partnership | Their product pages and campaign banners make the same discount and product claims as a post |
| 4 | Influencer agencies | A panel where they review their creators' ads before they post | They already review ads by hand. We cut that work. |
| 5 | Brands with in-house ad review teams (B2B) | A review panel and an API, running locally on our own models | Workload, and their data stays inside the company |
| 6 | Ads Manager users and agencies | A check inside the ad-creation flow ([MET-15](https://linear.app/meta26isik/issue/MET-15)) | The check happens where the ad is made |
| 7 | Other countries | A new rulebook and Board data per country | Same product, new law |

### Marketplace integration

Check what a seller lists, not only what they post: product titles, descriptions, campaign
banners and discounted prices.

- **Store platforms first.** ikas has an app store that can sell our plan and bill for it.
  Shopier has an app store, an API and webhooks; Ticimax has an app market and a web service
  API. A webhook lets us check a new or changed product as it goes live, like the automatic
  review planned for Instagram posts (section 2, step 5).
- **Prices from the platform.** With the platform's product data we can record prices over time
  and check Article 14's 10-day lowest price ourselves, instead of asking the seller.
- **Marketplaces later.** Trendyol has only a partner API and no app store for sellers, so it
  needs a partnership first. Hepsiburada is not researched yet.

The channel and pricing research is in [business-model.md](business-model.md).

What carries through every step: the law and Board decisions stay current through retrieval,
each result explains itself with the article and similar decisions, and a seller gets a calibrated
risk level that a plain chatbot prompt doesn't give.
