"""Stage 2: turn the raw files into clean tables and document every data quality issue.

Reads only from data/raw/ (never changes it) and writes:
  data/clean/listings_snapshot.parquet      one listing on one scrape date (4 snapshots)
  data/clean/calendar_night.parquet         one listing on one future night (latest snapshot)
  data/clean/reviews.parquet                one review (IDs and date only)
  data/clean/reviews_listing_month.parquet  reviews per listing per month
  data/clean/zip_month_housing.parquet      one DC ZIP in one month (ZORI rent, ZHVI value)
  data/clean/acs_zcta.parquet               one DC ZCTA (ACS housing and income)
  data/clean/dc_zcta.geojson                DC ZCTA shapes (for the dashboard maps)
  data/clean/row_counts.csv                 rows in and out of every table
  data_quality_log.md                       every issue: how found, decision, rows affected

No silent drops: every row removed or changed is counted in the log.
NOTE: data_quality_log.md is regenerated on every run. Change its wording here.

Run from the repository folder:  python pipeline/02_clean.py
"""
import json

import geopandas as gpd
import numpy as np
import pandas as pd

import config

config.CLEAN.mkdir(parents=True, exist_ok=True)
issues = []       # one dict per data quality issue -> data_quality_log.md
checks = []       # checks that found nothing        -> "Checks that passed" section
row_counts = []   # rows in / out per table          -> row_counts.csv


def log_issue(table, issue, how_found, decision, rows_affected):
    if int(rows_affected) == 0:          # a check that found nothing is evidence, not an issue
        checks.append({"Table": table, "Check": issue, "How checked": how_found, "Result": "0 rows"})
        print(f"  check ok  {table}: {issue}")
        return
    issues.append({"ID": f"DQ{len(issues) + 1:02d}", "Table": table, "Issue": issue,
                   "How found": how_found, "Decision": decision,
                   "Rows affected": f"{int(rows_affected):,}"})
    print(f"  DQ{len(issues):02d} {table}: {issue} -> {int(rows_affected):,} rows")


def log_rows(table, raw_rows, clean_rows, note=""):
    row_counts.append({"table": table, "raw_rows": raw_rows, "clean_rows": clean_rows,
                       "removed": raw_rows - clean_rows, "note": note})


# =====================================================================
# 1. ZCTA shapes and ACS (needed first: listings are placed in ZCTAs)
# =====================================================================
print("Census: ZCTA shapes and ACS")
shapes = gpd.read_file(config.RAW_LARGE / "census" / config.ZCTA_SHAPES_URL.rsplit("/", 1)[1])
dc_shapes = (shapes[shapes["ZCTA5CE20"].str.startswith(config.DC_ZIP_PREFIX)]
             [["ZCTA5CE20", "geometry"]].rename(columns={"ZCTA5CE20": "zip"})
             .to_crs(config.PROJECTED_CRS).reset_index(drop=True))
dc_shapes.to_crs("EPSG:4326").to_file(config.CLEAN / "dc_zcta.geojson", driver="GeoJSON")
print(f"  {len(dc_shapes)} DC ZCTA polygons")

acs_json = json.loads((config.RAW / "census" / f"acs5_{config.ACS_YEAR}_zcta.json").read_text())
acs = pd.DataFrame(acs_json[1:], columns=acs_json[0])
acs_raw_rows = len(acs)
acs = acs.rename(columns={**config.ACS_VARIABLES, "zip code tabulation area": "zip"})
acs = acs[acs["zip"].str.startswith(config.DC_ZIP_PREFIX)].copy()
dc_acs_rows = len(acs)
value_cols = list(config.ACS_VARIABLES.values())
acs[value_cols] = acs[value_cols].apply(pd.to_numeric, errors="coerce")

coded = acs[value_cols].isin(config.ACS_MISSING_CODES)
log_issue("acs_zcta", "Census missing-value codes (e.g. -666666666) stored as numbers in "
          f"{', '.join(c for c in value_cols if coded[c].any()) or 'no columns'}",
          "Value counts of negative numbers; codes listed in Census API documentation",
          "Replaced with null so they never enter an average or ratio", coded.any(axis=1).sum())
acs[value_cols] = acs[value_cols].mask(coded)

zero_units = acs["housing_units"].fillna(0).eq(0)
log_issue("acs_zcta", "ZCTAs with zero housing units (federal / university land)",
          "Filter housing_units == 0", "Kept, but flagged has_housing = False and excluded "
          "from per-1,000-housing-unit KPIs (avoids divide-by-zero)", zero_units.sum())
acs["has_housing"] = ~zero_units
acs["renter_share"] = acs["renter_occupied_units"] / acs["occupied_units"]
acs = acs[["zip", "NAME"] + value_cols + ["renter_share", "has_housing"]].rename(columns={"NAME": "zcta_name"})
acs.to_parquet(config.CLEAN / "acs_zcta.parquet", index=False)
log_rows("acs_zcta", acs_raw_rows, len(acs), f"filtered to DC ZCTAs ({config.DC_ZIP_PREFIX}xx)")

# =====================================================================
# 2. Listings (four snapshots stacked into one table)
# =====================================================================
print("Inside Airbnb: listings")
KEEP = ["id", "host_id", "host_is_superhost", "calculated_host_listings_count",
        "neighbourhood_cleansed", "latitude", "longitude", "property_type", "room_type",
        "accommodates", "bedrooms", "beds", "price", "minimum_nights", "maximum_nights",
        "availability_30", "availability_90", "availability_365", "number_of_reviews",
        "number_of_reviews_ltm", "estimated_occupancy_l365d", "estimated_revenue_l365d",
        "review_scores_rating", "license", "instant_bookable", "last_scraped"]
PERSONAL_OR_TEXT = ["name", "description", "neighborhood_overview", "host_name", "host_about",
                    "host_location", "host_url", "host_thumbnail_url", "host_picture_url",
                    "listing_url", "picture_url"]

frames, raw_listing_rows, dropped_cols, missing_cols = [], 0, set(), set()
for snap in config.AIRBNB_SNAPSHOTS:
    df = pd.read_csv(config.RAW / "insideairbnb" / f"listings_{snap}.csv.gz", low_memory=False,
                     dtype={"id": str, "host_id": str})   # IDs are text, never numbers
    raw_listing_rows += len(df)
    dropped_cols |= {c for c in PERSONAL_OR_TEXT if c in df.columns}
    missing_cols |= {c for c in KEEP if c not in df.columns}
    df = df.reindex(columns=KEEP)          # same columns in every snapshot (missing -> null)
    df.insert(0, "snapshot_date", pd.Timestamp(snap))
    frames.append(df)
    print(f"  {snap}: {len(df):,} rows")
lst = pd.concat(frames, ignore_index=True).rename(columns={"id": "listing_id"})

log_issue("listings_snapshot", "Personal data and free text (host names, descriptions, "
          f"photo URLs): {len(dropped_cols)} columns", "Column review against the course rule "
          "on personal data", "Columns dropped at cleaning; only IDs kept", len(lst))
if missing_cols:
    log_issue("listings_snapshot", f"Columns missing in at least one snapshot: {sorted(missing_cols)}",
              "Compared column lists across snapshots", "Added as null so snapshots stack", 0)

# --- duplicates
dupes = lst.duplicated(["listing_id", "snapshot_date"])
log_issue("listings_snapshot", "Duplicate listing ID within the same snapshot",
          "duplicated(listing_id, snapshot_date)", "Kept the first row, removed the rest",
          dupes.sum())
lst = lst[~dupes].copy()

# --- incomplete snapshot
incomplete = lst["snapshot_date"].isin(pd.to_datetime(config.INCOMPLETE_SNAPSHOTS))
log_issue("listings_snapshot", f"Incomplete scrape: {', '.join(config.INCOMPLETE_SNAPSHOTS)} has "
          "about half the listings of the other snapshots", "Row count per snapshot (M1 sample pull)",
          "Kept, flagged is_complete_snapshot = False; excluded from trend KPIs", incomplete.sum())
lst["is_complete_snapshot"] = ~incomplete

# --- price stored as text
price_text = lst["price"].astype("string")
lst["price"] = pd.to_numeric(price_text.str.replace(r"[$,]", "", regex=True), errors="coerce")
log_issue("listings_snapshot", "Nightly price stored as text with $ and commas (e.g. \"$1,250.00\")",
          "dtype check (object, not number)", "Stripped $ and commas and converted to a number",
          price_text.notna().sum())
log_issue("listings_snapshot", "Nightly price blank (Inside Airbnb leaves price empty for many listings)",
          "isna() count after conversion",
          "Left null (listing kept); excluded from price and revenue KPIs; share shown on the About page",
          lst["price"].isna().sum())
bad_price = lst["price"].notna() & ~lst["price"].between(config.PRICE_MIN, config.PRICE_MAX)
log_issue("listings_snapshot", f"Implausible nightly price (below ${config.PRICE_MIN} or above "
          f"${config.PRICE_MAX:,})", "describe() and sorted price list",
          "Set to null (kept the listing); excluded from price KPIs", bad_price.sum())
lst.loc[bad_price, "price"] = np.nan

# --- license free text
lic = lst["license"].astype("string").str.strip().str.lower()
lst["license_status"] = np.select(
    [(lic.isna() | lic.eq("")).fillna(True).astype(bool),
     lic.str.contains("exempt").fillna(False).astype(bool),
     lic.str.contains("pending").fillna(False).astype(bool),
     lic.str.contains(r"\d{6,}").fillna(False).astype(bool)],
    ["None", "Exempt", "Pending", "Licensed"], default="Other / malformed")
counts = lst["license_status"].value_counts()
log_issue("listings_snapshot", "License is free text (numbers, 'Exempt', 'pending', blanks, junk). "
          "Result: " + ", ".join(f"{k} {v:,}" for k, v in counts.items()),
          "value_counts() of the license column", "Classified into license_status; raw text kept",
          lst["license"].notna().sum())

# --- stays over 30 nights are not short-term rentals
lst["is_str"] = lst["minimum_nights"].le(config.MAX_STR_NIGHTS).astype("boolean")
lst.loc[lst["minimum_nights"].isna(), "is_str"] = pd.NA
log_issue("listings_snapshot", f"Minimum stay above {config.MAX_STR_NIGHTS} nights: monthly rentals, "
          "not STRs under DC rules", "Filter minimum_nights > 30",
          "Kept, flagged is_str = False; excluded from STR KPIs", lst["minimum_nights"].gt(config.MAX_STR_NIGHTS).sum())
log_issue("listings_snapshot", "Minimum nights blank, so STR status cannot be decided",
          "isna() count", "Kept, is_str left null (unknown); excluded from STR KPIs",
          lst["minimum_nights"].isna().sum())

# --- bedrooms missing
log_issue("listings_snapshot", "Bedrooms missing", "isna() count",
          "Left null; shown as 'Unknown' in the bedrooms filter", lst["bedrooms"].isna().sum())

# --- boolean text flags
for col in ["host_is_superhost", "instant_bookable"]:
    lst[col] = lst[col].map({"t": True, "f": False})

# --- place every listing in a ZIP (spatial join)
print("  spatial join to ZCTAs")
pts = lst[["latitude", "longitude"]].drop_duplicates().reset_index(drop=True)
gpts = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.longitude, pts.latitude),
                        crs="EPSG:4326").to_crs(config.PROJECTED_CRS)
inside = gpd.sjoin(gpts, dc_shapes, how="left", predicate="within")
inside = inside[~inside.index.duplicated()]          # a point exactly on a border: keep one
pts["zip"] = inside["zip"]
pts["zip_match"] = np.where(pts["zip"].notna(), "inside", None)

outside = pts["zip"].isna()
if outside.any():
    near = gpd.sjoin_nearest(gpts[outside], dc_shapes, how="left",
                             max_distance=config.NEAREST_ZCTA_MAX_METERS)
    near = near[~near.index.duplicated()]
    pts.loc[outside, "zip"] = near["zip"]
    pts.loc[outside & pts["zip"].notna(), "zip_match"] = "nearest"
pts["zip"] = pts["zip"].fillna("Unknown")
pts["zip_match"] = pts["zip_match"].fillna("unmatched")
lst = lst.merge(pts, on=["latitude", "longitude"], how="left")

m = lst["zip_match"].value_counts()
log_issue("listings_snapshot", "No ZIP field; coordinates are fuzzed for privacy, so some points "
          "fall outside every DC ZCTA polygon. Result: "
          + ", ".join(f"{k} {v:,}" for k, v in m.items()),
          "Spatial join (point within polygon) to 2020 Census ZCTA shapes",
          f"Nearest ZCTA within {config.NEAREST_ZCTA_MAX_METERS} m; otherwise zip = 'Unknown'",
          m.get("nearest", 0) + m.get("unmatched", 0))

lst.to_parquet(config.CLEAN / "listings_snapshot.parquet", index=False)
log_rows("listings_snapshot", raw_listing_rows, len(lst), "4 snapshots stacked")
latest_ids = set(lst.loc[lst["snapshot_date"] == pd.Timestamp(config.AIRBNB_LATEST), "listing_id"])
all_ids = set(lst["listing_id"])

# =====================================================================
# 3. Calendar (latest snapshot)
# =====================================================================
print("Inside Airbnb: calendar")
cal = pd.read_csv(config.RAW_LARGE / "insideairbnb" / f"calendar_{config.AIRBNB_LATEST}.csv.gz",
                  low_memory=False, dtype={"listing_id": str})
cal_raw_rows = len(cal)
price_cols = [c for c in ["price", "adjusted_price"] if c in cal.columns]
log_issue("calendar_night", "No usable nightly price in the calendar ("
          + (", ".join(f"{c}: {cal[c].notna().sum():,} non-null" for c in price_cols) or "no price column")
          + ")", "isna() count per column", "Price columns dropped; nightly price comes from listings",
          cal_raw_rows)
cal = cal.drop(columns=price_cols)

cal["date"] = pd.to_datetime(cal["date"], errors="coerce")
cal["available"] = cal["available"].map({"t": True, "f": False})
bad = cal["date"].isna() | cal["available"].isna()
log_issue("calendar_night", "Unparseable date or availability value", "isna() after conversion",
          "Rows removed", bad.sum())
cal = cal[~bad]

dupes = cal.duplicated(["listing_id", "date"])
log_issue("calendar_night", "Duplicate listing-night rows", "duplicated(listing_id, date)",
          "Kept the first row, removed the rest", dupes.sum())
cal = cal[~dupes].copy()

orphans = ~cal["listing_id"].isin(latest_ids)
log_issue("calendar_night", "Calendar nights for listings not in the same snapshot's listings file",
          "listing_id not in listings", "Kept; will map to the 'Unknown' listing in the model",
          orphans.sum())
cal.to_parquet(config.CLEAN / "calendar_night.parquet", index=False)
log_rows("calendar_night", cal_raw_rows, len(cal))

# =====================================================================
# 4. Reviews (latest snapshot: full review history)
# =====================================================================
print("Inside Airbnb: reviews")
rev = pd.read_csv(config.RAW_LARGE / "insideairbnb" / f"reviews_{config.AIRBNB_LATEST}.csv.gz",
                  usecols=["listing_id", "id", "date"],    # reviewer names and text never loaded
                  dtype={"listing_id": str, "id": str})     # 18-19 digit IDs: read as text
rev_raw_rows = len(rev)
log_issue("reviews", "Reviewer names and review text are personal data",
          "Column review", "Not loaded; only listing_id, review id and date kept", rev_raw_rows)

rev["date"] = pd.to_datetime(rev["date"], errors="coerce")
bad = rev["date"].isna() | (rev["date"] > pd.Timestamp(config.AIRBNB_LATEST))
log_issue("reviews", "Missing, unparseable or future review dates", "isna() and date > scrape date",
          "Rows removed", bad.sum())
rev = rev[~bad]
exact = rev.duplicated(["id", "listing_id"])
log_issue("reviews", "Exact duplicate rows (same review on the same listing)",
          "duplicated(id, listing_id)", "Removed", exact.sum())
rev = rev[~exact].rename(columns={"id": "review_id"})
shared = rev.duplicated("review_id", keep=False)
log_issue("reviews", f"Same review (same ID, reviewer, date and text) attached to 2+ listings: "
          f"{rev.loc[shared, 'review_id'].nunique():,} reviews appear "
          f"{shared.sum():,} times. Only listing_id differs; looks like hosts with linked listings",
          "duplicated(id) found repeats; compared every column of the repeated rows in the raw file",
          "Kept all rows (each listing really shows the review), flagged is_shared_review = True; "
          "demand KPIs above listing level count DISTINCT review_id so one stay is not counted twice",
          shared.sum())
rev["is_shared_review"] = shared
orphans = ~rev["listing_id"].isin(all_ids)
log_issue("reviews", "Reviews for listings in none of the four snapshots", "listing_id not in listings",
          "Kept; will map to the 'Unknown' listing in the model", orphans.sum())
rev.to_parquet(config.CLEAN / "reviews.parquet", index=False)
log_rows("reviews", rev_raw_rows, len(rev))

rev_month = (rev.assign(month=rev["date"].dt.to_period("M").dt.to_timestamp())
             .groupby(["listing_id", "month"]).size().rename("review_count").reset_index())
rev_month.to_parquet(config.CLEAN / "reviews_listing_month.parquet", index=False)

# =====================================================================
# 5. Zillow (wide: one column per month -> long: ZIP x month)
# =====================================================================
print("Zillow: ZORI and ZHVI")
long_tables = {}
for name, url in [("zori", config.ZILLOW_ZORI_URL), ("zhvi", config.ZILLOW_ZHVI_URL)]:
    z = pd.read_csv(config.RAW_LARGE / "zillow" / url.rsplit("/", 1)[1], low_memory=False)
    raw_rows = len(z)
    z = z[z["State"] == "DC"]
    months = [c for c in z.columns if c[:4].isdigit()]
    z = z.melt(id_vars=["RegionName"], value_vars=months, var_name="month", value_name=name)
    z["zip"] = z["RegionName"].astype(str).str.zfill(5)        # ZIP read as a number loses zeros
    z["month"] = pd.to_datetime(z["month"]).dt.to_period("M").dt.to_timestamp()  # month-end -> 1st
    cells = len(z)
    blank = z[name].isna()
    log_issue("zip_month_housing", f"{name.upper()}: months with no value before a ZIP's series starts",
              "isna() after unpivoting", "Rows removed (no value to keep)", blank.sum())
    long_tables[name] = z.loc[~blank, ["zip", "month", name]]
    log_rows(f"zillow_{name}", cells, len(long_tables[name]),
             f"DC ZIP x month cells after unpivoting (filtered from {raw_rows:,} U.S. ZIP rows)")

housing = long_tables["zori"].merge(long_tables["zhvi"], on=["zip", "month"], how="outer")
zori_zips, zhvi_zips = set(long_tables["zori"]["zip"]), set(long_tables["zhvi"]["zip"])
only_zhvi = sorted(zhvi_zips - zori_zips)
log_issue("zip_month_housing", f"ZIPs with home values but no rent index: {only_zhvi}",
          "Set difference of ZIP lists", "Kept; rent KPIs show 'no data' for these ZIPs",
          housing["zip"].isin(only_zhvi).sum())
housing.to_parquet(config.CLEAN / "zip_month_housing.parquet", index=False)

# =====================================================================
# 6. Do the three sources line up on ZIP? (the conformed dimension)
# =====================================================================
acs_zips, zcta_zips = set(acs["zip"]), set(dc_shapes["zip"])
zillow_zips = zori_zips | zhvi_zips
listing_zips = set(lst["zip"]) - {"Unknown"}
not_in_acs = sorted(zillow_zips - acs_zips)
log_issue("all", "ZIP vs. ZCTA mismatch: Zillow ZIPs with no Census ZCTA "
          f"({not_in_acs or 'none'}); ZCTAs with no Zillow data: {len(acs_zips - zillow_zips)}",
          "Set comparison of ZIP lists from the three sources",
          "All ZIPs kept; the model's dim_zip uses the union, with nulls where a source is missing",
          housing["zip"].isin(not_in_acs).sum() + len(acs_zips - zillow_zips))

# =====================================================================
# 7. Write row counts and the data quality log
# =====================================================================
counts = pd.DataFrame(row_counts)
counts.to_csv(config.CLEAN / "row_counts.csv", index=False)


def md_table(df):
    lines = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(str(v).replace("|", "/") for v in r) + " |")
    return "\n".join(lines)


fmt = counts.copy()
for c in ["raw_rows", "clean_rows", "removed"]:
    fmt[c] = fmt[c].map("{:,}".format)
config.DQ_LOG.write_text(
    "# Data quality log\n\n"
    "_Generated by `pipeline/02_clean.py`; every count below comes from the latest run. "
    "Edit wording in the script, not here._\n\n"
    "## Issues\n\n" + md_table(pd.DataFrame(issues)) + "\n\n"
    "## Checks that passed (looked for, found none)\n\n"
    + (md_table(pd.DataFrame(checks)) if checks else "None.") + "\n\n"
    "## Rows before and after cleaning\n\n" + md_table(fmt) + "\n",
    encoding="utf-8")

print(f"\n{len(issues)} issues and {len(checks)} passed checks written to {config.DQ_LOG.name}")
print(counts.to_string(index=False))
