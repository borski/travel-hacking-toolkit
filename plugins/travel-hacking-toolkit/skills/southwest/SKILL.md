---
name: southwest
description: Search Southwest Airlines fares and points pricing via Patchright browser automation. The only source for Rapid Rewards points pricing and Companion Pass math. Covers all fare classes and fare drop monitoring.
category: flights
summary: SW fare classes, points pricing, Companion Pass. Change flight price drop monitor.
api_key: None (requires Patchright)
docker_image: ghcr.io/borski/sw-fares
allowed-tools: Bash(python3 skills/southwest/scripts/search_fares.py *), Bash(python3 skills/southwest/scripts/check_change.py *), Bash(python3 skills/southwest/scripts/monitor.py *), Bash(python3 scripts/search_fares.py *), Bash(python3 scripts/check_change.py *), Bash(python3 scripts/monitor.py *), Bash(docker run --rm ghcr.io/borski/sw-fares *), Bash(docker run --rm -e SW_USERNAME -e SW_PASSWORD ghcr.io/borski/sw-fares *), Bash(docker pull ghcr.io/borski/sw-fares:latest)
---

# Southwest Airlines Search

Search southwest.com via Patchright (undetected Playwright fork). This is the only way to get **Rapid Rewards points pricing** and Companion Pass qualification.

**Southwest cash fares are no longer exclusive to this skill.** As of Nov 2026 the keyless [bilt](../bilt/SKILL.md) endpoint returns SW in all four fare brands, matching southwest.com to the cent (Duffel-backed, enabled per organisation). Bilt is faster and needs no browser. **Points are still exclusive here**, so any Companion Pass or RR redemption decision still runs through this skill.

**Requires Patchright** (undetected Playwright fork). Standard Playwright and agent-browser are detected and blocked by SW. Patchright patches the browser fingerprint to bypass detection.

**Must run headed (headless=False).** SW detects headless browsers even with Patchright. On macOS, a Chrome window briefly appears and closes. For background operation with no popup, use Docker:

> **Consider pinning this image before giving it credentials.** `ghcr.io/borski/sw-fares:latest` is a mutable tag and receives your Southwest (`SW_USERNAME`/`SW_PASSWORD`, for the `change` commands) credentials. Pin it to a reviewed `@sha256:` digest or build it locally (see the README section "Pinning Docker images"). Pinned or locally built commands are not pre-approved, so they will ask for permission.

```bash
# Search new flights (default, no login needed)
docker run --rm ghcr.io/borski/sw-fares --origin SJC --dest DEN --depart 2026-05-15
docker run --rm ghcr.io/borski/sw-fares --origin SJC --dest DEN --depart 2026-05-15 --return 2026-05-18 --points --json

# Check existing reservation for price drops (requires SW login)
docker run --rm -e SW_USERNAME -e SW_PASSWORD \
  ghcr.io/borski/sw-fares change --conf ABC123 --first Jane --last Doe --json

# List all upcoming trips
docker run --rm -e SW_USERNAME -e SW_PASSWORD \
  ghcr.io/borski/sw-fares change --list --json

# Build locally
docker build -t sw-fares skills/southwest/
```

The Docker image uses xvfb to create a virtual display inside the container. Patchright runs "headed" against xvfb, bypassing SW's headless detection without opening any windows on your machine.

```bash
# Install
pip install patchright && patchright install chromium

# Search cash fares
python3 scripts/search_fares.py --origin SJC --dest DEN --depart 2026-05-15

# Search cash + points
python3 scripts/search_fares.py --origin SJC --dest DEN --depart 2026-05-15 --return 2026-05-18 --points

# JSON output
python3 scripts/search_fares.py --origin SJC --dest DEN --depart 2026-05-15 --points --json
```

**Key implementation details learned the hard way:**
- Navigate to southwest.com homepage FIRST, then to the results URL. Direct URL without homepage warmup gets blocked.
- Use `fareType=POINTS` URL parameter for points pricing. Don't try to click the Points toggle on the page.
- Use a fresh persistent browser context (temp dir) each run to avoid fingerprint accumulation.
- Extract text from `[role='main']` NOT `<main>`. The `<main>` element contains the booking form. `[role='main']` contains the flight results.
- Flight cards start with a `# WN1234` (or `# WN1 / WN2`) header line. Each fare has its own accessibility label line (`Departs 7:00 AM, arrives 8:25 AM, nonstop, ... Basic`) with the price lines under it. Parse per label, not by position. Cash mode also shows `earn N Points` (Rapid Rewards earnings), which is NOT a price. (Layout changed Nov 2026. The old `View seats` terminator is gone. The parser keeps the old layout as a fallback.)
- The `WN` prefix is stripped from `flight_number` so monitor configs (`"3657 / 4630"`) keep matching.
- Points pricing can be non-monotonic. SJC↔SAN in Nov 2026 showed Choice (18,500) cheaper than Basic (20,000). Don't assume Basic is the floor.
- Always dismiss the cookie banner first. It blocks interactions.

## Prerequisites

```bash
pip install patchright && patchright install chromium
```

Or use Docker (no local install needed):
```bash
# Pre-built image (fastest)
docker pull ghcr.io/borski/sw-fares:latest

# Or build locally
docker build -t sw-fares skills/southwest/
```

## When to Use

- User asks about Southwest flights or fares
- Need points pricing (not available anywhere else)
- Need fare class breakdown (Basic, Choice, Choice Preferred, Choice Extra)
- Calculating Companion Pass value
- Comparing SW points vs cash vs other airlines

## When NOT to Use

- **Just need SW cash prices**: Use the `bilt` skill (keyless API, exact fares, all 4 brands) or `google-flights`. Both are faster than a browser scrape.
- **Completing purchases**: Find flights only. Do not book.
- **Non-Southwest airlines**: Use duffel, ignav, google-flights, or other skills

## Southwest Fare Classes

| Fare | Points | Cash | Companion Pass | Change/Cancel | Checked bags (U.S. mainland, one way) |
|------|--------|------|----------------|---------------|---------------------------------------|
| Basic (Wanna Get Away) | Lowest | Lowest | **NO** | Credit only | $45 first / $55 second |
| Choice (Wanna Get Away Plus) | Low | Low | **YES** | Transferable credit | $45 first / $55 second |
| Choice Preferred (Anytime) | High | High | **YES** | Refundable | $45 first / $55 second |
| Choice Extra (Business Select) | Highest | Highest | **YES** | Refundable + priority | **2 free** |

**Bags no longer fly free.** Southwest ended free checked bags for most fares on May 28, 2025, and raised the fee to $45/$55 for tickets booked, ticketed, or voluntarily changed on or after April 9, 2026 (older bookings keep $35/$45). Carry-on and personal item stay free on every fare. Source: [southwest.com/bagpolicy](https://www.southwest.com/bagpolicy), checked Dec 2026. Southwest can change these at any time, so re-check before quoting.

**Free checked bags (any fare):**
- **2 free:** Choice Extra fare, or A-List Preferred status
- **1 free (first bag):** A-List status, or Rapid Rewards credit cardmember. The primary cardmember must put their Rapid Rewards number on the reservation at booking, and the benefit covers up to 8 other passengers on the same reservation. Authorized users don't qualify.
- **From Jan 1, 2027** the tiers become Silver (first bag free), Gold (2 free) and Platinum (3 free).
- **Companion Pass:** the companion gets the same bag benefit as the member.
- No bag benefits on flights booked through a partner carrier.

**Critical for Companion Pass:** Only Choice and above qualify. Basic does NOT. This changes the CPP math significantly.

**Critical for cost comparisons:** Add bag fees to the total when comparing Southwest against other airlines. A family of 4 each checking one bag on Basic, with no Southwest card or status, pays $180 per direction in bag fees.

## Companion Pass CPP Formula

When CP is in play, one ticket buys travel for two:

```
Total cash value = qualifying_fare_cash x 2 passengers
CPP = total_cash_value / total_points x 100
```

Always frame as "points bought $X of travel for 2 people."

## Search: Use the Script

**Do NOT try to automate the SW booking form manually.** It's fragile and the form's React state doesn't cooperate with browser automation. Use the script instead, which navigates directly to the results URL.

```bash
# Local (opens a Chrome window briefly)
python3 skills/southwest/scripts/search_fares.py --origin SJC --dest DEN --depart 2026-05-15

# With return date and points
python3 skills/southwest/scripts/search_fares.py --origin SJC --dest DEN --depart 2026-05-15 --return 2026-05-18 --points

# JSON output for programmatic use
python3 skills/southwest/scripts/search_fares.py --origin SJC --dest DEN --depart 2026-05-15 --points --json

# Docker (no Chrome window, no display needed)
docker run --rm ghcr.io/borski/sw-fares --origin SJC --dest DEN --depart 2026-05-15 --return 2026-05-18 --points
```

The script handles everything: homepage warmup, cookie dismissal, result extraction, points toggle.

## How the Script Works

1. Launches Patchright (undetected Playwright) in headed mode with a fresh browser profile
2. Visits southwest.com homepage first to establish a normal browsing session
3. Navigates to the results URL with `fareType=USD` for cash or `fareType=POINTS` for points
4. Waits 15 seconds for SW's React app to render flight data
5. Extracts flight text from `[role='main']` (NOT `<main>` which is the booking form)
6. Splits cards on `# WN…` headers and reads each fare's own label block (retries the results load once if it comes back empty)
7. Cleans up the browser and temp profile

**Why fareType in the URL instead of clicking the Points toggle:** The Points label on the results page is in a different frame context than the flight cards. Clicking it via Playwright is unreliable. Using the URL parameter loads points results directly. Two page loads (cash + points) is more reliable than one load + a toggle click.

**Why [role='main'] not main:** SW has two content areas. The `<main>` HTML element contains the booking form. The `[role='main']` ARIA attribute marks the flight results. Using the wrong one returns zero flights.

## Output Format

**Always use markdown tables.** Show both cash and points in separate tables.

### Cash Prices

| Flight | Depart | Arrive | Stops | Duration | Basic | Choice | Ch Pref | Ch Extra |
|--------|--------|--------|-------|----------|-------|--------|---------|----------|
| #104 | 6:00AM | 9:35AM | Nonstop | 2h 35m | $277 | $317 | $387 | $432 |
| #1681 | 7:40PM | 11:05PM | Nonstop | 2h 25m | $209 | $249 | $319 | $364 |
| #481/3780 | 6:35AM | 12:05PM | 1 stop via PHX | 4h 30m | $219 | $259 | $329 | $374 |

### Points Prices

| Flight | Depart | Arrive | Stops | Duration | Basic | Choice | Ch Pref | Ch Extra |
|--------|--------|--------|-------|----------|-------|--------|---------|----------|
| #104 | 6:00AM | 9:35AM | Nonstop | 2h 35m | 23,500 +$5.60 | 27,000 +$5.60 | 33,000 +$5.60 | 36,500 +$5.60 |

### After Tables

- Calculate CPP for each fare class: `cash_price / points x 100`
- Flag which fares qualify for Companion Pass (Choice and above)
- If CP is in play, show the 2-pax value
- Compare against other airline options if available

## Troubleshooting

- **"No flights found"**: SW may have flagged the IP from too many automated requests. Wait a few minutes and try again, or try Docker (different network stack).
- **Chrome window pops up**: Expected in local mode. Use Docker for no popup.
- **Script hangs**: SW's page can take up to 20 seconds to render. The 15-second wait is usually enough but slow connections may need more.
- **"Oops" error page**: Retry after a short wait. SW's site can be flaky.

## Limitations

- **Headed mode required.** SW detects and blocks headless browsers, even with Patchright's stealth patches. Docker+xvfb is the workaround for background operation.
- **No codeshare data.** SW doesn't codeshare with anyone.
- **~20 seconds per search.** Homepage warmup + page render time. Slower than API sources.
- **Prices change frequently.** SW uses dynamic pricing. Results are point-in-time.
- **One-way searches only return departing flights.** For round-trip, the script fetches departure fares. Return flight fare search would require a second URL load (future enhancement).

## Change Flight Price Monitor (check_change.py)

**READ-ONLY script. NEVER modifies, changes, or cancels any flight.**

Logs into southwest.com, looks up an existing reservation, and reads the Change Flight page to check if prices have dropped below what was paid.

### Docker Usage (No Popup Window)

```bash
# Set your SW credentials however you like (env vars, 1Password, etc.)
export SW_USERNAME="your_username"
export SW_PASSWORD="your_password"

# List all upcoming trips (auto-discover confirmation numbers)
docker run --rm -e SW_USERNAME -e SW_PASSWORD \
  ghcr.io/borski/sw-fares change --list --json

# Check a specific reservation for price drops
docker run --rm -e SW_USERNAME -e SW_PASSWORD \
  ghcr.io/borski/sw-fares change --conf ABC123 --first Jane --last Doe --json

# Local (opens Chrome window, for debugging only)
SW_USERNAME=your_user SW_PASSWORD=your_pass \
  python3 scripts/check_change.py --conf ABC123 --first Jane --last Doe --debug
```

### Important: Use Legal Names

SW bookings use the legal name on the reservation, not nicknames. Use the exact first and last name that appears on the booking.

### How It Works

1. Logs into southwest.com via header login flyout
2. For `--list`: clicks My Account, expands accordion for each trip, extracts confirmation numbers
3. For `--conf`: navigates to Change Flight page, fills lookup form, selects both legs, clicks "Explore options"
4. Reads the change results page which shows **fare differences** for every available flight:
   - `CURRENT FLIGHT` = your booked flight (Basic cell shows "CURRENT", no change)
   - `+2,000` = this flight costs 2,000 points MORE than what you paid
   - `-2,000` = this flight costs 2,000 points LESS (savings, rebook opportunity)
   - `Unavail` = fare class sold out
5. Flags any flight with a negative diff as a savings opportunity

### Safety Guardrails

1. **DANGEROUS_LABELS blocklist**: "change this flight", "confirm", "cancel", "book", "purchase", etc.
2. **is_dangerous_click()** check on every button click after the login and lookup phases
3. **extract_results()** is read-only. Zero clicks after the leg selection + "Explore options" step
4. The script selects legs and views alternatives but NEVER selects a replacement flight or confirms any change

### Verified Working Selectors (Nov 5, 2026)

**Login flyout** (VERIFIED Nov 5, 2026, live):
- Trigger: `button:has-text('Log in')`
- Username: `input[aria-label*='Account']`
- Password: `input[name='password']`
- Submit: `button[type='submit']:has-text('Log in')`

**My Account trips tab** (VERIFIED Nov 5, 2026, live):
- Tab: `a[href*='/trips']` (the nav labels it just "Trips", not "My Trips")
- The dashboard "Upcoming Trips" widget can fail server-side with
  "We found some errors. Please try again later." That is NOT an empty trip
  list. The script falls back to `/myaccount/trips` and reports status
  `trips_unavailable` rather than claiming zero trips.

**Change flight lookup form** (VERIFIED Nov 5, 2026, live — fields renamed):
- Confirmation: `input[name='reservationForm.record_locator']`
- First name: `input[name='reservationForm.first_name']`
- Last name: `input[name='reservationForm.last_name']`
- Submit: `button#lookupReservation` (text: "Lookup reservation")

The ids match the names but contain a dot, so match on `name` to avoid CSS
escaping. The old `passengerFirstName` / `confirmationNumber` selectors are
dead. Note `[id*='firstName']` could never match `first_name` anyway, since
CSS attribute matching is case-sensitive.

**Leg selection** (UNVERIFIED since Apr 5, 2026):
- Checkboxes: `label:has(input[type='checkbox'])` (visible labels, hidden inputs)
- Continue: `button#form-mixin--submit-button` (text: "Explore options")

Everything past the lookup submit is unverified against the Nov 2026 layout.
Reaching it requires an actual upcoming reservation.

### Important Limitation: Companion Pass Linked Reservations

The `change` command DOES NOT WORK on Companion Pass-linked reservations. SW shows a banner: "Companion itinerary linked. To change it, cancel the companion's flight first."

For CP-linked reservations (or any monitoring scenario where you don't want to log in), use the `monitor` subcommand instead. It uses the public fare-search flow and matches your booked flight number against current results. No login needed.

### Verification Status (Nov 5, 2026)

| Stage | Status |
|---|---|
| Login | VERIFIED live |
| `--list` trip discovery | VERIFIED live (account had zero upcoming trips) |
| Change lookup form fill + submit | VERIFIED live |
| Leg selection ("Explore options") | UNVERIFIED |
| Change-results fare-diff parsing | Synthetic fixtures only, no live page |

The change-results stages could not be exercised because the account had no
upcoming reservations to look up. They need a real, non-CP-linked booking.

## Fare Drop Monitor (monitor.py)

Compare current SW fares against what you paid for booked flights. Reports any specific booked flight where the current price has dropped below the baseline (= reclaimable travel credit when you rebook).

**No login needed.** Uses the public search-fares flow and matches by exact flight number. Works on CP-linked reservations where the change-flight flow is blocked.

### Config File

Provide a JSON array of trips:

```json
[
  {
    "name": "Trip name (display only)",
    "confirmation": "ABC123",
    "passenger": "Jane (free-text label, display only)",
    "outbound": {
      "origin": "SJC",
      "dest": "SAN",
      "date": "2026-04-30",
      "flight_number": "4107",
      "baseline_pts": 13000
    },
    "return": {
      "origin": "SAN",
      "dest": "SJC",
      "date": "2026-05-03",
      "flight_number": "4119",
      "baseline_pts": 17500
    }
  }
]
```

The `flight_number` MUST match exactly how SW displays it in search results. For multi-segment flights it includes spaces, e.g. `"3657 / 4630"`. The `return` leg can be omitted for one-way trips.

### Docker Usage

```bash
# Check all trips in the config
docker run --rm -v /path/to/trips.json:/app/trips.json:ro \
  ghcr.io/borski/sw-fares monitor --config /app/trips.json

# Check just one trip by confirmation number
docker run --rm -v /path/to/trips.json:/app/trips.json:ro \
  ghcr.io/borski/sw-fares monitor --config /app/trips.json --only ABC123

# JSON output
docker run --rm -v /path/to/trips.json:/app/trips.json:ro \
  ghcr.io/borski/sw-fares monitor --config /app/trips.json --json
```

### Local Usage (opens Chrome window briefly)

```bash
python3 scripts/monitor.py --config /path/to/trips.json
```

### How It Works

1. For each leg of each trip in the config:
   - Navigate to SW homepage (resets SPA state between legs)
   - Search the route + date in points fareType
   - Validate the results URL contains the requested origin and dest (rejects stale renders)
   - Find the SPECIFIC booked flight number in the results
   - Read its current Basic fare in points
   - Compare against `baseline_pts` from config
2. Report savings (positive) or upcharge (negative) per leg, plus a trip-level total

### After a Rebook

If you rebook a leg to capture savings, update the `baseline_pts` for that leg in the config to the new (lower) paid amount. Otherwise the next monitor run will keep flagging the same opportunity falsely.

### Why It's Better Than the Change Flow

| | check_change | monitor |
|--|---|----|
| Login required | Yes | No |
| Works on CP-linked reservations | No | Yes |
| Shows alternatives at all times | Yes | No (only the booked flight) |
| Brittle SW DOM dependencies | High (form clicks) | Low (URL params + text parse) |
| Output detail | Full fare-class diffs for every alternative | Basic-fare diff for your exact booked flight |

`monitor` is the right tool for routine baseline tracking. `check_change` is useful when you want to see ALL alternatives across all fare classes, but only on non-CP reservations.
