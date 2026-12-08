---
name: flying-blue
description: Air France KLM Flying Blue awards. Light, Standard and Flex award fares on AF and KL flights (since September 2026) and what each includes, monthly Promo Rewards timing, dynamic pricing, phone holds and the phone booking fee, the 25 percent child discount, Flying Blue Family pooling, and getting miles in 1:1 from Amex MR, Chase UR, Capital One, Citi, Bilt, Wells Fargo and Rove. Use for any Air France, KLM or Flying Blue award, Promo Rewards, or "is Light or Standard worth it".
category: reference
summary: Flying Blue awards. Light, Standard and Flex fares, Promo Rewards timing, phone holds, child discount, Family pooling, 1 to 1 US transfer partners.
---

# Flying Blue

Air France and KLM's program. It's reachable 1:1 from every major US transferable currency, prices awards dynamically, runs monthly Promo Rewards and, since 8 September 2026, sells AF and KL awards as Light, Standard or Flex.

Every fact carries a confidence label. Confirm on flyingblue.com, airfrance.us or klm.com before transferring anything. Never fill a price from memory.

## Search

- **Seats.aero source: `flyingblue`.** Cached data. Use the `seats-aero` skill and pull ALL programs first, per `lessons-learned`. Seats.aero shows seat counts for Flying Blue, so drop results with fewer seats than the party needs.
- **Final price check on airfrance.us or klm.com** (award search). Seats.aero doesn't show the Light, Standard and Flex split, Promo Rewards discounts or the child discount.
- **One-way awards** price on their own. Mix freely with other programs (for example Flying Blue out, an `avios` program back).
- Named Flying Blue sweet spots (Promo Rewards to Europe, LAX to Tahiti) are in [`award-sweet-spots`](../award-sweet-spots/SKILL.md). Free stopovers are in [`stopovers`](../stopovers/SKILL.md).

## Light, Standard and Flex award fares

Since 8 September 2026, Flying Blue awards on flights **operated and marketed by Air France or KLM** come in three fares in economy, premium and business. La Première is excluded. LIKELY (TPG, Frequent Miler, Prince of Travel and Upgraded Points agree, quoting Flying Blue's announcement).

| Without status | Light | Standard | Flex |
|---|---|---|---|
| Miles | Lowest | More | Most |
| Checked bag | None in economy and premium. 1 in business | 1 in economy. 2 in premium and business | Same as Standard |
| Changes and refunds | Not allowed | EUR 70 per ticket | Free |
| Advance seat selection | Paid | Paid | Included |
| Business lounge | Paid | Included | Included |

- **Light only appears at the lowest award price.** A higher dynamic price books as Standard. LIKELY (Frequent Miler, from Flying Blue).
- **Business Light** is limited to O and Z fare classes. LIKELY.
- **Status overrides the fare.** Elite baggage, seat and lounge benefits still apply on Light. Platinum and Ultimate members change and refund any fare free. LIKELY.
- **Partner-operated awards** (Delta, Virgin Atlantic, Kenya Airways and others) keep the old rules. An itinerary that mixes AF or KL with a partner flight is sold as **Standard only**. LIKELY.
- **One fare brand per booking**, though a brand can be mixed across cabins (Economy Light with Business Light, not with Business Flex). LIKELY.
- Tickets issued before 8 September 2026 keep their original conditions, even after a change. LIKELY.
- A change reprices the miles at the current dynamic price, plus the fee where one applies. LIKELY.
- **Always price Light against Standard.** For a party that might change plans, the miles difference is often cheaper than losing a non-refundable Light award. Show both totals.

## Promo Rewards (monthly)

- Monthly discounts on selected **Air France and KLM** routes, up to about 25% off the usual minimum. Partner flights are excluded. LIKELY.
- A new list appears around the **first of each month**, each with its own booking deadline and travel window. Popular business routes sell out within days, so check on the 1st. LIKELY.
- The discount applies at the lowest price level, so it only helps on dates where saver space exists. LIKELY.
- Promo Rewards fall outside the standard cancellation provisions in the terms. Treat a Promo Reward as non-refundable unless the booking page says otherwise. LIKELY (Flying Blue terms as quoted by a secondary source).
- **Does not stack with the child discount.** The promo discount applies to adult tickets only. LIKELY (TPG and Frugal Flyer).
- Sources: https://onemileatatime.com/airfrance-klm-discounted-awards , https://milesopedia.com/en/rewards/special-offers/flying-blue-promo-rewards/

## Taxes and surcharges

- Taxes and carrier surcharges are paid in cash on top of the miles. AF and KL long-haul business carries meaningful surcharges. Compute cpp on the **total out-of-pocket** (see `points-valuations`).
- Departure country changes the government taxes. Price the same date from each candidate airport on the booking engine and compare the tax line before recommending a positioning flight.

## Holds

From `data/award-holds.json` (VERIFIED there): Flying Blue holds exist but need a **phone call**. Up to about 3 days, and a **USD 25 phone booking fee** when the held ticket is finalised. Partner holds are at the agent's discretion. The workflow is to hold by phone, transfer (Amex MR and Chase UR post instantly to Flying Blue), then ticket. See [`award-holds`](../award-holds/SKILL.md).

## Children and infants

- **Child 2 to 11: 25% off the award miles** when travelling with an adult, booked on the Air France or KLM website or app. VERIFIED (klm.com Flying Blue Family page).
- The discount is reported to apply only on AF and KL flights. LIKELY (OMAAT, Frugal Flyer). TPG's 2022 launch article said partner flights too, so price the child on the booking engine.
- **Infant under 2 on lap:** reported at 10% of the cash fare, not miles. UNVERIFIED (single source). An infant in their own seat is reported to pay the full adult price, without the 25% discount. UNVERIFIED.
- Work out the child's age on every segment date.

## Flying Blue Family (pooling)

From klm.com, VERIFIED:

- Up to **8 members: 2 adults and 6 children**. The leader must be 18 or older. A Family can be created 24 hours after joining Flying Blue.
- **Only the leader transfers**, from members' accounts into the leader's own, in full or in part. Transfers are free and final. XP is not shared.
- Members need 7 days of Flying Blue membership before their miles can be transferred. The first transfer can take up to 72 hours.
- Transferred miles stay valid for 2 years. A member stays in a Family for at least 6 months and can only be in one Family at a time.
- Miles earned by children don't expire before they turn 18.

## Getting miles in

All 1:1 per `data/transfer-partners.json`. Check `transfer-bonuses` first, because Flying Blue bonuses are common and change which currency is cheapest.

| Currency | Ratio | Notes |
|---|---|---|
| Amex MR | 1:1 | Instant |
| Chase UR | 1:1 | Instant |
| Capital One | 1:1 | Instant |
| Citi TY | 1:1 premium cards, 1:0.7 no-fee cards | See `citi_ty._note` |
| Bilt | 1:1 | Usually instant, Bilt allows up to 48 hours |
| Wells Fargo | 1:1 | |
| Rove | 1:1 | |

- **Cheapest currency first.** With several currencies at 1:1, spend the one with the lowest opportunity cost (`points-valuations`) or a live bonus.
- **Never transfer without an award found.** Hold by phone if needed (above), then transfer.

## Output

For each option: miles per person and for the party, Light, Standard or Flex (and what the Light fare drops), child discount applied or not, Promo Reward or not, cash taxes and surcharges, cpp on total out-of-pocket, the transfer source and any bonus, and whether the price came from the live booking page or the Seats.aero cache.

## Cross-References

- [`award-sweet-spots`](../award-sweet-spots/SKILL.md): Flying Blue Promo Rewards to Europe, Air France LAX to Tahiti
- [`stopovers`](../stopovers/SKILL.md): Flying Blue free stopovers (phone booking)
- [`award-holds`](../award-holds/SKILL.md): phone holds and the USD 25 fee
- [`transfer-partners`](../transfer-partners/SKILL.md) and [`transfer-bonuses`](../transfer-bonuses/SKILL.md): getting miles in
- [`avios`](../avios/SKILL.md): pair a Flying Blue one-way with an Avios one-way
