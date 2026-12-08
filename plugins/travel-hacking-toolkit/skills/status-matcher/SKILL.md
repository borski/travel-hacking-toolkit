---
name: status-matcher
description: Live, crowdsourced status match reports from statusmatcher.com (Match, Challenge or Deny, with dates, tiers on both sides and what proof worked). Use it to find which programs have recently matched the elite status the user already holds, or how a target program has treated recent requests. Load whenever the user mentions their elite status, asks "what can my Marriott Platinum get me", "can I match into Hyatt", status match, status challenge or statusmatcher.com, and before recommending any match from the status-match skill. Complements status-match, which holds the program-published rules and lifetime limits.
category: loyalty
summary: Live crowdsourced status match reports from statusmatcher.com. Finds programs that recently matched the status you hold.
api_key: None (public site)
---

# Status Matcher

Elite status in one program can often be matched into another. [statusmatcher.com](https://statusmatcher.com/) collects reports from people who tried: outcome (Match, Challenge or Deny), date, the tiers on both sides and what proof they sent. This skill reads those reports **live** and turns them into a short list of opportunities.

- **Script:** `scripts/statusmatcher.py` (stdlib only, 1 request per second, 24h cache in the gitignored `.cache/statusmatcher/`).
- **Program map:** `data/statusmatcher-slugs.json` (program to statusmatcher.com page, slugs checked against the site's sitemap).
- **Tests:** `scripts/tests/test_statusmatcher.py` runs offline against synthetic fixture HTML.

## status-matcher vs status-match

Two skills, two jobs. Use both.

| | `status-matcher` (this skill) | [`status-match`](../status-match/SKILL.md) |
|---|---|---|
| Source | Live crowdsourced reports from statusmatcher.com | Program-published rules in `data/status-match.json` |
| Answers | "Who has matched people like me recently, and how?" | "Is this match allowed, what does it cost, how often can I do it?" |
| Confidence | Always **UNVERIFIED** (crowdsourced) | VERIFIED or LIKELY per program |
| Freshness | Live, 24h cache | Refreshed every 90 days |

This skill **finds** opportunities. `status-match` **decides** whether to spend them (lifetime limits, paid concierge fees, card-granted alternatives). Never recommend applying on the strength of statusmatcher.com reports alone.

## Content rule (public repo)

statusmatcher.com's terms forbid reusing its content without written consent. Summarise reports in the conversation and link them. **Never write report text into a tracked file.** Don't add it to `data/`, a skill, a test fixture, a trip log or a weekly refresh workflow. The cache under `.cache/` is gitignored for this reason.

## Workflow

### 1. Get the user's current statuses

- If `AWARDWALLET_API_KEY` and `AWARDWALLET_USER_ID` are set, pull elite status with the `awardwallet` skill (its "Elite status across all programs" jq recipe).
- Otherwise use what the user said in the conversation. If they named none, ask once which elite statuses they hold. Most matches need an existing status to match from.

### 2. Pull outbound opportunities (matches FROM their status)

```bash
python3 scripts/statusmatcher.py --from "marriott=Platinum" --from "hilton=Diamond" --months 12 --details 5 --format table
```

- `--from PROGRAM[=TIER]` is repeatable. The `=TIER` part only labels the output.
- `--details N` opens the N newest reports per program to read the tiers on both sides (e.g. Gold to Silver). Use it for the shortlist, not everything.
- `--months 12` is the default window. `--months 0` means all time.
- The default output is JSON. `by_counterpart` groups reports by target program with Match / Challenge / Deny counts, success rate and latest date.

### 3. For a specific target, look from the other side too

```bash
python3 scripts/statusmatcher.py --to "world of hyatt" --details 5 --format table
```

This adds the target's all-time outcome summary (`into_summary`), how to apply (`how_to_request`, `request_links`) and the tiers the program grants (`tiers_offered`).

`python3 scripts/statusmatcher.py --list` shows every mapped program. If a program is missing, find its slug on https://statusmatcher.com/sitemap (slugs are case-sensitive) and add it to `data/statusmatcher-slugs.json`. Hotel groups use one brand page that shows group-level reports (Accor uses `sofitel`).

### 4. Filter to what matters

Keep a target only if it passes all of these:

1. **Recent success.** At least one Match or Challenge in the last 12 months, and more successes than denials. A single old report is a lead, not an opportunity.
2. **Tier fit.** Compare the user's tier with what worked. If every success came from a higher tier than the user holds, say their tier is unproven.
3. **Travel fit.** The status must help on travel the user actually has coming up (the current trip, their home airport's carriers, hotel chains they book). A match into an airline they never fly is wasted.

### 5. Apply the status-match rules

For every target that passes, load [`status-match`](../status-match/SKILL.md) and `data/status-match.json`:

- **Lifetime and once-per-N-years limits first.** A wasted match can't be undone. If no travel in the next 6 to 12 months uses the status, the verdict is "hold".
- **Card-granted status beats a one-time match.** Check Path 3 in `status-match` before recommending an application.
- **Free direct match beats paid concierge.** For paid statusmatch.com matches, weigh the fee against the benefit on the user's real trips.
- **Challenges.** Note what has to be completed (stays, flights, spend) and whether upcoming travel covers it in the window.

### 6. Present

| Target | Your status → reported tier | Reports (12 mo) | Latest | Cost | Lifetime limit | Fit | Verdict |
|---|---|---|---|---|---|---|---|
| (target program) | (your tier) → (tier in reports) | 3 Match, 0 Deny | YYYY-MM-DD | Free | None known | Upcoming trip uses it | Apply before the trip |

- Link the newest supporting report for each row.
- **Verdicts:** apply now, apply before trip X, hold (no travel uses it yet), or skip.
- Mark every row **UNVERIFIED** (crowdsourced). Confirm on the program's own page, or the statusmatch.com FAQ for paid matches, before applying.
- Mention what proof worked in the reports (status card screenshot, recent activity, an upcoming booking). An upcoming booking often matters, so time the application after booking the trip.

## Failure handling

- **Fetch or parse error:** the script returns `error` for that program and exits nonzero only when every lookup failed. Say the lookup failed and why. Never report "no opportunities" after an error.
- **Layout change:** if every program fails with "layout not recognised", the site's HTML changed. Update the regexes in `scripts/statusmatcher.py` (`ITEM_RE`, `SUMMARY_RE`, `parse_company`), mirror the new markup in the synthetic fixtures under `scripts/tests/fixtures/statusmatcher/`, and run `bash scripts/run-unit-tests.sh`.
- **No statuses known:** run `--to` lookups for the programs the trip uses and explain that most matches need a status to match from.

## Cross-References

- [`status-match`](../status-match/SKILL.md): published match rules, lifetime limits, paid concierge fees, card-granted status
- [`awardwallet`](../awardwallet/SKILL.md): pulls the user's current elite statuses
- [`hotel-chains`](../hotel-chains/SKILL.md): maps a hotel brand to its loyalty program before looking it up here
- [`alliances`](../alliances/SKILL.md): a matched airline tier carries alliance benefits on partner carriers
