# Hand calculations for the KPI tests

The sample star schema is built in `tests/conftest.py`. Every expected value in `tests/test_kpis.py`
was worked out by hand from the tables below **before** the test was run. Run all tests with `pytest`
from the repository folder.

## Sample data

**ZIPs:** 20001 has 2,000 housing units; 20002 has 4,000.

**Latest scrape (2026-09-19): 6 listings**

| Listing | ZIP | Room type | STR? | License | Host | Price used | Price source | Booked nights (12 mo) | min(90, booked) | Price × capped nights |
|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 20001 | Entire home | Yes | Licensed | h1 (multi) | 200 | actual | 120 | 90 | 18,000 |
| L2 | 20001 | Entire home | Yes | Licensed | h1 (multi) | 300 | actual | 60 | 60 | 18,000 |
| L3 | 20001 | Private room | Yes | None | h2 | 100 | imputed | 30 | 30 | 3,000 |
| L4 | 20002 | Entire home | Yes | Exempt | h3 | 150 | actual | 90 | 90 | 13,500 |
| L5 | 20002 | Entire home | No (min. 60 nights) | Licensed | h1 (multi) | 400 | actual | 200 | 90 | 36,000 |
| L6 | 20002 | Entire home | Unknown | None | h3 | 250 | imputed | 0 | 0 | 0 |

**Earlier scrape (2025-12-25):** L1–L5 only, no prices published.

**Calendar:** L1 has 10 nights (January 5 of 5 unavailable, February 4 of 5); L4 has 2 January
nights, both available.

**Zillow:** 20001 rent $2,000 → $2,500 and value $400,000 → $500,000 (Oct 2025 → Oct 2026);
20002 rent $2,000 → $2,200 and value $300,000 → $330,000.

## Expected values

| KPI | Hand calculation | Expected | Test |
|---|---|---|---|
| Active listings | 6 rows in the latest scrape | 6 | `test_active_listings` |
| Active listings, both scrapes | Must refuse: 6 + 5 = 11 counts L1–L5 twice | error | `test_active_listings_refuses_to_add_up_snapshots` |
| STR share | L1–L4 are STRs; L6 (unknown) stays in the denominator: 4 / 6 | 0.667 | `test_str_share_keeps_unknown_in_denominator` |
| Listings per 1,000 units | 3 / 2,000 × 1,000 | 1.5 | `test_listings_per_1000_units` |
| Listing growth | (6 − 5) / 5 | 20% | `test_listing_growth` |
| Median nightly price | 100, 150, 200, 250, 300, 400 → (200 + 250) / 2 | 225 | `test_median_nightly_price` |
| Average daily rate | 1,400 / 6 | 233.33 | `test_average_daily_rate` |
| Imputed-price share | L3, L6: 2 / 6 | 0.333 | `test_imputed_price_share` |
| Year of rent (20001) | 2,500 × 12 | 30,000 | `test_ltr_annual_rent_and_break_even` |
| Break-even nightly rate | 30,000 / 90 | 333.33 | `test_ltr_annual_rent_and_break_even` |
| STR revenue at the cap | 250 × 90 | 22,500 | `test_str_revenue_and_gap` |
| STR minus LTR | 22,500 − 30,000 | −7,500 | `test_str_revenue_and_gap` |
| Gross yield, LTR / STR | 30,000 / 500,000; 22,500 / 500,000 | 6.0% / 4.5% | `test_gross_yield` |
| Achieved STR revenue | (18,000 + 18,000 + 3,000 + 13,500 + 36,000 + 0) / 6 = 88,500 / 6 | 14,750 | `test_achieved_str_revenue` |
| Share reaching the 90-night cap | L1, L4, L5: 3 / 6 | 0.5 | `test_share_reaching_cap` |
| Rent change | (2,500 − 2,000) / 2,000 | 25% | `test_rent_change` |
| Licensed share | L1, L2, L5: 3 / 6 | 0.5 | `test_licensed_share` |
| Multi-listing-host share | L1, L2, L5: 3 / 6 | 0.5 | `test_multi_listing_host_share` |
| Nights unavailable | 5 + 4 + 0; by ZIP 9 + 0 adds up to the total | 9 | `test_nights_unavailable_is_additive` |
| Calendar occupancy | 9 / 12 summed nights | 75% | `test_calendar_occupancy` |
| **Trap: averaging rates** | L1 9/10 = 90%, L4 0/2 = 0%; mean of rates = 45% ≠ 75% | 45% is wrong | `test_averaging_rates_is_the_trap` |
| Occupancy by month | Jan (5 + 0) / (5 + 2); Feb 4 / 5 | 71.4%; 80% | `test_occupancy_by_month` |
| ZIP scorecard, 20001 | Entire-home STRs L1, L2 → median 250; × 90 = 22,500; rent 30,000; gap −7,500; 2 / 2,000 × 1,000 = 1.0; yields 4.5% / 6.0%; L1 reaches the cap → 0.5 | as stated | `test_zip_scorecard` |
| ZIP scorecard, 20002 | L4 only (L5 not STR, L6 unknown) → 150 × 90 = 13,500; rent 26,400; break-even 293.33; gap −12,900 | as stated | `test_zip_scorecard` |
| Empty selection | No rows → 0 listings and NaN rates, no crash | NaN | `test_empty_selection_returns_nan_not_an_error` |

## The tests catch real mistakes

To check that the tests would fail on a wrong formula, we planted two bugs in `kpi/kpis.py`:
occupancy as the mean of listing rates, and the median price as a mean. `pytest` reported
4 failures (`test_median_nightly_price`, `test_calendar_occupancy`,
`test_averaging_rates_is_the_trap`, `test_empty_selection_returns_nan_not_an_error`). We then
restored the correct code, and all 23 tests passed.

## Dashboard filters (`tests/test_filters.py`, Milestone 4)

The dashboard's slicer logic is in `kpi/filters.py` (no Streamlit code) and is tested on the same
sample. Listings L1–L3 are in ZIP 20001 and L4–L6 in 20002; L3 is a private room; licenses are
L1, L2, L5 Licensed, L3 and L6 None, L4 Exempt.

| Check | Hand calculation | Expected | Test |
|---|---|---|---|
| No filter, latest scrape | L1–L6 | 6 listings | `test_no_filter_keeps_one_scrape` |
| Listings in each scrape | earlier L1–L5; latest L1–L6 | 5 and 6 (never added) | `test_all_scrapes_for_trend` |
| ZIP 20001 + Licensed | L1, L2 | [1, 2] | `test_zip_and_license_filters` |
| STR only | drops L5 (not STR) and L6 (unknown) | [1, 2, 3, 4] | `test_str_only_drops_false_and_unknown` |
| Scorecard ignores room type and STR slicers | all six kept | 6 | `test_scorecard_mode_ignores_room_and_str_filters` |
| Filters that match nothing | empty frame; 0 listings; NaN share | no crash | `test_empty_selection_returns_empty_frame_not_error` |
| Saturation by ZIP | 20001: 3 × 1,000 / 2,000; 20002: 3 × 1,000 / 4,000 | 1.5; 0.75 | `test_saturation_by_zip` |
| Licensed group | L1, L2, L5 at $200, $300, $400 → median $300; 3 / 6 of listings; booked ≥ 90: L1 (120), L5 (200) → 2 / 3 | as stated | `test_compare_groups_uses_each_groups_own_rows` |
| Calendar summary | 12 nights, 9 unavailable → 9 / 12, same as the raw rows | 75% | `test_calendar_summary_keeps_every_night` |
| Calendar, ZIP 20001 | L1 only: 9 / 10 | 90% | `test_calendar_filter_by_zip` |
| Rent change, 12 months (20001) | (2,500 − 2,000) / 2,000 | 25% | `test_rent_change_12m` |
| Scorecard at 60 nights (20001) | L1 $200, L2 $300 → median $250 × 60; break-even 30,000 / 60 | $15,000; $500 | `test_zip_scorecard_accepts_filtered_listings_and_nights` |

With these, `pytest` runs 36 tests (23 KPI + 13 filter), and all pass.
