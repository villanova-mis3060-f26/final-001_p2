"""Stage 4: validate the star schema built by 03_build_model.py.

Checks, as the project specification requires:
  1. Primary keys are unique (every dimension key, and every fact table's grain)
  2. Zero orphan foreign keys (every key in a fact exists in its dimension)
  3. Fact tables reconcile to the RAW data: row counts and sums
  4. Model rules hold (e.g. available + unavailable nights = all nights; 90-night cap)

Writes data/model/validation_results.md (copied into model_design.md) and exits with
an error if any check fails, so a broken model cannot go unnoticed.

Run from the repository folder:  python pipeline/04_validate.py
"""
import json
import sys

import numpy as np
import pandas as pd

import config

UNK = config.UNKNOWN_KEY
results = []   # one dict per check -> validation_results.md


def check(group, name, expected, actual, tolerance=0.0):
    """Record one check. Numbers pass if they match (within tolerance for float sums)."""
    if isinstance(expected, (int, float, np.integer, np.floating)):
        passed = abs(float(expected) - float(actual)) <= tolerance
        fmt = (lambda v: f"{v:,.2f}") if tolerance else (lambda v: f"{int(v):,}")
        exp_s, act_s = fmt(expected), fmt(actual)
    else:
        passed = expected == actual
        exp_s, act_s = str(expected), str(actual)
    results.append({"Group": group, "Check": name, "Expected": exp_s, "Actual": act_s,
                    "Result": "PASS" if passed else "FAIL"})
    print(f"  {'PASS' if passed else 'FAIL'}  {name}: expected {exp_s}, got {act_s}")


def load(name):
    return pd.read_parquet(config.MODEL / f"{name}.parquet")


print("Loading model tables")
dims = {name: load(name) for name in ["dim_date", "dim_zip", "dim_listing", "dim_host",
                                       "dim_room_type", "dim_license_status"]}
fls = load("fact_listing_snapshot")
fcn = load("fact_calendar_night")
fzm = load("fact_zip_month_housing")

# =====================================================================
# 1. Primary keys unique
# =====================================================================
print("1. Primary keys")
dim_keys = {"dim_date": ("date_key", "date"), "dim_zip": ("zip_key", "zip"),
            "dim_listing": ("listing_key", "listing_id"), "dim_host": ("host_key", "host_id"),
            "dim_room_type": ("room_type_key", "room_type"),
            "dim_license_status": ("license_status_key", "license_status")}
for name, (key, natural) in dim_keys.items():
    d = dims[name]
    check("1 Primary keys", f"{name}.{key} duplicate keys", 0, d[key].duplicated().sum())
    check("1 Primary keys", f"{name}.{natural} duplicate natural keys",
          0, d.loc[d[key] != UNK, natural].duplicated().sum())
    check("1 Primary keys", f"{name} has exactly one Unknown row (key -1)", 1, (d[key] == UNK).sum())

grains = {"fact_listing_snapshot": (fls, ["listing_key", "snapshot_date_key"]),
          "fact_calendar_night": (fcn, ["listing_key", "night_date_key"]),
          "fact_zip_month_housing": (fzm, ["zip_key", "month_date_key"])}
for name, (fact, cols) in grains.items():
    check("1 Primary keys", f"{name} grain ({' x '.join(cols)}) duplicates",
          0, fact.duplicated(cols).sum())

# =====================================================================
# 2. Zero orphan foreign keys
# =====================================================================
print("2. Foreign keys")
fk_map = {
    "fact_listing_snapshot": (fls, {"listing_key": "dim_listing", "host_key": "dim_host",
                                    "zip_key": "dim_zip", "snapshot_date_key": "dim_date",
                                    "room_type_key": "dim_room_type",
                                    "license_status_key": "dim_license_status"}),
    "fact_calendar_night": (fcn, {"listing_key": "dim_listing", "host_key": "dim_host",
                                  "zip_key": "dim_zip", "night_date_key": "dim_date",
                                  "snapshot_date_key": "dim_date", "room_type_key": "dim_room_type",
                                  "license_status_key": "dim_license_status"}),
    "fact_zip_month_housing": (fzm, {"zip_key": "dim_zip", "month_date_key": "dim_date"}),
}
unknown_usage = []
for fact_name, (fact, fks) in fk_map.items():
    for col, dim_name in fks.items():
        dim_key = dim_keys[dim_name][0]
        orphans = (~fact[col].isin(dims[dim_name][dim_key])).sum()
        check("2 Foreign keys", f"{fact_name}.{col} orphans (not in {dim_name})", 0, orphans)
        check("2 Foreign keys", f"{fact_name}.{col} nulls", 0, fact[col].isna().sum())
        unknown_usage.append({"fact": fact_name, "key": col, "rows_on_unknown": int((fact[col] == UNK).sum())})

# =====================================================================
# 3. Reconcile facts to the RAW data (row counts and sums)
# =====================================================================
print("3. Reconciliation to raw data")
manifest = pd.read_csv(config.MANIFEST)

# --- fact_listing_snapshot vs the four raw listings files (committed to the repo)
raw_frames = []
for snap in config.AIRBNB_SNAPSHOTS:
    raw = pd.read_csv(config.RAW / "insideairbnb" / f"listings_{snap}.csv.gz", low_memory=False,
                      usecols=["id", "price", "estimated_occupancy_l365d", "estimated_revenue_l365d"],
                      dtype={"id": str})
    raw["snapshot_date_key"] = int(snap.replace("-", ""))
    raw_frames.append(raw)
    check("3 Rows vs raw", f"fact_listing_snapshot rows for {snap} = raw listings file",
          len(raw), (fls["snapshot_date_key"] == int(snap.replace("-", ""))).sum())
raw_lst = pd.concat(raw_frames, ignore_index=True)
manifest_listings = manifest.loc[manifest["file"].str.contains("listings_"), "rows"].sum()
check("3 Rows vs raw", "fact_listing_snapshot rows = manifest listings rows", manifest_listings, len(fls))

raw_price = pd.to_numeric(raw_lst["price"].astype("string").str.replace(r"[$,]", "", regex=True),
                          errors="coerce")
raw_price_valid = raw_price[raw_price.between(config.PRICE_MIN, config.PRICE_MAX)]
check("3 Sums vs raw", f"sum of actual nightly prices = raw prices within ${config.PRICE_MIN}-"
      f"${config.PRICE_MAX:,} (DQ07 nulls the rest)", raw_price_valid.sum(), fls["price_actual"].sum(),
      tolerance=0.01)
check("3 Sums vs raw", "count of actual nightly prices = raw valid prices",
      raw_price_valid.count(), fls["price_actual"].count())
check("3 Sums vs raw", "sum of Inside Airbnb estimated revenue (l365d) = raw",
      raw_lst["estimated_revenue_l365d"].sum(), fls["ia_est_revenue_l365d"].sum(), tolerance=0.01)
check("3 Sums vs raw", "sum of estimated booked nights (l365d) = raw",
      raw_lst["estimated_occupancy_l365d"].sum(), fls["est_booked_nights_l365d"].sum())

# --- fact_calendar_night: raw file is large (gitignored); use it when present, else the manifest
cal_file = f"calendar_{config.AIRBNB_LATEST}.csv.gz"
manifest_cal = manifest.loc[manifest["file"].str.endswith(cal_file), "rows"].iloc[0]
check("3 Rows vs raw", "fact_calendar_night rows = manifest calendar rows", manifest_cal, len(fcn))
raw_cal_path = config.RAW_LARGE / "insideairbnb" / cal_file
clean_cal = pd.read_parquet(config.CLEAN / "calendar_night.parquet", columns=["available"])
if raw_cal_path.exists():
    raw_cal = pd.read_csv(raw_cal_path, usecols=["available"])
    check("3 Sums vs raw", "available nights = raw calendar rows with available = 't'",
          (raw_cal["available"] == "t").sum(), fcn["nights_available"].sum())
else:
    print(f"  (raw {cal_file} not downloaded; comparing to the clean table instead)")
    check("3 Sums vs clean", "available nights = clean calendar available = True",
          clean_cal["available"].sum(), fcn["nights_available"].sum())

# --- fact_zip_month_housing vs the committed DC rows of the raw Zillow files
for measure, sample, col in [
        ("ZORI", "Zip_zori_uc_sfrcondomfr_sm_month_DC_rows.csv", "zori_monthly_rent"),
        ("ZHVI", "Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month_DC_rows.csv", "zhvi_home_value")]:
    raw_z = pd.read_csv(config.RAW / "samples" / sample, dtype={"RegionName": str})
    month_cols = [c for c in raw_z.columns if c[:4].isdigit()]
    cells = raw_z[month_cols].stack()
    cells = cells[cells.notna()]               # empty cells were removed at cleaning (DQ16 / DQ17)
    check("3 Rows vs raw", f"{measure} non-empty ZIP-month cells = raw DC rows", len(cells),
          fzm[col].count())
    check("3 Sums vs raw", f"sum of {measure} = raw DC rows", cells.sum(), fzm[col].sum(), tolerance=0.01)

# --- dim_zip Census attributes vs the raw ACS API response
acs_json = json.loads((config.RAW / "census" / f"acs5_{config.ACS_YEAR}_zcta.json").read_text())
acs_raw = pd.DataFrame(acs_json[1:], columns=acs_json[0])
acs_dc = acs_raw[acs_raw["zip code tabulation area"].str.startswith(config.DC_ZIP_PREFIX)]
check("3 Rows vs raw", "dim_zip ZIPs with Census data = raw DC ZCTAs", len(acs_dc),
      dims["dim_zip"]["in_census"].sum())
check("3 Sums vs raw", "sum of housing units in dim_zip = raw ACS B25001_001E (DC)",
      pd.to_numeric(acs_dc["B25001_001E"]).sum(), dims["dim_zip"]["housing_units"].sum())

# =====================================================================
# 4. Model rules
# =====================================================================
print("4. Model rules")
check("4 Model rules", "every calendar night is available or unavailable (never both or neither)",
      0, (fcn["nights_available"] + fcn["nights_unavailable"] != fcn["night_count"]).sum())
priced = fls["is_priced_snapshot"]
check("4 Model rules", "priced scrapes: every listing has a price_used (actual or imputed)",
      0, fls.loc[priced, "price_used"].isna().sum())
check("4 Model rules", "unpriced scrapes: no price_used (nothing invented)",
      0, fls.loc[~priced, "price_used"].notna().sum())
actual = fls["price_source"].eq("actual")
check("4 Model rules", "price_used equals price_actual wherever an actual price exists",
      0, (fls.loc[actual, "price_used"] != fls.loc[actual, "price_actual"]).sum())
check("4 Model rules", f"STR nights never exceed the {config.STR_NIGHT_CAP}-night cap",
      0, (fls["str_nights_capped"] > config.STR_NIGHT_CAP).sum())
check("4 Model rules", "listing_count is 1 on every snapshot row", len(fls), fls["listing_count"].sum())

# =====================================================================
# Write results
# =====================================================================
failed = [r for r in results if r["Result"] == "FAIL"]
lines = ["# Model validation results", "",
         "_Generated by `pipeline/04_validate.py`; rerun it after every model build._", "",
         f"**{len(results) - len(failed)} of {len(results)} checks passed.**", "",
         "| Group | Check | Expected | Actual | Result |", "|---|---|---|---|---|"]
lines += [f"| {r['Group']} | {r['Check']} | {r['Expected']} | {r['Actual']} | {r['Result']} |"
          for r in results]
used = [u for u in unknown_usage if u["rows_on_unknown"]]
lines += ["", "## Rows assigned to an Unknown (-1) member", ""]
lines += ([f"- {u['fact']}.{u['key']}: {u['rows_on_unknown']:,}" for u in used] if used
          else ["None: every fact row matched a real dimension member."])
(config.MODEL / "validation_results.md").write_text("\n".join(lines) + "\n")

print(f"\n{len(results) - len(failed)} of {len(results)} checks passed "
      f"-> data/model/validation_results.md")
if failed:
    sys.exit(f"{len(failed)} check(s) FAILED")
