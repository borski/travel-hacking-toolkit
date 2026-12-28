---
name: ignav
description: REST flight search via ignav.com. Cash fares by market, award flights by loyalty program, and booking links. Include in every flight search alongside Duffel and other sources.
category: flights
summary: REST cash fares by market and award prices by program.
api_key: Ignav (1,000 free)
---

# Flight Search via Ignav API

Use the REST API at `https://ignav.com` to compare cash and award itineraries. Fetch booking links separately after the traveler picks a flight. An API key is required. The first 1,000 successful requests per account are free, then [usage pricing](https://ignav.com/pricing) applies.

## Setup

Sign up at https://ignav.com/signup and verify your email to get an API key.

Set `IGNAV_API_KEY` in your environment or `.env` file.

## Workflow

1. Parse the user's request (origin, destination, dates, trip type, passengers, cabin)
2. Look up airport codes if user gave city names
3. Search cash fares or award flights (one-way or round-trip)
4. Present results in markdown table
5. Get booking links if user wants to book

## Endpoints

### Search Airports

```bash
curl -s "https://ignav.com/api/airports?q=Barcelona&limit=5" \
  -H "X-Api-Key: $IGNAV_API_KEY"
```

Use future travel dates in place of the date placeholders.

### One-Way Flights

```bash
curl -s -X POST "https://ignav.com/api/fares/one-way" \
  -H "X-Api-Key: $IGNAV_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "origin": "SFO",
    "destination": "JFK",
    "departure_date": "DEPARTURE_YYYY-MM-DD",
    "adults": 1,
    "cabin_class": "economy"
  }'
```

### Round-Trip Flights

```bash
curl -s -X POST "https://ignav.com/api/fares/round-trip" \
  -H "X-Api-Key: $IGNAV_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "origin": "SFO",
    "destination": "JFK",
    "departure_date": "DEPARTURE_YYYY-MM-DD",
    "return_date": "RETURN_YYYY-MM-DD",
    "adults": 1,
    "cabin_class": "economy"
  }'
```

### Award Flights

For Southwest Rapid Rewards, use economy on Southwest-operated flights without lap infants. For other programs, see the [program codes](https://ignav.com/docs/awards#awards-programs).

```bash
curl -s -X POST "https://ignav.com/api/awards/one-way" \
  -H "X-Api-Key: $IGNAV_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "origin": "SJC",
    "destination": "DEN",
    "departure_date": "DEPARTURE_YYYY-MM-DD",
    "programs": ["southwest"]
  }'
```

For a round trip, use `/api/awards/round-trip` and add `return_date`. Omit the cash filters `market` and `max_price`.

For each itinerary, show `award.program_name`, `award.points` and `award.taxes` (amount and currency) for the whole party. Check `award.status` and `award.taxes.status` separately. Flag unverified values. Compare cash for the same flights, travelers and cabin.

### Booking Links

Use the selected itinerary’s `ignav_id` with the same account. Show one link per group in `booking_options`. Each group needs a separate purchase. For an award, change the path below to `/api/awards/booking-links`. The traveler signs in and redeems with the airline.

```bash
curl -s -X POST "https://ignav.com/api/fares/booking-links" \
  -H "X-Api-Key: $IGNAV_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"ignav_id": "the_itinerary_id"}'
```

## Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| `adults` | int | Number of adults (default: 1) |
| `children` | int | Number of children (default: 0) |
| `cabin_class` | string | `economy`, `premium_economy`, `business`, `first` |
| `max_stops` | int | 0 (nonstop), 1, or 2 |
| `max_price` | int | Maximum price filter |
| `departure_time_range` | object | `{"earliest_hour": 8, "latest_hour": 20}` |
| `airlines_include` | array | Only these airline codes |
| `airlines_exclude` | array | Exclude these airline codes |
| `market` | string | Country code for pricing (default: "US"). Different markets return different prices. |

## Response Structure

Read the `itineraries` array. For cash fares, use these fields.

- `price`: `{"amount": 299, "currency": "USD", "status": "verified"}`
- `outbound`: carrier, duration_minutes, segments array
- `inbound`: same (omitted for one-way)
- `cabin_class`: the cabin class
- `bags`: reported allowances, when available. Missing counts are unknown.
- `ignav_id`: unique ID for booking links

Each segment: `marketing_carrier_code`, `flight_number`, `departure_airport`, `departure_time_local`, `arrival_airport`, `arrival_time_local`, `duration_minutes`, `aircraft`.

## Output Format

**Always use markdown tables.**

| # | Airline | Stops | Duration | Depart | Arrive | Price | Bags |
|---|---------|-------|----------|--------|--------|-------|------|
| 1 | Vueling | Nonstop | 2h 15m | 8:30 AM | 10:45 AM | EUR 125 | 1 carry-on |
| 2 | Ryanair | Nonstop | 2h 20m | 6:15 AM | 8:35 AM | EUR 89 | 1 carry-on |

After the table, highlight cheapest, fastest, and best value. Call out tradeoffs. Offer booking links.

## Notes

- Dates are required for all searches
- Default to round-trip and economy if not specified
- Use airport search endpoint for city name lookups
- **Market affects cash prices.** Same route can cost significantly less from a different market. Try departure country first, then destination country.
- Southwest cash fares may also appear. Use `airlines_include: ["WN"]` to limit a cash search to Southwest. Keep checking the southwest skill for coverage.
