# Credit system (proposal)

Written 5 December 2026. [MET-57](https://linear.app/meta26isik/issue/MET-57). **Proposed, not built.** It simplifies the quota rules in [dm-types-quota.md](dm-types-quota.md) so that a prototype can implement them. Prices and costs below come from that spec and are estimates.

## One currency

Sellers hold **credits** ("kredi"). One balance pays for everything, so checks and image fixes need no separate counters.

| Action | Credits |
| --- | ---: |
| Check of a text, or of one image or video frame | 1 each |
| Redrawn ad with Muse Image (later, [MET-56](https://linear.app/meta26isik/issue/MET-56)) | 6 |
| First 2 revisions of a checked draft within 24 hours | 0 |
| Questions, the Article 14 form, opening a result link | 0 |
| A check that fails, or scores no rule | 0 |

A 5-image carousel costs 5 credits. The spec instead counts up to 3 images as one unit. Per image is easier to explain and follows our cost, which grows with each image.

An image fix weighs 6 because it costs about 6 times a check: about $0.01 for a Muse Image edit in the OpenRouter history, against a median $0.00175 for a full check with a warm cache ([MET-58](https://linear.app/meta26isik/issue/MET-58)). A check that misses the cache costs several times more.

## How sellers get credits

| Grant | Credits | Price | Lasts |
| --- | ---: | ---: | --- |
| Free | 10 | 0 | the calendar month |
| Kampanya pack | 40 | 149 TL | 60 days |
| Esnaf plan | 200 | 299 TL a month | the month |

At these prices a credit sells for 1.5 to 3.7 TL, and a typical check costs about 0.12 TL in model calls. DM conversation calls and free revisions add cost that no credit pays for.

The spec's trial, agency plan and light result card are left out of the first version.

## Rules

1. **Reserve, then check, then settle.** Credits are reserved before the first model call. They are spent only if at least one rule was scored or the discount form decided the result. Otherwise they are returned.
2. **All or nothing.** A check starts only if the balance covers every image.
3. **Spend what expires first.**
4. **One charge per check.** A repeated webhook or a double click reuses the same check ID. A retry after a release reuses its rows.
5. **A crash costs nothing.** A reservation older than 3 minutes is released.
6. **No debt and no automatic top-up.**

## Who holds a balance

- **DM:** the seller's Instagram-scoped ID, stored as a keyed hash.
- **Web:** there are no accounts yet, so web checks use no credits and stay under the IP limit and daily cap in [backend.md](backend.md). Once a seller can link the web page to their DM ([MET-31](https://linear.app/meta26isik/issue/MET-31)), both share one balance.

## Data

A `credits` module in `uyum/app/`, using the same SQLite file as `store`.

```sql
CREATE TABLE grants (
  id INTEGER PRIMARY KEY, user TEXT NOT NULL,
  kind TEXT NOT NULL,               -- free | campaign | plan | manual
  credits INTEGER NOT NULL CHECK (credits > 0),
  period TEXT NOT NULL,             -- '2026-12' for free and plan, the payment ID for a pack
  expires_at TEXT NOT NULL,
  UNIQUE (user, kind, period)
);
CREATE TABLE spends (
  check_id TEXT NOT NULL, grant_id INTEGER NOT NULL REFERENCES grants(id),
  credits INTEGER NOT NULL CHECK (credits > 0),
  state TEXT NOT NULL CHECK (state IN ('reserved', 'spent', 'released')),
  created_at TEXT NOT NULL,
  PRIMARY KEY (check_id, grant_id)
);
```

Balance = unexpired grants minus their reserved and spent credits. No balance column is stored, so it cannot drift. `reserve` runs in a `BEGIN IMMEDIATE` transaction, and the model call happens outside it.

```
balance(user) -> int
reserve(user, check_id, credits) -> bool
settle(check_id, billable)
grant(user, kind, credits, period, expires_at)
```

The free grant is created on a seller's first message of the month, so no scheduled job is needed.

## What the seller sees

Each result ends with the balance, for example "Kalan: 7 kredi". At zero the bot says when the free credits return and, once payments exist, offers a pack.

## For the hackathon

Payments are not part of it. If built before the demo: the two tables, the free grant, reserve and settle in the DM flow, the balance line, and a command to grant credits by hand. Packs and plans go on the pricing slide.

## Decided

- 10 free credits a month.
- An image fix costs 6 credits.

## To decide

- Per image (proposed) or the spec's 3 images per unit?
- Build the ledger before Sunday, or only show the design?
