# KPI dictionary

All 19 KPIs are implemented in `kpi/kpis.py`, which contains no Streamlit code. The dashboard and the
memo audit script both import it. Each KPI is tested against hand-calculated answers in
`tests/test_kpis.py` (run `pytest`; the arithmetic is in `tests/HAND_CALCULATIONS.md`). The
dashboard's filters are in `kpi/filters.py` (also no Streamlit code) and are tested in
`tests/test_filters.py`. Each KPI's page on the dashboard is listed in the About page.

**Rules for non-additive KPIs**

- Every rate and average is computed from **summed numerators and summed denominators**, never by
  averaging rates already computed for smaller groups. `test_averaging_rates_is_the_trap` shows the
  difference: 45% (wrong) vs. 75% (right) on the same sample.
- Listing counts are **semi-additive**. They can be summed across ZIPs or room types, but always within
  **one scrape date**.
- Zillow values are **levels**: always take one month and never sum them.

**Standard filters** (dashboard slicers, applied before a KPI is computed): ZIP, room type, license
status, host type, STR only (`is_str = True`; listings whose STR status is unknown are excluded) and
scrape date. Price and revenue KPIs use only the two **priced scrapes** (2026-06-24 and 2026-09-19).

| # | KPI | Business meaning | Formula | Additivity | Default filters | Test |
|---|---|---|---|---|---|---|
| 1 | Active listings | How much Airbnb supply exists | Σ `listing_count` (one scrape) | Semi-additive (not across scrape dates) | One scrape date | `test_active_listings`, `test_active_listings_refuses_to_add_up_snapshots` |
| 2 | STR share | Share of listings that are legal short-term rentals (≤30-night minimum) | Σ listings with `is_str` = True ÷ Σ `listing_count` | Non-additive | One scrape date; unknown STR status stays in the denominator | `test_str_share_keeps_unknown_in_denominator` |
| 3 | Listings per 1,000 housing units | Saturation: STR density compared with the ZIP's housing stock | Σ listings × 1,000 ÷ ACS `housing_units` | Non-additive | One scrape; ZIPs with housing units > 0 | `test_listings_per_1000_units` |
| 4 | Listing growth | Whether supply is rising or falling | (listings_end − listings_start) ÷ listings_start | Non-additive | Complete scrapes only (excludes 2026-03-27, DQ04) | `test_listing_growth` |
| 5 | Median nightly price | Typical nightly price an investor could charge | median(`price_used`) | Non-additive | Priced scrapes | `test_median_nightly_price` |
| 6 | Average daily rate (ADR) | Mean listed nightly price (pulled up by luxury listings) | Σ `price_used` ÷ count of priced listings | Non-additive | Priced scrapes | `test_average_daily_rate` |
| 7 | Imputed-price share | How much of a price KPI rests on imputed prices (data trust) | count(`price_source` = 'imputed') ÷ listings in priced scrapes | Non-additive | Priced scrapes | `test_imputed_price_share` |
| 8 | Year of long-term rent | What a conventional (LTR) tenant would pay in a year | latest ZORI × 12 | Non-additive (index level) | Latest Zillow month | `test_ltr_annual_rent_and_break_even` |
| 9 | STR revenue at the 90-night cap | Gross STR income if all 90 allowed nights are booked at the typical price | median nightly price × 90 | Non-additive | Entire-home STRs, latest priced scrape | `test_str_revenue_and_gap` |
| 10 | Break-even nightly rate | The nightly price at which 90 STR nights match a year of rent | (ZORI × 12) ÷ 90 | Non-additive | Latest Zillow month | `test_ltr_annual_rent_and_break_even` |
| 11 | STR minus LTR | The answer to Q1: does STR beat LTR in this ZIP, and by how much? | STR revenue at cap − year of rent (positive = STR wins) | Non-additive | Entire-home STRs; ZIPs with a ZORI | `test_str_revenue_and_gap`, `test_zip_scorecard` |
| 12 | Gross yield (STR and LTR) | Annual income per dollar of home value | annual revenue ÷ latest ZHVI | Non-additive | Latest Zillow month | `test_gross_yield` |
| 13 | Achieved STR revenue | What listings actually earned under the cap, booking risk included | Σ (price × min(90, booked nights)) ÷ Σ `listing_count` | Non-additive (numerator additive) | Priced scrapes | `test_achieved_str_revenue` |
| 14 | Share reaching the 90-night cap | Chance a listing fills all 90 allowed nights | count(booked nights ≥ 90) ÷ Σ `listing_count` | Non-additive | One scrape | `test_share_reaching_cap` |
| 15 | Rent change | Rent trend (Q2) | (ZORI_end − ZORI_start) ÷ ZORI_start | Non-additive | Two months, normally 12 apart | `test_rent_change` |
| 16 | Licensed share | Compliance: share of listings showing a DC license number | count(`is_licensed`) ÷ Σ `listing_count` | Non-additive | One scrape | `test_licensed_share` |
| 17 | Multi-listing-host share | How much supply is run by operators, not homeowners | count(`host_type` = multi) ÷ Σ `listing_count` | Non-additive | One scrape | `test_multi_listing_host_share` |
| 18 | Nights booked or blocked | Future demand already on the calendar | Σ `nights_unavailable` | **Additive** | Calendar (2026-09-19 scrape) | `test_nights_unavailable_is_additive` |
| 19 | Calendar occupancy | Share of future nights booked or blocked; by month and weekday for Q5 | Σ `nights_unavailable` ÷ Σ `night_count` | Non-additive | Calendar; `occupancy_by()` groups by month, weekday or ZIP | `test_calendar_occupancy`, `test_averaging_rates_is_the_trap`, `test_occupancy_by_month` |

One KPI is additive (#18), one is semi-additive (#1), and the other 17 are non-additive (#13's
numerator is additive, but the KPI itself is not). The specification requires at least 2 non-additive or semi-additive KPIs.

**ZIP scorecard.** `kpi.kpis.zip_scorecard(model, snapshot_date_key)` returns KPIs 1, 3, 5, 7, 8, 9,
10, 11, 12 and 14 for every ZIP. Each row comes from that ZIP's own summed values. This is the main
table for business questions 1–3 (`test_zip_scorecard`).

## Values on the full model (2026-09-19 scrape)

These are context for the dashboard. The tests above prove the formulas, and these values are
re-audited for the memo in Milestone 4.

| KPI | Value |
|---|---|
| Active listings | 6,906 |
| STR share | 71.7% |
| Listing growth, 2025-12-25 → 2026-09-19 | +6.9% |
| Median nightly price / ADR | $211 / $279 |
| Imputed-price share | 13.4% |
| Licensed share | 51.6% |
| Multi-listing-host share | 66.0% |
| Calendar occupancy (booked or blocked) | 35.8%: highest in September (52.1%), lowest in February (24.7%) |
| Entire-home STR ZIPs where STR at the 90-night cap beats a year of rent | 2 of 21 ZIPs with a rent index (20004: +$17,469 on 14 listings; 20032: +$1,172) |
