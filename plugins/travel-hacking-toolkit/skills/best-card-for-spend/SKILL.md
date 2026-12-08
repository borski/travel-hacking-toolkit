---
name: best-card-for-spend
description: Earn-side optimizer. Given a purchase, merchant or spending category, ranks the cards in the user's wallet by real value returned (points per dollar times cents per point), not by raw multiplier, applies category caps and issuer travel portal rates, and stacks shopping portals, card-linked offers and promos on top. Use for "which card should I use", best card for dining or groceries or travel, maximize points or cash back on a purchase, earn rate, card to swipe, Rakuten or shopping portal, airline mile portal, card-linked offers, stacking, and before any sizeable purchase. Reads data/my-cards.local.json (copy from data/my-cards.example.json).
category: loyalty
summary: Wallet-based card ranking for cash spend. Value first (cents back per dollar), parent-category fallback, merchant classification, cap cutoffs, portal rates, and the stacking checklist.
api_key: None (local data)
---

# Best Card for Spend

The rest of the toolkit optimizes the burn side (redeeming points). This skill is the earn side. When the user is about to pay cash, which card returns the most value, and what else stacks on top.

**Raw multipliers lie.** 6x in a 0.6 cent hotel currency is 3.6 cents per dollar. 2x in a 1.6 cent transferable currency is 3.2 cents. 4x in a 1.7 cent currency is 6.8 cents. Rank by `multiplier × cpp`, never by multiplier alone.

## Data

| File | What it holds | Committed |
|------|---------------|-----------|
| `data/my-cards.local.json` | The user's wallet. Earn rates, caps, portal rates, verification stamps. | No, gitignored |
| `data/my-cards.example.json` | Illustrative wallet with the full schema. Copy it to start. | Yes |
| `data/points-valuations.json` | Cents per point, floor and ceiling. The script uses the floor by default. | Yes |
| `data/merchant-categories.json` | Spend categories, their parent chain and merchant names. | Yes |
| `data/earn-stack.local.json` | The user's shopping portals and promo sources. Falls back to `data/earn-stack.example.json`. | No, gitignored |

**No wallet yet?** The script exits with code 2 and prints the fix: `cp data/my-cards.example.json data/my-cards.local.json`. Help the user replace the example cards with theirs, then verify each card's rates (Step 2). Every example card is marked unverified on purpose.

## Running the script

`scripts/best-card.py` does the math. Run it. Don't recompute by hand.

```bash
python3 scripts/best-card.py dining --amount 250
python3 scripts/best-card.py --merchant "Whole Foods" --amount 180
python3 scripts/best-card.py groceries --amount 500 --spent-ytd dining-grocery=24800
python3 scripts/best-card.py hotels --via-portal chase_travel
python3 scripts/best-card.py online_retail --amount 300 --portal-pct 8 --portal-currency amex_membership_rewards --portal-name Rakuten
python3 scripts/best-card.py hotels --json          # ranking + reverify list for the agent
python3 scripts/best-card.py --table                # every card x every category
python3 scripts/best-card.py --list-categories      # categories and their parents
python3 scripts/best-card.py --portals --promos     # booster registry
python3 scripts/best-card.py dining --cards path/to/other-wallet.json
```

**Categories** come from `data/merchant-categories.json`. Run `--list-categories` for the current set.

**Parent fallback.** If a card has no rate for a category, the script walks up the chain: `hotels`, `flights`, `vacation_rentals`, `car_rentals`, `cruises` and `transit` fall back to `travel`, then `other`. A card with 2x general travel earns 2x on a hotel query. Narrow categories (`online_grocery`, `streaming`, `ev_charging`, `wholesale_clubs`) go straight to `other` so a broad rate never overstates them. A card that lists a subcategory explicitly always beats its parent. The Earn column says which rate applied, for example `2x (as travel)` or `1x (base)`.

**Merchant matching** uses whole-word matches, longest name first. `Uber Eats` is dining and `Uber` is transit. `United Airlines` is flights and `United Rentals` is not. `Costco` is a warehouse club, not groceries, and `Costco Gas` is gas. When a merchant isn't recognized, the script says so. Pick the category yourself, tell the user which one you chose, and add the name to `data/merchant-categories.json` if it'll come up again. The card network's merchant code decides the real category, so treat the match as a hint.

**Caps.** A cap in the wallet (`{"amount": 25000, "period": "calendar_year", "after_rate": 1}`) prints as a note until you pass `--spent-ytd`. With it, spend past the cap earns the after rate, and a purchase that crosses the cap is split (`$200 at 4x, $300 at 1x`). `--spent-ytd 24800` applies to every capped card. `--spent-ytd ID=24800` targets one card by `id` or name. For a quarterly cap, pass quarter-to-date spend.

**Issuer travel portals** (`portal_earn` in the wallet) are bookings, not swipes. By default they're listed under the ranking, not mixed into it. Pass `--via-portal <key>` to rank as if booked through that portal. Always compare the portal's price with booking direct. A higher multiplier on a higher price can lose.

## Workflow for "which card for X?"

Run in order.

1. **Classify the purchase.** Use `--merchant` or pick the category. If it's ambiguous, choose the most likely one and say so.
2. **Verify the contending cards' rates live.** The wallet is a cache. Card categories change without warning. Only check the cards that could win this category, usually one or two. Use the issuer's own card page (web fetch or search). Trust issuer pages over aggregators. Phrase every rate as "verify live against issuer terms" until you've done that. If the live rate differs, update the card in `data/my-cards.local.json` (`earn`, `caps`, `portal_earn`, `last_verified` = today, `verified` = true, `verified_source`) and rerun.
3. **Ask about caps only when they matter.** If the winner has a cap and the purchase is big or it's late in the period, ask how much they've spent, or rerun with `--spent-ytd`.
4. **Run the script** with `--amount` when you know it. Read the "Re-verify" list at the bottom. Any flagged card in contention is a verification to-do for this answer.
5. **Present** the ranked markdown table, a one-line recommendation with the cpp math, any cap note and the as-of date of the valuations (`python3 scripts/data_status.py age data/points-valuations.json`).
6. **Mention portal-only rates separately** when the script lists them. They need a portal booking and a price check.
7. **Run the stack** (below) for anything sizeable.

## Freshness

Each card carries `last_verified` (ISO date), `verified` (true only after a check against the issuer) and `verified_source`. `_meta.reverify_after_days` (default 30) is the staleness limit. The script flags unverified cards, verified cards past the limit, unknown category keys, a missing `other` rate and a `points_program` with no valuation. `--json` returns the same list under `reverify`.

## Stacking: the full checklist

The swipe is only the base layer. Each layer is independent, so missing one never blocks the others. Look up every rate live at decision time. Never use a stored number.

1. **Card-linked offer.** Amex, Chase, Capital One and Citi offers live in each issuer's app. Add the offer to the card before buying.
2. **Shopping portal click-through.** Compare cash portals and airline mile portals by value at cashbackmonitor.com or evreward.com. A lower rate paid in a 1.7 cent currency can beat a higher cash rate. Then stack it: `--portal-pct <live %> --portal-currency <key or cash>`.
3. **Merchant loyalty account and any registered promo.** Hotel and airline promos usually need registration before the stay or flight.
4. **Swipe the winning card** from the script.
5. **After the purchase,** check for receipt or card-linked mile offers that are live.

**Online purchases.** The portal often dominates. 8% in a 1.7 cent currency is about 13.6 cents per dollar against 1 to 4x on the card, so which portal matters more than which card.

**Hotel and airline bookings.** A shopping portal that clicks through to the brand's own site is still a direct booking. Points and elite credit post, and the portal stacks. Portals that rebook through an online travel agency (Expedia, Hotels.com, Booking.com) usually strip loyalty earning. Avoid those when status or points matter.

## Accumulation playbook

Mention whichever of these apply to a sizeable purchase without waiting to be asked. Each is a live check.

- **Airline and hotel shopping portals pay miles.** They run the same merchant networks as cash portals. Compare by value using `points-valuations`. They're also a cheap way to top off an account that's a few hundred miles short of an award.
- **Airline dining programs** (run by Rewards Network) pay miles on top of the card's dining rate at enrolled restaurants once a card is registered. A card can be enrolled in one program at a time, so pick the program whose miles the user values most.
- **Buy points only against a priced redemption.** Buying is justified only when a specific award is bookable now, the purchase price per point is below that award's cpp, and it's a top-off, not the whole award. Check for current bonus sales before dismissing it.
- **Two-player referrals.** Before either player applies for a card, check whether the other holds it. A referral adds points to the household for the same application. Route big purchases to whichever player's card is inside a welcome-bonus spend window (see `card-strategy`).
- **Gift cards shift spend into bonus categories.** Three caveats every time: caps still apply, some issuers exclude gift card purchases from offers and bonuses, and heavy gift card volume can get accounts closed. Keep it to planned spend.
- **Big one-off payments.** Taxes, insurance and tuition can often be paid by card for a processor fee. Run the fee against the value earned. It's usually negative unless the spend unlocks a welcome bonus or the card earns more than the fee in value.

## What this skill does not do

- It doesn't track welcome-bonus spend or annual-fee breakeven. Use `card-strategy` for whether to get, keep or cancel a card.
- It doesn't know live cap consumption. The user supplies it with `--spent-ytd`.
- It ranks earning. For whether to burn those points, hand off to `points-valuations`, `transfer-partners`, `transfer-bonuses` and `award-sweet-spots`.
