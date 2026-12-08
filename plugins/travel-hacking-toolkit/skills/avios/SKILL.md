---
name: avios
description: Avios across The British Airways Club, Iberia Club, Aer Lingus AerClub, Qatar Privilege Club, Finnair Plus, Vueling and Loganair. Move Avios rules (1:1, matching names, 30-day account age, Qatar only moves with BA), cheapest routes in from Chase, Amex, Capital One, Citi, Bilt, Wells Fargo and Rove, Iberia off-peak pricing on Iberia metal, reading Seats.aero qatar results as a hint for Iberia and BA space, the Finnair Plus fixed partner chart (American, Alaska and Hawaiian, JAL, Cathay, Qantas, LATAM), and per-program cancellation fees. Use for any BA, Iberia, Aer Lingus, Qatar or Finnair award, "combine Avios", "move Avios", or "which Avios program should I use".
category: reference
summary: Avios family rules. Move Avios, cheapest routes in from US currencies, Iberia off-peak, Qatar as a Seats.aero hint, Finnair fixed chart, cancellation fees.
---

# Avios

One currency, seven airline clubs: The British Airways Club, Iberia Club, Aer Lingus AerClub, Vueling Club, Qatar Airways Privilege Club, Finnair Plus and Loganair Loyalty. The same Avios price very differently depending on which club books the seat, so the skill is picking the club, then routing points into it.

**Reference data:** `data/avios-family.json` (move rules, club connections, US routes in, cancellation fees, Finnair chart). Transfer ratios stay in `data/transfer-partners.json`. Named sweet spots (Iberia business to Madrid, Qatar Qsuites, Qatar Avios on JetBlue Mint) stay in `data/sweet-spots.json`. Load [`award-sweet-spots`](../award-sweet-spots/SKILL.md) for those prices instead of repeating them here.

Every fact carries a confidence label. Never fill a price from memory. Run `python3 scripts/data_status.py age data/avios-family.json` and quote its as-of date with any number you take from the file.

## Pick the club

| Situation | Book with | Why |
|---|---|---|
| Iberia-operated flight (US to Madrid and beyond) | Iberia Club | Off-peak pricing on Iberia metal. See `award-sweet-spots`. |
| Qatar-operated flight (Qsuites) | Qatar Privilege Club | Qatar releases more space to its own members. See `award-sweet-spots`. |
| Short-haul American, Alaska or other oneworld flights | British Airways Club or Finnair Plus | BA prices partner flights by distance. Finnair prices by zone. Price both. |
| Long-haul on a partner where dynamic prices are high | Finnair Plus | Fixed zone chart (table below). |
| BA-operated long haul | Usually avoid | Heavy carrier surcharges. Check Aer Lingus and Iberia for the same route. |

## Move Avios rules

From avios.com terms and help pages, read 2026-12-08. VERIFIED unless marked.

- **1:1, free, usually instant.** Done online at avios.com only, not by phone.
- **Accounts must be linked first.** First name, surname and email must match, plus date of birth if either account has one. One linked account per club. 2FA required.
- **30-day account age.** An account must be at least 30 days old before it can move Avios. The terms apply this to outbound moves from BA, Iberia, Aer Lingus and Vueling, and the help pages say both accounts. **Open every Avios account the user might need today.** A brand-new Iberia account can't take an Avios move for a month.
- **Which clubs connect.** BA moves with all six others. Iberia, Aer Lingus and Vueling move with each other, Finnair and Loganair. **Qatar moves with BA only**, so Qatar to Iberia is two moves (Qatar to BA, then BA to Iberia). Finnair moves with BA, Iberia, Aer Lingus and Vueling.
- **Annual cap.** Members without elite status can move up to 1,000,000 Avios per club in any rolling 12 months.
- **Moving Avios doesn't reset expiry.**
- **Iberia 90-day lock: UNVERIFIED.** One 2026 source says Avios moved into Iberia are locked for 90 days. Older Iberia rules had a 90-day requirement. The current avios.com terms don't mention it. If the booking depends on it, move a small amount first and try to use it.

## Getting Avios in from US currencies

Ratios come from `data/transfer-partners.json`. Look them up with the `transfer-partners` skill, including Citi's 70% rate on no-fee cards. Routes from `us_routes_into_avios`:

| Currency | Direct to | To Iberia | To Qatar | To Finnair |
|---|---|---|---|---|
| Chase UR | BA, Iberia, Aer Lingus | Direct | BA, then move | BA or Iberia, then move |
| Amex MR | BA, Iberia, Aer Lingus, Qatar | Direct | Direct | BA or Iberia, then move |
| Capital One | BA, Qatar, Finnair | BA or Finnair, then move | Direct | Direct |
| Citi TY | Qatar | Qatar, BA, Iberia (two moves) | Direct | Qatar, BA, Finnair (two moves) |
| Bilt | BA, Iberia, Aer Lingus, Qatar | Direct | Direct | BA or Iberia, then move |
| Wells Fargo | BA, Iberia, Aer Lingus | Direct | BA, then move | BA or Iberia, then move |
| Rove | Qatar, Finnair | Finnair, then move | Direct | Direct |

- **Check `transfer-bonuses` first.** Avios bonuses (often to BA, Iberia, Aer Lingus or Qatar) change the cheapest club to transfer into. Move Avios afterwards at 1:1.
- **Citi has no direct BA transfer.** Route through Qatar. That path needs a BA account that is already 30 days old.
- **Award holds are scarce.** BA, Qatar and Iberia don't hold award seats (`award-holds`). Confirm space, check the 30-day rule on every account in the path, and only then transfer exactly what the award needs.

## Iberia pricing

- Iberia Club prices **Iberia-operated flights** by distance with **off-peak and peak** dates. Off-peak is the cheapest Avios use on Iberia metal. LIKELY.
- **Partner awards booked with Iberia Avios** (BA, American and other oneworld carriers) use partner pricing with no off-peak discount. Use Iberia Avios on Iberia metal. LIKELY.
- Iberia raised award prices by roughly 19% in June 2025. LIKELY.
- Iberia publishes a peak calendar. Read the price for the actual date in the iberia.com calendar view rather than assuming off-peak.
- Source: https://princeoftravel.com/points/iberia-club/

## Availability: Seats.aero `qatar` as a hint, not proof

- **Iberia, BA and Aer Lingus are not Seats.aero sources.** `qatar` and `finnair` are.
- Qatar Privilege Club can book oneworld partners, so `qatar` results on an Iberia, BA or Aer Lingus flight **hint** at saver space. Treat it as LIKELY at best. Confirm on iberia.com, ba.com or aerlingus.com before moving any points.
- The Qatar price is not the Iberia price. Qatar doesn't show Iberia's off-peak rate. Price only on the booking club's own site.
- Qatar results don't reliably show seat counts for a party. For two or more travellers, mark seat counts unverified until the booking site confirms them (see `seats-aero`).

## Finnair Plus fixed partner chart

Finnair Plus prices partner flights on a **fixed zone chart**. One price covers all flights within the origin and destination zones on that partner. It often beats dynamic pricing on expensive dates. Full US-relevant subset in `data/avios-family.json` under `finnair_partner_chart`. VERIFIED on finnair.com, 2026-12-08. One way, per person, taxes extra.

| Partner and zone | Economy | Business | First |
|---|---|---|---|
| American: within continental US and Canada | 16,500 | 27,000 | 40,000 |
| American: Europe to North America | 23,000 | 65,000 | 85,000 |
| American: North America to South America | 23,000 | 55,000 | 75,000 |
| Alaska and Hawaiian: continental US and Canada | 17,500 (Main) | 25,000 (Premium Class) | 37,500 |
| Alaska and Hawaiian: Hawaii to Hawaii | 10,000 (Main) | 17,500 (Premium Class) | 23,500 |
| JAL: Japan to the United States | 33,500 | 94,250 | 125,000 |
| Cathay: Asia to North America | 35,000 | 85,000 | 120,000 |
| Iberia: Europe to North America | 27,500 | 75,000 | |
| Qantas: Australia and NZ to North America | 40,000 | 95,000 | 150,000 |
| LATAM: South America to North America | 28,000 | 75,500 | |
| LATAM Brazil: domestic Brazil | 6,000 | 14,000 | |

**Rules (finnair.com, VERIFIED):**
- Partner-operated flights only. One partner per award, though Finnair flights can be added.
- Connections on the first possible flight. The page says no stopovers in one bullet and allows one extra stopover on round-trip intercontinental awards in another. Ask the agent before relying on a stopover.
- Mixed cabins price at the highest cabin. Ticketed within a day. Changes before departure for a fee. A cancellation fee applies. No waitlist.
- BA, Cathay, Iberia, JAL, Qantas and Qatar book on finnair.com. American, Alaska and Hawaiian, LATAM, Fiji and the rest book through Finnair Plus chat or phone.
- Since about November 2026 the chat agent only checks partner space when the account already covers the award. LIKELY. Move Avios into Finnair Plus before asking, which needs a Finnair account that is already 30 days old.
- Find partner space first in a BA or Iberia search (or the `finnair` and `american` Seats.aero sources), then ask Finnair to book it.

## Cancellation fees

Per person, for awards cancelled more than 24 hours out unless noted. In `data/avios-family.json` under each program.

| Club | Fee | Confidence |
|---|---|---|
| British Airways | USD 55 from North America (GBP 35 UK, EUR 42.50 eurozone), plus USD 25 by phone (waived for Gold). Avios forfeited inside 24 hours. | VERIFIED (ba.com) |
| Qatar | USD 25 more than 24 hours out, USD 100 from 24 to 3 hours. Avios forfeited inside 3 hours. Gold and Platinum main members free. | VERIFIED (qatarairways.com) |
| Iberia | EUR 25 (reported USD 40 for US customers), only on Iberia, Iberia Express and Air Nostrum flights. Basic awards not refundable. | LIKELY |
| Aer Lingus | EUR 42.50, until 24 hours before departure | LIKELY |
| Finnair | A fee applies. EUR 50 reported. | UNVERIFIED |

For a party of four, a wrong guess costs up to four times these numbers. Qatar inside 24 hours is USD 400.

## Pooling

- **Iberia Family Account:** 2 to 7 members, no address requirement reported, launched February 2026. LIKELY.
- **BA Household Account:** up to 7 members at the same address. LIKELY.
- Source: https://www.headforpoints.com/2026/02/06/iberia-club-family-account/

## Output

Per option: club used, Avios per person and for the party, taxes and carrier charges in cash, the US currency and route used to get the Avios in (with any transfer bonus), every Move Avios step and the 30-day status of each account, peak or off-peak (Iberia), the cancellation fee, and whether availability was confirmed on the booking club's site or only hinted by Seats.aero `qatar`.

## Cross-References

- [`award-sweet-spots`](../award-sweet-spots/SKILL.md): Iberia business to Madrid, Qatar Qsuites, Qatar Avios on JetBlue Mint, with current prices
- [`transfer-partners`](../transfer-partners/SKILL.md): ratios into BA, Iberia, Aer Lingus, Qatar and Finnair
- [`transfer-bonuses`](../transfer-bonuses/SKILL.md): live Avios transfer bonuses
- [`award-holds`](../award-holds/SKILL.md): why BA, Qatar and Iberia awards can't be held while points move
- [`seats-aero`](../seats-aero/SKILL.md): `qatar` and `finnair` sources
- [`partner-awards`](../partner-awards/SKILL.md) and [`alliances`](../alliances/SKILL.md): which club reaches which carrier
