# Model design

The pipeline's stage 3 (`pipeline/03_build_model.py`) turns the clean tables into a star schema in
`data/model/`. Stage 4 (`pipeline/04_validate.py`) proves it is correct. The model has three fact
tables that share two conformed dimensions, which makes it a fact constellation.

## Star schema diagram

![Star schema](docs/star_schema.png)

_Source: `docs/star_schema.dot`. To re-render: `dot -Tpng docs/star_schema.dot -o docs/star_schema.png`.
Row counts are from the latest build._

## Bus matrix

Each row is a business process (fact table) and each column is a dimension. ✓ means the fact
table carries that dimension's key.

| Business process (fact table) | Source | dim_date | dim_zip | dim_listing | dim_host | dim_room_type | dim_license_status |
|---|---|---|---|---|---|---|---|
| Listing supply and price (`fact_listing_snapshot`) | Inside Airbnb listings | ✓ snapshot | ✓ | ✓ | ✓ | ✓ | ✓ |
| Future booking calendar (`fact_calendar_night`) | Inside Airbnb calendar | ✓ night, snapshot | ✓ | ✓ | ✓ | ✓ | ✓ |
| Long-term rent and home value (`fact_zip_month_housing`) | Zillow ZORI and ZHVI | ✓ month | ✓ | | | | |
| _ZIP housing stock (attributes of `dim_zip`)_ | _Census ACS_ | | _✓_ | | | | |

`dim_zip` is the conformed dimension the specification requires, and it joins all three
publishers:

- Inside Airbnb listings are placed in a ZIP by the spatial join in `02_clean.py` (DQ12).
- Zillow publishes by ZIP.
- Census ACS publishes by ZCTA. In DC, ZCTA codes are the same as ZIP codes (DQ19).

`dim_zip` holds the union of the three ZIP lists, 27 ZIPs plus the Unknown row. Flags show which
sources cover each ZIP:

- 22 ZIPs are in all three sources.
- 20045, 20052 and 20059 (universities and federal land) have listings and Census data but no
  Zillow data.
- 20057 and 20064 are in Census only.

`dim_date` is conformed as well: the same table serves Zillow months, scrape dates and calendar nights.

**Drill-across.** For any ZIP, the dashboard can put Airbnb measures (price, occupancy, listing
counts), Zillow measures (rent, home value) and Census measures (housing units) side by side. Each
fact table is summarized to the ZIP level on its own, and the results are joined on `zip_key`.
`kpi.kpis.zip_scorecard()` does exactly this.

## Grain of each fact table

| Fact table | Grain | Rows |
|---|---|---|
| `fact_listing_snapshot` | One row records one Airbnb listing as it appeared in one Inside Airbnb quarterly scrape (2025-12-25, 2026-03-27, 2026-06-24 or 2026-09-19). | 23,625 |
| `fact_calendar_night` | One row records whether one Airbnb listing was available to book on one future night, as published in the 2026-09-19 scrape (nights 2026-09-19 to 2027-09-19). | 2,520,690 |
| `fact_zip_month_housing` | One row records Zillow's typical monthly rent (ZORI) and typical home value (ZHVI) for one DC ZIP code in one month. | 6,892 |

The validation script checks that no grain is repeated (no duplicate `listing_key` ×
`snapshot_date_key`, `listing_key` × `night_date_key`, or `zip_key` × `month_date_key`).

## Dimensions and keys

Surrogate keys are integers assigned in Python (`add_surrogate_key()` in `03_build_model.py`):
1…n in natural-key order. **Every dimension has an Unknown member with key −1.** Any fact row whose
natural key is not found is assigned −1 and kept, never dropped. In the current build no fact row
needed it.

| Dimension | Surrogate key | Natural key | Rows (incl. Unknown) | Main attributes | Notes |
|---|---|---|---|---|---|
| `dim_date` | `date_key` | `date` | 10,228 | year, quarter, month, month_name, day_of_week, day_name, is_weekend | Smart key YYYYMMDD (e.g. 20260919); one row per day, 2000-01-01 to 2027-12-31 |
| `dim_zip` | `zip_key` | `zip` | 28 | in_airbnb, in_zillow, in_census, housing_units, occupied_units, renter_occupied_units, renter_share, median_gross_rent, median_household_income, has_housing | **Conformed** across all three publishers |
| `dim_listing` | `listing_key` | `listing_id` | 8,663 | neighbourhood, property_type, accommodates, bedrooms, bedroom_group, beds, lat/lon, first_seen, last_seen, snapshots_seen, in_latest_snapshot | Type 1: latest known attributes |
| `dim_host` | `host_key` | `host_id` | 3,908 | host_type (single / multi-listing), is_superhost, host_listings_count | Type 1: latest known attributes |
| `dim_room_type` | `room_type_key` | `room_type` | 5 | is_entire_home | Entire home/apt, Hotel room, Private room, Shared room |
| `dim_license_status` | `license_status_key` | `license_status` | 5 | is_licensed | Exempt, Licensed, None, Other / malformed (from DQ08) |

**Why type 1 for listings and hosts.** An investor screens the market as it is now, so a listing's
and host's descriptive attributes show their latest values. Attributes that change between scrapes
and matter for the KPIs (ZIP, room type, license status, STR status, price) are stored on the fact
row. Each scrape therefore keeps the values it actually published.

## How nightly price and revenue are estimated (M2 feedback, priority 2)

The 11,403 blank prices in DQ06 are not spread evenly across the data:

| Scrape | Listings | Actual price | Blank price |
|---|---|---|---|
| 2025-12-25 | 6,459 | 0 | 6,459 |
| 2026-03-27 | 3,315 | 0 | 3,315 |
| 2026-06-24 | 6,945 | 6,221 | 724 |
| 2026-09-19 | 6,906 | 5,981 | 925 |

Inside Airbnb did not publish a price, or its own revenue estimate, for the two older scrapes. Our
decisions, logged with counts in `data/model/model_build_log.md` (MD01–MD03), are:

1. **Price and revenue KPIs use only the two priced scrapes.** The older scrapes feed listing counts
   and saturation trends, and none of their prices is imputed (`price_source = 'not published'`,
   9,774 rows).
2. **Blank prices in the priced scrapes are imputed (1,649 rows).** Each one takes the median actual
   price of similar listings in the same scrape, using the most specific peer group that has at
   least 5 priced listings:
   - ZIP + room type + bedrooms: 1,583
   - ZIP + room type: 62
   - room type: 4

   Every row keeps `price_actual` (blank) and `price_used` (imputed), with `price_source =
   'imputed'`, so any KPI can be shown with or without imputed prices.
3. **Price coverage by ZIP is published** in `data/model/price_coverage_by_zip.csv` for the dashboard.
   Most ZIPs have 81–94% actual prices. The lowest is 20004 at 57%.
4. **STR revenue under DC's 90-night cap** is calculated in two ways:
   - **Potential:** the typical (median) nightly price × 90 nights.
   - **Achieved:** each listing's price × min(90, nights booked in the last 12 months), where the
     booked-nights figure is Inside Airbnb's `estimated_occupancy_l365d`.

   Long-term rent is the ZIP's latest ZORI × 12.

Limitations, also stated in the memo:

- Nightly prices are listed prices, not prices actually paid.
- `estimated_occupancy_l365d` is Inside Airbnb's estimate based on reviews.
- A calendar night marked unavailable may be booked or blocked by the host.

## Additivity of every measure

| Table | Measure | Additivity | Why |
|---|---|---|---|
| fact_listing_snapshot | `listing_count` | **Semi-additive** | Sums across ZIPs, room types and hosts, but not across scrape dates (the same listing appears in several scrapes). `kpis.active_listings()` refuses mixed dates |
| fact_listing_snapshot | `price_used`, `price_actual` | **Non-additive** | A price is a rate per night. Use median or average, never a sum |
| fact_listing_snapshot | `est_booked_nights_l365d` | Additive (within one scrape) | Nights add up across listings. Each scrape restates the trailing 12 months, so don't sum across scrapes |
| fact_listing_snapshot | `str_nights_capped` | Additive (within one scrape) | Same reason |
| fact_listing_snapshot | `str_revenue_capped` | Additive (within one scrape) | Dollars add up across listings |
| fact_listing_snapshot | `ia_est_revenue_l365d` | Additive (within one scrape) | Dollars add up across listings |
| fact_listing_snapshot | `availability_30`, `availability_365` | Semi-additive | A balance of open nights at the scrape date. Not summed across scrapes |
| fact_listing_snapshot | `minimum_nights`, `review_scores_rating`, `host_listings_count` | **Non-additive** | Attributes or averages. Use them to filter or average, never to sum |
| fact_calendar_night | `night_count`, `nights_available`, `nights_unavailable` | **Additive** | Each row is one listing-night, so counts add across listings, ZIPs and nights |
| fact_zip_month_housing | `zori_monthly_rent`, `zhvi_home_value` | **Non-additive** | Index levels (typical values). Read one month; never sum ZIPs or months |
| Derived KPIs | occupancy, shares, per-1,000 rates, yields, break-even rate | **Non-additive** | Always computed as sum(numerator) ÷ sum(denominator). See `kpi_dictionary.md` |

## Validation results

`python pipeline/04_validate.py` runs **74 checks, and all 74 pass.** Every check, with its expected
and actual values, is listed in [`data/model/validation_results.md`](data/model/validation_results.md),
which the script rewrites on every run.

| Group | Checks | Passed | What is checked |
|---|---|---|---|
| 1 Primary keys | 21 | 21 | Every surrogate and natural key unique; exactly one Unknown row per dimension; no fact grain repeated |
| 2 Foreign keys | 30 | 30 | Every key in every fact exists in its dimension (zero orphans) and none is null |
| 3 Reconciliation to raw | 17 | 17 | Row counts and sums match the raw files (below) |
| 4 Model rules | 6 | 6 | Each night is available or unavailable; priced scrapes have a price; no price invented for unpriced scrapes; actual prices unchanged; 90-night cap respected |

Key reconciliations against the raw files:

| Fact | Raw source | Raw | Model |
|---|---|---|---|
| fact_listing_snapshot rows | 4 raw listings files | 23,625 | 23,625 |
| Sum of actual nightly prices | Raw `price` text, $10–$10,000 (DQ07) | $3,605,634.76 | $3,605,634.76 |
| Sum of Inside Airbnb estimated revenue | Raw `estimated_revenue_l365d` | $261,711,002 | $261,711,002 |
| fact_calendar_night rows | `manifest.csv` (raw calendar) | 2,520,690 | 2,520,690 |
| Available nights | Clean calendar (raw file is gitignored; checked against raw when present) | 1,619,020 | 1,619,020 |
| ZORI cells / sum | Raw Zillow DC rows (`data/raw/samples/`) | 2,215 / 4,787,525.28 | 2,215 / 4,787,525.28 |
| ZHVI cells / sum | Raw Zillow DC rows | 6,892 / 3,278,203,984.83 | 6,892 / 3,278,203,984.83 |
| Housing units | Raw ACS API response (`B25001_001E`, DC) | 360,959 | 360,959 |

We tested the validation script itself by planting a duplicate row and a ZIP key that doesn't exist
in a copy of the fact table. The script reported 4 failures. We then restored the original table
(see `ai_log.md`).
