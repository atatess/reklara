# Small sellers: market, channels, competitors and data gaps

Research from 4 December 2026, after a mentor asked us to pick a narrower customer
than "every business". Verify every number against its source before it goes on a
slide. Linear issues are listed at the end.

## Customer

Instagram sole traders and micro-shops that run their own Meta ads: home goods,
cosmetics and handmade products. They have no legal team and nobody checks a post
before it goes out. Ata's mother runs a candle shop that fits this profile, and she
is the persona for the demo.

## Does the Board act against small sellers?

Yes. Counts come from `data/cases.jsonl`. "Individual" means a respondent name with
no company suffix (A.Ş., Ltd. and so on), which is a rough filter that also catches
influencers and doctors.

- In 2026 there were 443 violations by individuals. 316 got a stop order only, 88
  also got an access block, and 36 were fined. The median fine was 863,580 TL.
- Comparable Instagram sellers have been fined. By Silyon Beauty Cosmetic was fined
  550,059 TL (meeting 370). Mehmet Yaman Aktar, a herbal products shop, was fined
  1,083,706 TL (meeting 372).
- A candle case already exists. At meeting 363 (13 Nov 2025), Sebra Home advertised
  "Her Şeyde %50 İndirim" while scented candles and incense were excluded, and the
  campaign had no dates. It got a stop order. This is our discount rule family.
- In 2026, ad fines range from 99,339 TL to 39,916,524 TL
  ([Ministry notice](https://tuketici.ticaret.gov.tr/haberler/6502-sayili-tuketicinin-korunmasi-hakkinda-kanun-kapsaminda-uygulanan-idari-para-cezalari-1-ocak-2026-tarihinden-itibaren-25-49-oraninda-arttirildi)).
  The Board weighs the advertiser's fault and economic situation, so small sellers
  tend to get smaller fines. The law has no exemption for small businesses.
- The Ministry and the Reklam Özdenetim Kurulu
  [scan social media ads with AI](https://www.haberturk.com/sosyal-medya-reklamlari-yapay-zeka-ile-taranacak-3459360-teknoloji).
  The Ministry says about 84% of the ads the Board reviews appeared on Instagram.

On stage, say it plainly: for a small seller the usual outcome is a stop order or an
account block, and sometimes a six-figure fine. Don't imply every seller gets fined.

## Meta: partner, not competitor

Meta's [Advertising Standards](https://transparency.meta.com/policies/ad-standards/)
make local-law compliance the advertiser's job. Meta's review checks Meta's own
policies, is mostly automated, and Meta says it won't catch every violation. An ad
can pass Meta's review and still be fined by the Board.

Pitch line: "Meta checks Meta's rules. We check Turkish law, before the ad goes out."
It helps Meta because small advertisers are less afraid to spend and fewer accounts
get blocked by the regulator. We plug into Ads Manager instead of replacing it.

Risk: Meta could build this. Our answer is local data: Board decisions, a new batch
every month, and calibrated outcomes. Meta has left local-law compliance to
advertisers and partners so far.

## Competitors

| Who | What | Why it doesn't serve our customer |
| --- | --- | --- |
| IntelligenceBank, Red Marker, RegEd | Enterprise marketing compliance software | Built for large companies, often in finance; English-first; US, UK and Australian rules |
| Cassidy, Loopholes, AdCreative.ai Compliance Checker | AI pre-launch claim checks | US (FTC) focus |
| AdShield, AdManage and other policy checkers | Predict whether Meta will reject an ad | Check Meta's policies, not the law |
| Cape.io | Pre-clearance for TV and video | UK broadcast (Clearcast, Ofcom) |
| Reklam Özdenetim Kurulu (RÖK) | Human pre-publication advice ("Yayın Öncesi Danışmanlık") | Closest local option. Human, slow, aimed at members. No public price found |
| Law firms | Manual review | Too expensive for a small shop |

A few searches found no Turkish AI product for this. Say "no tool covers Turkish law
for small sellers", not "no competitors".

## Meta Ad Library

Not a training source for us.

- Outside the EU, the Ad Library API returns only political and social-issue ads,
  plus ads that were shown in the EU. Turkish commercial ads aimed at Turkey don't
  come back. The library website shows them, but scraping it likely breaks Meta's
  terms.
- Library ads carry no compliance label. Board decisions arrive months after the ad,
  when it has usually been removed, so matching the two mostly fails.

The Meta app is useful for the Marketing API instead (MET-15): read an advertiser's
paused or draft ads, check them, then publish.

## Getting into Meta's ad tools

There is no plugin store inside Ads Manager where a third-party check appears in the
ad creation flow. We found no official page describing one. The routes that exist:

- **Ads MCP server.** Since July 2026,
  [any developer app can connect](https://developers.facebook.com/blog/post/2026/07/16/meta-ads-mcp-server/)
  through Facebook Login for Business. It can read, create and edit ads, and "rules"
  can restrict what an agent may change on an account. This works for the demo, and
  only accounts we manage for others need app review.
- **Meta Business Partner badge.** The Technology Partner track lives in Partnership
  Home and needs a Marketing API app with real usage. Badged partners get a listing
  in the partner directory. This is a directory listing, not a button inside Ads
  Manager. Roadmap, not hackathon.
- **Business Apps (Meta Business Extension).** Third-party apps can be
  [showcased in Business Suite](https://developers.facebook.com/products/business-apps/)
  after an application. It is built for commerce platforms (catalogs, pixels,
  Shops), so the fit for us is unclear.

## Channels

Small sellers create ads by tapping "Boost" on a post in the Instagram app, and no
outside tool can sit inside that tap. So we meet them in the apps they already use.
Every channel turns its input into the same shape (images, caption, optional video,
source) and gets back a short Turkish reply: verdict, corrected caption and the
closest Board decision ([MET-29](https://linear.app/meta26isik/issue/MET-29)).

| Channel | What we receive | Status |
| --- | --- | --- |
| Instagram DM to our business account | Shared posts and reels, or draft photos with a caption | Demo ([MET-30](https://linear.app/meta26isik/issue/MET-30)) |
| Website | Uploads, and later a picker of the seller's own posts | Demo UI ([MET-10](https://linear.app/meta26isik/issue/MET-10)) |
| WhatsApp | Photos, videos and screenshots. Links only after connecting Instagram | Roadmap ([MET-32](https://linear.app/meta26isik/issue/MET-32)) |
| Mobile app | Gallery drafts. Shares from Instagram only give a link | Roadmap ([MET-28](https://linear.app/meta26isik/issue/MET-28)) |
| Ads MCP server | Draft ads in Ads Manager, for power users and agencies | Roadmap ([MET-15](https://linear.app/meta26isik/issue/MET-15)) |

### What an Instagram DM share contains

Per Meta's [webhook examples](https://developers.facebook.com/docs/instagram-platform/webhooks/examples/),
DM attachments can be `image`, `video`, `audio`, `file`, `ig_post`, `ig_reel` and `reel`.

| Content | What we get | Gap |
| --- | --- | --- |
| Single-photo post | [`ig_post`](https://developers.facebook.com/docs/instagram-platform/webhooks/new) with media ID, image URL and the caption in `title` | None. Confirm `title` holds the full caption |
| Reel or video | `ig_reel` or `reel` with the video URL | Our model reads images only ([MET-33](https://linear.app/meta26isik/issue/MET-33)) |
| Carousel | Not documented. Probably the cover only | Other slides missing |

### Staying within the terms

- **Connect Instagram once** ([MET-31](https://linear.app/meta26isik/issue/MET-31)).
  With the seller's own token we can read their post's caption and every carousel
  slide through [`/children`](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-media/children),
  and match links shared in WhatsApp or the app against their own posts. Until then,
  the bot asks for the other slides as photos.
- **Never fetch a public Instagram page.** Scraping breaks Instagram's terms, and
  [oEmbed no longer returns images](https://developers.facebook.com/blog/post/2025/04/08/oembed-updates/).
- **WhatsApp only through the official Business Platform.** Since 15 January 2026,
  WhatsApp's business terms
  [ban general-purpose AI assistants](https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform/).
  Meta says this targets AI model providers, not businesses using AI for a specific
  service, so the bot only checks ads. Third-party sources say replies are billed
  since 1 October 2026 after 1,000 free a month per number; confirm with Meta.
- **The user starts every chat**, so we reply inside the 24-hour window.
- **Consent before training** ([MET-34](https://linear.app/meta26isik/issue/MET-34)).
  Submissions are the natural source for the small-seller dataset, but Meta's Platform
  Terms and KVKK limit how we may use them. Opt-in only, and read the Platform Terms
  first.

### Check before posting

A shared post is already public, and the Board treats an Instagram business post as an
ad even when it isn't boosted. Captions can be edited after posting; images can't.
So every channel also accepts a draft, and the pitch presents "send the draft before
you post" as the main flow.

## Pitch angle

Meta is pushing AI agents that create ads. Those ads still need a legal
check before they run in Turkey. We are the compliance gate between the agent and
"publish". The ask to Meta is a native pre-publish check slot in Ads Manager.

## Gaps in the current data

| Gap | Evidence | Effect |
| --- | --- | --- |
| Almost no compliant ads | General rule: 2,358 of 2,532 training cases are violations (93%). Only 19 cleared cases are from individuals. | The model has barely seen a compliant small-seller post and will over-flag them. |
| It reads the Board's findings, not the ad | `ad_text` holds the Board's findings, including facts the ad doesn't show, such as later price history. | At check time we only have a caption and an image. |
| Discount and proof rules always escalate | `indirim_fiyat` and `ispat` are "records" rules, so `Checker.check()` escalates them without scoring. | A "%50 indirim" post always comes back "ask a lawyer". |
| Rules changed after almost all our data | The 1 Jul 2026 amendment changed Article 14: the pre-discount price is now the lowest price in the 10 days before the sale, per sales channel. It also added rules on AI-generated people. | Labels mostly reflect the old text. The AI provisions don't appear as a separate entry in `data/regulation/articles.json`. |
| No small sellers among real creatives | The 49 curated creatives in `data/ads/platform_tr_20261204` come from large brands. | Nothing tests our actual customer yet. |

## Plan

### Features

Before Sunday:

1. Discount checker: a form plus rule checks for Article 14, turning discount checks
   into publish or fix.
2. Fix text: a template-based compliant caption, re-checked so it passes.
3. The closest Board decision shown with each verdict, from a keyword search over
   `cases.jsonl`.
4. Ads Manager: read a paused ad through the Marketing API, check it, publish.

5. The Instagram DM channel and the shared channel adapter (see "Channels").

Roadmap: connecting Instagram, WhatsApp, reels and video, a mobile app, an Instagram
account scan of existing posts, an influencer collaboration kit, one-click lawyer
review, a dated check log, and monthly Board updates.

### Data

Training:

- A. Rebuild Board examples from the ad copy the Board quotes (`ad_quotes`, 3,883 of
  4,507 cases) instead of its findings. Label records-dependent cases as escalate.
- B. Before and after pairs: fix violating cases and check the fixes by hand.
  Training only.
- C. Real small-seller posts, mostly compliant, from consenting sellers and public
  Instagram business posts. Two labellers per post.
- D. Recover the 46 Board-cited Instagram posts linked in `board_post_checks.csv`.
- E. Meetings 375 and later, plus examples for the 2026 amendment.

Testing, with each advertiser in one split:

1. The Board test set (exists). Report it as agreement with the Board.
2. A small-seller test set: at least 150 real posts from 40 or more sellers, with a
   realistic share of compliant posts. Report violations sent to publish (target at
   most 5%) and compliant posts flagged.
3. A fix test: do fixes pass the checker, and does a lawyer agree?
4. Unit tests for the discount checker.

Choose thresholds for new data on its own calibration split, never on its test set.

## Linear issues

| Issue | Task |
| --- | --- |
| [MET-19](https://linear.app/meta26isik/issue/MET-19) | Discount checker: Article 14 form and rule checks |
| [MET-20](https://linear.app/meta26isik/issue/MET-20) | Fix text from templates, then re-check |
| [MET-21](https://linear.app/meta26isik/issue/MET-21) | Show the closest Board decision with each verdict |
| [MET-22](https://linear.app/meta26isik/issue/MET-22) | Small-seller test set |
| [MET-23](https://linear.app/meta26isik/issue/MET-23) | Rebuild Board examples from quoted ad copy (data A) |
| [MET-24](https://linear.app/meta26isik/issue/MET-24) | Before and after training pairs (data B) |
| [MET-25](https://linear.app/meta26isik/issue/MET-25) | Recover the Instagram posts the Board cited (data D) |
| [MET-26](https://linear.app/meta26isik/issue/MET-26) | Update rules and data for the 2026 amendment (data E) |
| [MET-27](https://linear.app/meta26isik/issue/MET-27) | Fine amounts parsed 1,000 times too small |
| [MET-28](https://linear.app/meta26isik/issue/MET-28) | Roadmap features |
| [MET-29](https://linear.app/meta26isik/issue/MET-29) | Channel adapter: one input shape, one chat reply |
| [MET-30](https://linear.app/meta26isik/issue/MET-30) | Instagram DM channel |
| [MET-31](https://linear.app/meta26isik/issue/MET-31) | Connect Instagram: own posts, carousels, shared links |
| [MET-32](https://linear.app/meta26isik/issue/MET-32) | WhatsApp channel |
| [MET-33](https://linear.app/meta26isik/issue/MET-33) | Reels and videos |
| [MET-34](https://linear.app/meta26isik/issue/MET-34) | Consent and data use |

The Ads Manager findings are on [MET-15](https://linear.app/meta26isik/issue/MET-15)
and the pitch input is on [MET-12](https://linear.app/meta26isik/issue/MET-12).
