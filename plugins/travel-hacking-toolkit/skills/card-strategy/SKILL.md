---
name: card-strategy
description: Credit card acquisition and portfolio strategy. Whether to get a new card and which one, welcome bonus ROI with Year 1 and Year 2 math, issuer application rules (Chase 5/24 and Sapphire once per card, Amex once per lifetime and pop-up, Citi Strata lifetime rule and 8/65, Capital One 6-month and Venture 48-month, Bilt one bonus per person), annual fee breakeven on honestly used credits, keep or downgrade or cancel, retention offers, and two-player household sequencing. Use for should I get this card, new card, apply for, welcome bonus, sign-up bonus, SUB, is the annual fee worth it, 5/24, product change, downgrade, cancel my card, keep or cancel, retention offer.
category: loyalty
summary: Card acquisition thinking partner. Redemption-first sequence, issuer rules from data/issuer-rules.json, Year 1 vs Year 2 ROI, honest credit valuation, keep/downgrade/cancel with the last-card forfeiture check.
api_key: None (local data)
---

# Card Strategy

`best-card-for-spend` answers which card to swipe. This skill answers the slower questions: which card to get next, whether an annual fee still earns its keep, and how two players sequence applications. A welcome bonus usually dwarfs a year of category earning, so acquisition often matters more than swipe optimization.

**Reference data:** `data/issuer-rules.json` (application and bonus rules per issuer, each with a confidence label and sources). Run `python3 scripts/data_status.py age data/issuer-rules.json` and quote the as-of date with any rule you use. Valuations come from `data/points-valuations.json`.

## Acquisition sequence

Run in order. Each step can stop or reshape the application.

1. **Start from the redemption, not the card.** What trip is this funding, in which program, at what cpp? A bonus in a currency the user can't spend well is a small bonus. Check what they already hold first: the `awardwallet` skill if it's configured, otherwise ask, plus `data/my-cards.local.json` if it exists. Don't recommend a card whose bonus adds to a currency they're already rich in unless that's the point, and say why.
2. **Check issuer rules before falling for a bonus.** Read the issuer's entry in `data/issuer-rules.json`:

   ```bash
   jq '.issuers.chase.rules[] | {id, rule, confidence}' data/issuer-rules.json
   jq '.issuers | to_entries[] | {issuer: .key, confidence: .value.confidence, last_verified: .value.last_verified}' data/issuer-rules.json
   ```

   An application that will be denied, or that burns a slot a better bonus needed, is worse than no application. Quote each rule's confidence label. If a rule decides the answer and isn't VERIFIED, check the issuer's current application terms before advising, and update the file if it changed (rule text, `confidence`, `sources`, `last_verified`, `_meta.last_updated`).
3. **Verify the current bonus live.** Bonuses get raised and cut constantly. Read the issuer's own application page first, then Doctor of Credit or Frequent Miler for elevated or targeted offers (referral links, in-branch, prequalified offers). The public offer is the floor, not the ceiling. State the as-of date.
4. **Run the ROI math** (below) for Year 1 and Year 2. If the minimum spend doesn't fit the user's normal spending in the window, stop. Manufactured urgency to hit a spend target destroys the value.
5. **Sequence for the household.** Player 1 refers Player 2 for a referral bonus plus a second welcome bonus on the same product, or the players alternate issuers to stay under the limits. One player can hold the premium card while the other holds the no-fee sibling.
6. **Plan the exit before applying.** Know now what month 13 looks like: keep (credits clear the fee), downgrade (which no-fee sibling keeps the account and its history), or cancel (after 12 months at the earliest, since earlier closures risk a clawback and the issuer relationship).

**Order across issuers** when several cards are planned: Chase first while under 5/24, Capital One early in a busy year because it's sensitive to recent inquiries, Citi early for the same reason, Amex is less sensitive to accounts at other banks. Confirm each rule's current confidence before relying on it.

## Welcome bonus ROI

```
Year 1 = bonus_points × floor_cpp
       + category_earn_delta          (vs the card the spend would otherwise go on)
       + credits_honestly_used
       − annual_fee
       − min_spend_opportunity_cost   (what that spend earns on the best card they already have)

Year 2 = category_earn_delta + credits_honestly_used − annual_fee
```

- **Use the floor cpp** from `points-valuations`, not a marketing valuation. Get the floor with `jq '.credit_card_points.<key>.floor' data/points-valuations.json`.
- **Credits count only at honest value.** A travel credit the user spends anyway counts at face value. A monthly credit for a service they don't want counts as zero. A credit that needs a portal booking at a higher price counts at the saving, not the face value. Never use the issuer's "up to $X in value" total.
- **Year 1 and Year 2 are separate answers.** A card can be a clear yes for Year 1 and a clear downgrade at month 13. Say both.
- **Compare against the best alternative application,** not against nothing. The real question is which bonus this application slot buys.

## Keep, downgrade or cancel (at each renewal)

1. **Fee posted?** Most issuers refund the fee if the card is closed within a window after it posts (often about 30 days). Check the issuer's terms for the exact window.
2. **Ask for a retention offer first.** A chat or call costs nothing. Take the offer if it flips the Year 2 math.
3. **Year 2 math positive:** keep.
4. **Negative, but the account age or credit line matters, or it keeps a transferable currency alive:** downgrade to a no-fee sibling, don't cancel.
5. **Last-card forfeiture check, every time.** Before recommending a cancel, check whether this is the last card earning or holding that currency (for example the only Chase card that can hold Ultimate Rewards, or the only Membership Rewards card). Closing it can forfeit the points, or leave only a short window to use them. Check the issuer's closure terms, then move, transfer or redeem the points first, or downgrade instead.
6. **Cancel only** when the downgraded card is also worth nothing to the user and the points are safe.

## What this skill does not cover

- Which card to swipe on a purchase: `best-card-for-spend`.
- Whether a redemption is good: `points-valuations`, `award-sweet-spots`, `transfer-partners`, `transfer-bonuses`.
- Card-granted elite status: `status-match` (Path 3).
