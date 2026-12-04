"""Settings shared by every pipeline script: folders, source URLs and constants.

Change values here, not inside the scripts, so every stage stays in sync.
"""
from pathlib import Path

# ---------------------------------------------------------------- folders
ROOT = Path(__file__).resolve().parent.parent      # the repository folder
RAW = ROOT / "data" / "raw"                         # raw files, never edited
RAW_LARGE = RAW / "large"                           # raw files too big for GitHub (gitignored)
CLEAN = ROOT / "data" / "clean"                     # output of 02_clean.py
MANIFEST = RAW / "manifest.csv"                     # one row per raw file
DQ_LOG = ROOT / "data_quality_log.md"               # written by 02_clean.py

# Sent with every download so publishers can see who is calling.
USER_AGENT = "MIS3060 student project, Villanova University (DC short-term rental screen)"

# ---------------------------------------------------------------- Inside Airbnb
AIRBNB_BASE = "https://data.insideairbnb.com/united-states/dc/washington-dc"
# The four quarterly scrapes named in the Milestone 1 proposal.
AIRBNB_SNAPSHOTS = ["2025-12-25", "2026-03-27", "2026-06-24", "2026-09-19"]
AIRBNB_LATEST = AIRBNB_SNAPSHOTS[-1]                # calendar and reviews come from this one
INCOMPLETE_SNAPSHOTS = ["2026-03-27"]               # found in the M1 sample pull (3,315 listings)

# ---------------------------------------------------------------- Zillow Research
ZILLOW_ZORI_URL = ("https://files.zillowstatic.com/research/public_csvs/zori/"
                   "Zip_zori_uc_sfrcondomfr_sm_month.csv")
ZILLOW_ZHVI_URL = ("https://files.zillowstatic.com/research/public_csvs/zhvi/"
                   "Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv")

# ---------------------------------------------------------------- U.S. Census Bureau
ACS_YEAR = 2024                                      # ACS 5-year 2020-2024
ACS_URL = f"https://api.census.gov/data/{ACS_YEAR}/acs/acs5"
ACS_VARIABLES = {
    "B25001_001E": "housing_units",
    "B25003_001E": "occupied_units",
    "B25003_003E": "renter_occupied_units",
    "B25064_001E": "median_gross_rent",
    "B19013_001E": "median_household_income",
}
# Census "annotation" codes that mean the estimate is missing or not meaningful.
ACS_MISSING_CODES = [-111111111, -222222222, -333333333, -555555555,
                     -666666666, -888888888, -999999999]
# 2020 ZCTA boundaries (the geography ACS 2020-2024 uses). Cartographic boundary
# version: much smaller than TIGER/Line and clipped to the shoreline.
ZCTA_SHAPES_URL = "https://www2.census.gov/geo/tiger/GENZ2020/shp/cb_2020_us_zcta520_500k.zip"

# ---------------------------------------------------------------- business rules
DC_ZIP_PREFIX = "200"            # DC residential ZIPs / ZCTAs are 200xx
MAX_STR_NIGHTS = 30              # DC: a short-term rental is a stay of 30 nights or fewer
NEAREST_ZCTA_MAX_METERS = 500    # fallback for listings just outside a ZCTA polygon
PRICE_MIN, PRICE_MAX = 10, 10_000  # nightly prices outside this range are treated as errors
PROJECTED_CRS = "EPSG:26918"     # UTM zone 18N, metres; good for DC distances

# ---------------------------------------------------------------- dimensional model (Milestone 3)
MODEL = ROOT / "data" / "model"                     # output of 03_build_model.py
UNKNOWN_KEY = -1                                    # surrogate key of every dimension's "Unknown" row
DATE_START, DATE_END = "2000-01-01", "2027-12-31"   # dim_date covers Zillow history and calendar nights
STR_NIGHT_CAP = 90                                  # DC cap on whole-home vacation-rental nights per year
# Inside Airbnb removed price from the two older scrapes (0 priced rows), so price and revenue
# KPIs use only these snapshots.
PRICED_SNAPSHOTS = ["2026-06-24", "2026-09-19"]
IMPUTE_MIN_GROUP = 5                                # a peer group needs at least this many priced listings
