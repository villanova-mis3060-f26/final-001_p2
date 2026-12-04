# Washington, DC Short-Term Rental Investment Screen
MIS3060 Business Intelligence with AI · Final Group Project · Fall 2026

**Team:** Ian Imossi (data engineer), Tory Gauthier (modeler), Jacob Srivastava (dashboard and story lead)
**Dashboard:** Streamlit Community Cloud URL (added at Milestone 4)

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
pytest                             # 23 known-answer KPI tests (tests/)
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
tests/               pytest known-answer tests and HAND_CALCULATIONS.md
docs/                star schema diagram (star_schema.dot -> star_schema.png)
```

## Required files (see Section 7 of the instructions)
- [x] `proposal.pdf`
- [x] `data_quality_log.md`
- [x] `model_design.md` (with star schema image)
- [x] `kpi_dictionary.md`
- [x] KPI tests (`tests/`)
- [ ] Dashboard (app code + URL)
- [ ] `memo.pdf` and `audit.md`
- [x] `ai_log.md` (started)
- [ ] `slides.pdf`
