# Washington, DC Short-Term Rental Investment Screen
MIS3060 Business Intelligence with AI · Final Group Project · Fall 2026

**Team:** Ian Imossi (data engineer), Tory Gauthier (modeler), Jacob Srivastava (dashboard and story lead)
**Dashboard:** Streamlit app `streamlit_app.py`. Public URL: (https://villanova-mis3060-f26-final-001-p2-streamlit-app-gcoe84.streamlit.app/)

## Business user and decision
A DC homeowner-investor who already owns a primary residence in the District and is shopping for a
second property. The decision: which DC ZIP codes to target, and whether to plan for a conventional
long-term rental (LTR) or a short-term rental (STR, 30 nights or fewer). DC caps whole-home STR
"vacation rental" nights at 90 a year, and the proposed 2026 Short-Term Rental Regulation Amendment
Act would allow a second licensed property under the same cap. So the question is whether 90 STR
nights can beat 12 months of rent in a given ZIP. Full framing: `proposal.pdf`.

## Business questions
1. **STR vs. LTR.** In which ZIPs would 90 STR nights at typical prices earn more than a year of rent (ZORI × 12), and what is each ZIP's break-even nightly rate (ZORI × 12 ÷ 90)?
2. **Yield.** What gross yield does each strategy earn on typical home values (ZHVI), and how have rents and values trended over the past 12+ months?
3. **Saturation.** How many STR listings are there per 1,000 housing units in each ZIP, and how did listing counts change across the four quarterly snapshots?
4. **Licensing and host type.** What share of listings show a DC license, and how do licensed, multi-listing-host and entire-home listings differ in price, occupancy and revenue?
5. **Demand timing.** Which months and days of the week carry the most demand, and which ZIPs have peak seasons strong enough to fill 90 nights?

## Data sources
Three independent publishers, all acquired by code in `pipeline/01_acquire.py`. Exact retrieval
timestamps (UTC), URLs and row counts for every file are in `data/raw/manifest.csv`.

| # | Source (publisher) | Link | Access method | Date retrieved | Rows |
|---|---|---|---|---|---|
| 1 | Listings, 4 quarterly scrapes: 2025-12-25, 2026-03-27, 2026-06-24, 2026-09-19 (Inside Airbnb, CC BY 4.0) | [insideairbnb.com/get-the-data](https://insideairbnb.com/get-the-data/) | Scripted download (.csv.gz) | Nov 30, 2026 | 6,459 + 3,315 + 6,945 + 6,906 = 23,625 |
| 1 | Calendar, 2026-09-19 scrape (Inside Airbnb) | same | Scripted download | Nov 30, 2026 | 2,520,690 |
| 1 | Reviews, 2026-09-19 scrape (Inside Airbnb) | same | Scripted download | Nov 30, 2026 | 486,604 |
| 2 | ZORI rent index by ZIP, monthly (Zillow Research) | [zillow.com/research/data](https://www.zillow.com/research/data/) | Scripted CSV download | Nov 30, 2026 | 8,355 ZIPs (21 in DC) |
| 2 | ZHVI home value index by ZIP, monthly (Zillow Research) | same | Scripted CSV download | Nov 30, 2026 | 27,996 ZIPs (22 in DC) |
| 3 | ACS 5-year 2020–2024 by ZCTA: housing units, tenure, median rent, median income (U.S. Census Bureau) | [Census Data API](https://www.census.gov/data/developers/data-sets/acs-5year.html) | API (free key) | Nov 30, 2026 | 33,772 ZCTAs (27 in DC) |
| 3 | 2020 ZCTA boundaries, cartographic 1:500k (U.S. Census Bureau) | [Cartographic boundary files](https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html) | Scripted download (.zip) | Nov 30, 2026 | 33,791 shapes |

DC rules: [DLCP Short-Term Rental Guide](https://dlcp.dc.gov).

## How to run
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS: source .venv/bin/activate
pip install -r requirements.txt
# Census key: copy .env.example to .env and add your key (free: https://api.census.gov/data/key_signup.html)
python pipeline/01_acquire.py      # downloads raw files, writes data/raw/manifest.csv
python pipeline/02_clean.py        # writes data/clean/*.parquet and data_quality_log.md
python pipeline/03_build_model.py  # writes the star schema to data/model/ and model_build_log.md
python pipeline/04_validate.py     # 74 checks: keys, orphans, reconciliation to raw; validation_results.md
pytest                             # 36 known-answer tests: 23 KPI + 13 dashboard-filter (tests/)
streamlit run streamlit_app.py     # the dashboard, at http://localhost:8501
python pipeline/05_audit_numbers.py  # Milestone 4
```

`03_build_model.py`, `04_validate.py` and `pytest` need only the committed files (raw listings,
Census JSON, Zillow DC samples and `data/clean/`). They do not need the large raw downloads.

### Large raw files
GitHub rejects files over 100 MB, so the calendar, reviews, Zillow and ZCTA-shape files are saved in
`data/raw/large/`, which is gitignored. `pipeline/01_acquire.py` re-downloads them (it skips files
that already exist; use `--force` to re-download everything). Small samples of each are committed in
`data/raw/samples/`: the first 1,000 calendar rows, the first 1,000 reviews (IDs and dates only;
reviewer names and text are personal data), and the DC rows of both Zillow files.

Note: Inside Airbnb only keeps recent scrapes available for free. If a snapshot in
`pipeline/config.py` has been removed, the script stops with a message naming the missing file.

## Dashboard (Milestone 4)
`streamlit run streamlit_app.py` opens a 5-page app. The sidebar filters (scrape date, ZIP, room
type, license status, host type, STR only) are drawn once in `streamlit_app.py`, so the same
selection applies on every page.

| Page | Answers | Highlights |
|---|---|---|
| Market Overview | Q3 saturation | 8 headline KPIs, listings in each scrape, ZIP map of listings per 1,000 homes, ranking table |
| ZIP Scorecard: STR vs. LTR | Q1, Q2 | Median STR price vs. break-even rate by ZIP, STR − LTR map, scorecard table, slider for nights booked (30–90). **Drill-down:** click a row (or pick a ZIP) to see that ZIP's KPIs, rent and home-value history (ZORI, ZHVI), price distribution vs. break-even, and its individual listings |
| Hosts & Licensing | Q4 | Compare licensed / exempt / none, single vs. multi-listing hosts, or room types on price, achieved revenue, share booked ≥90 nights and calendar occupancy; licensed share by ZIP and by scrape |
| Demand & Seasonality | Q5 | Calendar occupancy by month and weekday, ZIP × month heatmap, which ZIPs can fill 90 nights |
| About & Definitions | | User, decision, question-to-page map, KPI definitions (read from `kpi_dictionary.md`), sources, data limits, price coverage by ZIP |

Design choices:
- **KPI logic stays out of the app.** Pages only draw widgets and charts. Numbers come from
  `kpi/kpis.py`, and row selection (filters, calendar summary, group comparisons) comes from
  `kpi/filters.py`. Neither file contains Streamlit code, and both are tested with pytest.
- **Empty states.** Every page checks whether the filters left any rows and shows a message instead
  of an empty or broken chart. Scrapes without prices show "n/a" with an explanation, and ZIPs
  without a Zillow index say so.
- **The calendar is pre-summed** to listing × month × weekday (580,104 rows instead of 2.5
  million). The counts are additive, so every occupancy rate equals the rate from the raw rows
  (`test_calendar_summary_keeps_every_night`).
- **The maps draw the ZIP shapes from `data/clean/dc_zcta.geojson`** with no basemap. They need no
  internet connection, so the demo does not depend on map tiles loading.

### Deploying to Streamlit Community Cloud
1. Push the repository to GitHub. The app needs `data/model/*.parquet`, `data/model/price_coverage_by_zip.csv`,
   `data/clean/dc_zcta.geojson` and `kpi_dictionary.md`; all are committed (none is in `.gitignore`).
2. At [share.streamlit.io](https://share.streamlit.io), choose **Create app → Deploy a public app from
   GitHub**, select this repository, branch `main`, and main file `streamlit_app.py`. Under Advanced
   settings, choose Python 3.12. No secrets are needed (the Census key is only used by `01_acquire.py`).
3. Because the repository is private, connect Streamlit to GitHub with an account that can see it.
   The app itself can still be public.
4. Paste the app URL at the top of this README.

## Changes from the Milestone 1 proposal
- The proposal's `scripts/00_sample_pull.py` is replaced by the numbered pipeline in `pipeline/`;
  `01_acquire.py` pulls the full data, and its row counts match the proposal's sample pull exactly.
- ZCTA shapes come from the Census **cartographic boundary** file (2020, 1:500k) instead of the full
  TIGER/Line file: same 2020 ZCTA geography that ACS 2020–2024 uses, but a far smaller download.
  It is clipped to the shoreline, so listings just outside a polygon are assigned to the nearest ZCTA
  within 500 m (81 rows; see DQ12 in `data_quality_log.md`).

## Changes for Milestone 3 (responding to the M2 feedback)
- **Team commits:** Milestone 3 (model, validation, KPIs, tests and documentation) was built and
  committed by Jacob Srivastava.
- **Price and revenue (DQ06):** 9,774 of the 11,403 blank prices come from the two older scrapes,
  where Inside Airbnb published no prices at all. Price and revenue KPIs use the 2026-06-24 and
  2026-09-19 scrapes. Their 1,649 blank prices are imputed from similar listings and flagged, and
  price coverage by ZIP is saved for the dashboard. Full method: `model_design.md`; counts:
  `data/model/model_build_log.md`.
- **Fact tables and conformed dimension:** three facts (`fact_listing_snapshot`,
  `fact_calendar_night`, `fact_zip_month_housing`) share a conformed `dim_zip` that joins Inside
  Airbnb, Zillow and Census, plus a conformed `dim_date`.

## Folder layout
```
pipeline/            numbered scripts, plus config.py (all URLs, dates and rules in one place)
data/raw/            raw files exactly as downloaded (never edited) and manifest.csv
data/raw/large/      raw files too big for GitHub (gitignored, rebuilt by 01_acquire.py)
data/raw/samples/    committed samples of the large files
data/clean/          clean tables (Parquet) and row_counts.csv
data/model/          star schema (Parquet), model_build_log.md, validation_results.md, price_coverage_by_zip.csv
kpi/kpis.py          all KPI logic (no Streamlit code); imported by the app, tests and audit
kpi/filters.py       dashboard slicers and summaries (no Streamlit code); tested in tests/test_filters.py
streamlit_app.py     dashboard entry point: page setup, shared sidebar filters, navigation
app_pages/           one file per dashboard page
dashboard/ui.py      Streamlit helpers: cached data, formatting, chart styling, ZIP map
.streamlit/          app theme (config.toml)
tests/               pytest known-answer tests and HAND_CALCULATIONS.md
docs/                star schema diagram (star_schema.dot -> star_schema.png)
```

## Required files (see Section 7 of the instructions)
- [x] `proposal.pdf`
- [x] `data_quality_log.md`
- [x] `model_design.md` (with star schema image)
- [x] `kpi_dictionary.md`
- [x] KPI tests (`tests/`, 36 tests)
- [x] Dashboard app code (`streamlit_app.py`, `app_pages/`)
- [x] Dashboard public URL (at the top of this README)
- [x] `memo.pdf` and `audit.md` (audit: 32 of 32 memo numbers correct; `pipeline/05_audit_numbers.py`)
- [x] `ai_log.md` (started)
- [x] `slides.pdf`
