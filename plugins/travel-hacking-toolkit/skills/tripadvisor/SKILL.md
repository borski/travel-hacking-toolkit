---
name: tripadvisor
description: Tripadvisor Terra API for hotel ratings, restaurant search, attraction reviews, rankings, photos, and nearby locations. Use when evaluating hotels or researching destinations. 1K complimentary calls, then pay-as-you-go.
category: destinations
summary: Hotel ratings, restaurant search, attraction reviews, nearby search via Terra API.
api_key: TripAdvisor
license: MIT
compatibility: opencode
metadata:
  type: integration
  platform: any
---

# Tripadvisor Terra API

Search and retrieve hotel, restaurant, and attraction data from Tripadvisor's Terra Partner API (the replacement for the legacy Content API, which was sunset on August 31, 2026). Returns ratings, rankings, subratings, reviews, photos, attributes, awards, opening hours, and hotel chain/brand info.

**Base URL:** `https://terra.tripadvisor.com/api`

**Versioning:** Pass `version=1` on every request to pin the v1 contract (omitting `version` uses the latest version).

**Pricing & quotas (Discover package):** 1,000 complimentary calls for initial testing and evaluation, then pay-as-you-go usage pricing. Sustained rate is 10 QPS with a 10,000 calls per rolling 24-hour window quota.

**Search & nearby rate limit:** `GET /locations/search`, `GET /locations/nearby`, `GET /catalog/locations/search`, and `GET /catalog/locations/nearby` share a separate rate-limit bucket on every package: **1 request per second sustained (burst 5)**. Space search calls out rather than firing them in a tight parallel burst.

**Catalog vs. Location search:** Location search/nearby (`/locations/search`, `/locations/nearby`) returns full `Location` objects restricted to your account's allowlist. Catalog search/nearby (`/catalog/locations/search`, `/catalog/locations/nearby`) searches the full Tripadvisor catalog with abbreviated fields (`id`, `names`, `addresses`, `coordinates`, `overall_rating`, `urls`). If `/locations/search` returns an empty `data` array, check `/catalog/locations/search` to distinguish "not in Tripadvisor" from "not on your allowlist."

## Authentication

Pass your Terra API key in the `X-API-Key` HTTP header on every request (legacy Content API keys and `?key=` query parameters do not work on Terra).

Sign up for Terra Discover and generate a key at https://www.tripadvisor.com/developers (docs: https://docs.terra.tripadvisor.com).

Set `TRIPADVISOR_API_KEY` in your `.env` file or shell rc:

```bash
# In .env (gitignored)
TRIPADVISOR_API_KEY=your_terra_api_key_here
```

Check that it's loaded before calling:

```bash
[ -n "${TRIPADVISOR_API_KEY:-}" ] && echo set || echo unset
```

### Error signatures

| HTTP Status | Field & Message | Meaning / Fix |
|---|---|---|
| `401 Unauthorized` | `detail`: `API key is not provided` | Missing `X-API-Key` header or `TRIPADVISOR_API_KEY` is unset |
| `401 Unauthorized` | `detail`: `API key has not been found` | Invalid key, or still using a legacy Content API key (create a new Terra key at tripadvisor.com/developers) |
| `401 Unauthorized` | `detail`: `API key is not enabled` | Key disabled or Terra account inactive |
| `403 Forbidden` | `message`: `API Key does not have access to endpoint` | Endpoint isn't enabled on your Terra package/add-ons (check Terra Dashboard) |
| `429 Too Many Requests` | Rate limit or rolling 24h quota exceeded | Back off with jitter (especially on search/nearby's 1 QPS limit). Never tight-loop retry. |

## Endpoints

### 1. Search Locations

Find locations by name or address. Returns full `Location` objects plus `matched_value` in a paged `data` array (`pagination` has 1-based `page`, `size`, `total_elements`, `total_pages`).

```bash
curl -s -G "https://terra.tripadvisor.com/api/locations/search" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY" \
  --data-urlencode "version=1" \
  --data-urlencode "query=NOFO Hotel" \
  --data-urlencode "geo_name=Stockholm" \
  --data-urlencode "category=HOTEL" \
  --data-urlencode "locale=en_US"
```

**Parameters:**

| Param | Required | Description |
|-------|----------|-------------|
| `version` | Recommended | API contract version (`1`) |
| `query` | Yes | Text search query (1 to 500 characters) |
| `search_type` | No | `NAME` (default), `ADDRESS`, or `COMBINED` |
| `category` | No | `HOTEL`, `RESTAURANT`, or `ATTRACTION` (uppercase enum) |
| `geo_name` | No | City, town, or country name to narrow results |
| `country_code` | No | Uppercase ISO 3166-1 alpha-2 code (e.g. `US`, `SE`, `FR`; lowercase returns `400`) |
| `postal_code` | No | Postal/zip code (takes precedence over `geo_name` if both supplied) |
| `min_rating` | No | Minimum bubble rating (`1.0` to `5.0`; excludes unrated locations) |
| `locale` | No | Preferred locale(s) in priority order, e.g. `en_US` |
| `page` | No | 1-based page index |
| `size` | No | Page size (default `20`) |

*(To search the global catalog without allowlist filtering, swap the path to `/catalog/locations/search`.)*

### 2. Location Details (Single)

Retrieve the full `Location` object by ID. Returns the Location object directly (not wrapped in a `data` array). Empty fields are omitted rather than `null`.

```bash
curl -s "https://terra.tripadvisor.com/api/locations/{id}?version=1&locale=en_US" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY"
```

**Parameters:**

| Param | Required | Description |
|-------|----------|-------------|
| `id` | Yes (path) | Tripadvisor Location ID (integer) |
| `version` | Recommended | API contract version (`1`) |
| `locale` | No | Preferred locale(s) in priority order, e.g. `en_US` |

**Response includes:**

- `id`, `geo`, `geo_id`, `names`, `descriptions`, `addresses`, `coordinates` (`lat`, `lon`), `phone_numbers`, `official_email`, `urls`, `status` (`OPEN`, `CLOSED`, `TEMPORARILY_CLOSED`)
- `traveler_ratings.overall`: `rating`, `count`, `icon_url`
- `traveler_ratings.subratings[]`: `type`, `type_name`, `rating`, `count`
- `traveler_ratings.breakdowns[]`: star distribution (`rating`, `rating_name`, `count`)
- `rankings[]`: `rank`, `total`, `display_text`, `category`, `geo`
- `awards[]`: `type` (`Travelers' Choice`, `Certificate of Excellence`), `name`, `year`, `category`, `geo`
- `accommodation` (hotels only): `brand`, `chain`, `star_rating`, `room_count`, `prices`
- `price_level` (restaurants only): `Cheap Eats`, `Mid Range`, `Fine Dining`
- `recommended_visit_length` (attractions only): `0` unknown, `1` <1h, `2` 1-2h, `3` 2-3h, `4` 3h+
- `attributes[]`, `categories[]`, `neighborhoods[]`, `opening_hours`, `photos` (aggregate photo info)

### 3. Multiple Locations Details (Batch)

Fetch multiple locations in one round trip. Pass comma-separated IDs in the singular `id` query parameter (`ids` is invalid). Returns `{"data": [...]}`. Missing or unlicensed IDs are omitted rather than failing the request.

**Billing note:** Billed per Location returned in `data` (omitted IDs are not billed).

```bash
curl -s "https://terra.tripadvisor.com/api/locations?version=1&id=187147,188151,190420&locale=en_US" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY"
```

### 4. Location Reviews

Retrieve a page of recent traveler reviews for a Location.

**Pool note:** Terra draws from a contract-defined pool of recent reviews; filters narrow that pool rather than searching all historical reviews.

```bash
curl -s "https://terra.tripadvisor.com/api/locations/{id}/reviews?version=1&language=en&sort_by=MOST_RECENT&size=10" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY"
```

**Parameters:**

| Param | Required | Description |
|-------|----------|-------------|
| `id` | Yes (path) | Tripadvisor Location ID |
| `version` | Recommended | API contract version (`1`) |
| `language` | No | UGC language code (e.g. `en`, `fr`) |
| `rating_min` | No | Minimum overall review rating (`1` to `5`) |
| `trip_type` | No | `BUSINESS`, `COUPLES`, `FAMILY`, `FRIENDS`, `SOLO`, or `NONE` |
| `sort_by` | No | `MOST_RECENT` (default) or `HIGHEST_RATED` |
| `published_after_ts` | No | Only reviews published on/after this timestamp |
| `published_after_review_id` | No | Cursor for keyset pagination |
| `page` | No | 1-based page index |
| `size` | No | Page size |

**Review fields:** `id`, `title`, `text`, `rating`, `subratings`, `trip_type`, `travel_date`, `publish_ts`, `url`, `user`, `photos`, `owner_response`.

### 5. Location Photos

Retrieve high-resolution photos for a Location, most recent first.

**Size note:** `size` defaults to `100` (higher than other paged endpoints). Pass `size=5` or `size=10` unless you actually need more. Filter `source.name` client-side (`Management` vs `Traveler`) when picking lead images.

```bash
curl -s "https://terra.tripadvisor.com/api/locations/{id}/photos?version=1&locale=en_US&size=10" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY"
```

**Photo fields:** `id`, `location_id`, `caption`, `publish_ts`, `source.name` (`Traveler` or `Management`), `photo.original_size_url`, `photo.original_width`, `photo.original_height`.

### 6. Search Nearby Locations

Find locations near a point, near another Location, or inside a bounding box (three mutually exclusive strategies). Each result includes full `Location` details plus `distance_kilometers`, `distance_miles`, and `bearing` (degrees).

```bash
# Radius around coordinates (max 8 KM or 5 MI)
curl -s "https://terra.tripadvisor.com/api/locations/nearby?version=1&lat=59.3127&lon=18.0716&radius=2&unit=KM&category=HOTEL&sort=rating,desc&size=10" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY"

# Radius around an existing Location ID
curl -s "https://terra.tripadvisor.com/api/locations/nearby?version=1&location_id=237656&radius=1&unit=KM&category=RESTAURANT&min_rating=4&sort=distance,asc" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY"
```

**Parameters:**

| Param | Required | Description |
|-------|----------|-------------|
| `version` | Recommended | API contract version (`1`) |
| `lat`, `lon` | Strategy 1 | Center coordinates for radius search |
| `location_id` | Strategy 2 | Reference Location ID for radius search |
| `radius` | With 1 or 2 | Search radius (> 0; max `8` for `KM`, max `5` for `MI`) |
| `unit` | No | `MI` (default) or `KM` |
| `sw_lat`, `sw_lon`, `ne_lat`, `ne_lon` | Strategy 3 | All 4 corners required for bounding-box search |
| `category` | No | `HOTEL`, `RESTAURANT`, or `ATTRACTION` |
| `min_rating` | No | Minimum bubble rating (`1.0` to `5.0`) |
| `include_photo` | No | `true` to include one representative photo per result (default `false`) |
| `sort` | No | `property,(asc\|desc)`, e.g. `rating,desc` (default) or `distance,asc` |
| `locale` | No | Preferred locale(s), e.g. `en_US` |
| `page`, `size` | No | 1-based page index and page size (default `20`) |

*(Use `/catalog/locations/nearby` for global catalog discovery outside your allowlist.)*

## Common Workflows

### Hotel Research (most common)

Because `/locations/search` already returns full `Location` records on Terra, a single search call often gives you rating, review count, rankings, subratings, awards, and chain/brand without needing a second details call.

```bash
# 1. Search for hotel (returns full Location details on Terra)
curl -s -G "https://terra.tripadvisor.com/api/locations/search" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY" \
  --data-urlencode "version=1" \
  --data-urlencode "query=Amerikalinjen" \
  --data-urlencode "geo_name=Oslo" \
  --data-urlencode "category=HOTEL" \
  --data-urlencode "size=5" | python3 -m json.tool

# 2. Fetch full details by ID (if you already have location IDs, or batch with ?id=1,2,3)
curl -s "https://terra.tripadvisor.com/api/locations/1234567?version=1&locale=en_US" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY" | python3 -m json.tool

# 3. Get recent reviews (optional, costs 1 call)
curl -s "https://terra.tripadvisor.com/api/locations/1234567/reviews?version=1&language=en&size=5" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY" | python3 -m json.tool

# 4. Get photos (optional, costs 1 call; set size low since default is 100)
curl -s "https://terra.tripadvisor.com/api/locations/1234567/photos?version=1&size=5" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY" | python3 -m json.tool
```

### Find Restaurants Near a Hotel

```bash
# Pass the hotel's location_id directly (no need to copy coordinates)
curl -s "https://terra.tripadvisor.com/api/locations/nearby?version=1&location_id=237656&radius=1&unit=KM&category=RESTAURANT&min_rating=4&sort=rating,desc&size=10" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY"
```

### Destination Research

```bash
# Search attractions in a city
curl -s -G "https://terra.tripadvisor.com/api/locations/search" \
  -H "X-API-Key: $TRIPADVISOR_API_KEY" \
  --data-urlencode "version=1" \
  --data-urlencode "query=museums" \
  --data-urlencode "geo_name=Stockholm" \
  --data-urlencode "category=ATTRACTION" \
  --data-urlencode "size=10"
```

## When to Use

- Evaluating hotels (ratings, rankings, subratings, review sentiment)
- Comparing restaurants near a hotel or in a neighborhood
- Finding attractions and things to do near a destination
- Getting Tripadvisor ranking data ("#1 of 168 hotels in Stockholm")
- Checking attributes, star breakdowns, and award status
- Verifying hotel chain/brand affiliation (`accommodation.brand`, `accommodation.chain`) and neighborhoods

## When NOT to Use

- **Pricing or availability.** Terra Partner API has no live booking rates. Use `serpapi`, `liteapi`, `chase-travel`, `amex-travel`, or `rapidapi` for prices.
- **Booking.** Read-only content data.
- **Bulk scraping.** Watch call volume after the 1,000 complimentary calls (usage-based billing on Discover, and 1 QPS on search/nearby).

## Key Data Points for Hotel Comparison

When comparing hotels, extract and present:

| Field | Path | Example |
|-------|------|---------|
| Location ID | `id` | `237656` |
| Rating | `traveler_ratings.overall.rating` | `4.6` |
| Review count | `traveler_ratings.overall.count` | `845` |
| Ranking | `rankings[0].display_text` | `"#10 of 168 hotels in Stockholm"` |
| Subratings | `traveler_ratings.subratings[]` (`type_name`, `rating`) | `Location: 4.7`, `Cleanliness: 4.8` |
| Star breakdown | `traveler_ratings.breakdowns[]` | 5-star vs 1-star counts |
| Awards | `awards[]` (`type`, `year`) | `Travelers' Choice 2025` |
| Chain / Brand | `accommodation.chain`, `accommodation.brand` | `Worldhotels` |
| Star rating | `accommodation.star_rating` | `4.0` |
| Status | `status` | `OPEN` |

## Integration with Other Skills

- **`compare-hotels`**: Cross-reference pricing from SerpAPI/Trivago/LiteAPI/Chase Edit/Amex FHR with Tripadvisor ratings, rankings, and recent reviews.
- **`atlas-obscura`**: Pair Tripadvisor top attractions with Atlas Obscura hidden gems for balanced destination recs.
- **`trip-planner`**: Pull Tripadvisor quality data for top hotel finalists before booking.
