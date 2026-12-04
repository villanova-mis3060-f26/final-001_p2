"""Stage 3: build the star schema (dimensions + facts) from the clean tables.

Reads data/clean/*.parquet (output of 02_clean.py) and writes to data/model/:

  Dimensions (integer surrogate keys; key -1 is the "Unknown" row in every dimension)
    dim_date.parquet            one calendar day, 2000-01-01 to 2027-12-31 (key = YYYYMMDD)
    dim_zip.parquet             one DC ZIP / ZCTA; CONFORMED: shared by Inside Airbnb, Zillow and Census
    dim_listing.parquet         one Airbnb listing (latest known attributes)
    dim_host.parquet            one Airbnb host (latest known attributes)
    dim_room_type.parquet       one room type (Entire home/apt, Private room, ...)
    dim_license_status.parquet  one license status (Licensed, Exempt, None, ...)

  Facts
    fact_listing_snapshot.parquet    one row per Airbnb listing per quarterly scrape date
    fact_calendar_night.parquet      one row per listing per future night, as of the latest scrape
    fact_zip_month_housing.parquet   one row per DC ZIP per month (Zillow rent and home-value indexes)

  model_row_counts.csv   rows in every table, and clean rows -> fact rows
  model_build_log.md     model-stage decisions with counts (price imputation, unknown keys)

Run from the repository folder:  python pipeline/03_build_model.py
"""
import numpy as np
import pandas as pd

import config

config.MODEL.mkdir(parents=True, exist_ok=True)
UNK = config.UNKNOWN_KEY
decisions = []   # model-stage decisions -> model_build_log.md


def log_decision(topic, decision, rows):
    decisions.append({"ID": f"MD{len(decisions) + 1:02d}", "Topic": topic,
                      "Decision": decision, "Rows affected": f"{int(rows):,}"})
    print(f"  MD{len(decisions):02d} {topic}: {int(rows):,} rows")


def add_surrogate_key(df, natural_key, key_name, unknown_row):
    """Number the rows 1..n in natural-key order and add an Unknown row with key -1."""
    df = df.sort_values(natural_key).reset_index(drop=True)
    df.insert(0, key_name, np.arange(1, len(df) + 1, dtype="int64"))
    unknown = pd.DataFrame([{key_name: UNK, **unknown_row}])
    return pd.concat([unknown, df], ignore_index=True)


def lookup(values, dim, natural_key, key_name):
    """Natural key -> surrogate key; anything not found gets the Unknown key (-1)."""
    mapping = dict(zip(dim[natural_key], dim[key_name]))
    return values.map(mapping).fillna(UNK).astype("int64")


def date_key(dates):
    """datetime -> integer YYYYMMDD (the dim_date key)."""
    return (dates.dt.year * 10000 + dates.dt.month * 100 + dates.dt.day).astype("int64")


def bedroom_group(bedrooms):
    groups = pd.cut(bedrooms, bins=[-0.5, 0.5, 1.5, 2.5, 3.5, np.inf],
                    labels=["Studio", "1", "2", "3", "4+"]).astype("object")
    return groups.where(bedrooms.notna(), "Unknown")


# =====================================================================
# Load clean tables
# =====================================================================
print("Loading clean tables")
lst = pd.read_parquet(config.CLEAN / "listings_snapshot.parquet")
cal = pd.read_parquet(config.CLEAN / "calendar_night.parquet")
housing = pd.read_parquet(config.CLEAN / "zip_month_housing.parquet")
acs = pd.read_parquet(config.CLEAN / "acs_zcta.parquet")
for name, df in [("listings_snapshot", lst), ("calendar_night", cal),
                 ("zip_month_housing", housing), ("acs_zcta", acs)]:
    print(f"  {name}: {len(df):,} rows")

lst["bedroom_group"] = bedroom_group(lst["bedrooms"])
latest_date = pd.Timestamp(config.AIRBNB_LATEST)

# =====================================================================
# dim_date: one row per day; key = YYYYMMDD
# =====================================================================
days = pd.DataFrame({"date": pd.date_range(config.DATE_START, config.DATE_END, freq="D")})
days["date_key"] = date_key(days["date"])
days["year"] = days["date"].dt.year
days["quarter"] = days["date"].dt.quarter
days["month"] = days["date"].dt.month
days["month_name"] = days["date"].dt.strftime("%b")
days["month_start"] = days["date"].dt.to_period("M").dt.to_timestamp()
days["day_of_week"] = days["date"].dt.day_of_week + 1           # 1 = Monday ... 7 = Sunday
days["day_name"] = days["date"].dt.strftime("%a")
days["is_weekend"] = days["day_of_week"] >= 6
dim_date = pd.concat([pd.DataFrame([{"date_key": UNK, "date": pd.NaT, "month_name": "Unknown",
                                     "day_name": "Unknown", "is_weekend": False}]),
                      days[["date_key", "date", "year", "quarter", "month", "month_name",
                            "month_start", "day_of_week", "day_name", "is_weekend"]]],
                     ignore_index=True)

# =====================================================================
# dim_zip (CONFORMED): union of ZIPs from all three publishers
# =====================================================================
zips_airbnb = set(lst["zip"]) - {"Unknown"}
zips_zillow = set(housing["zip"])
zips_census = set(acs["zip"])
zip_df = pd.DataFrame({"zip": sorted(zips_airbnb | zips_zillow | zips_census)})
zip_df["in_airbnb"] = zip_df["zip"].isin(zips_airbnb)
zip_df["in_zillow"] = zip_df["zip"].isin(zips_zillow)
zip_df["in_census"] = zip_df["zip"].isin(zips_census)
zip_df = zip_df.merge(acs.drop(columns=["zcta_name"]), on="zip", how="left")
zip_df["has_housing"] = zip_df["has_housing"].fillna(False).astype(bool)
dim_zip = add_surrogate_key(zip_df, "zip", "zip_key",
                            {"zip": "Unknown", "in_airbnb": False, "in_zillow": False,
                             "in_census": False, "has_housing": False})

# =====================================================================
# Small dimensions: room type, license status
# =====================================================================
dim_room_type = add_surrogate_key(pd.DataFrame({"room_type": sorted(lst["room_type"].dropna().unique())}),
                                  "room_type", "room_type_key", {"room_type": "Unknown"})
dim_room_type["is_entire_home"] = dim_room_type["room_type"].eq("Entire home/apt")

dim_license_status = add_surrogate_key(
    pd.DataFrame({"license_status": sorted(lst["license_status"].dropna().unique())}),
    "license_status", "license_status_key", {"license_status": "Unknown"})
dim_license_status["is_licensed"] = dim_license_status["license_status"].eq("Licensed")

# =====================================================================
# dim_host and dim_listing: latest known attributes (type 1: overwrite)
# =====================================================================
latest_first = lst.sort_values("snapshot_date", ascending=False)

host = latest_first.drop_duplicates("host_id")[["host_id", "host_is_superhost",
                                                "calculated_host_listings_count"]]
host = host.rename(columns={"host_is_superhost": "is_superhost",
                            "calculated_host_listings_count": "host_listings_count"})
host["host_type"] = np.where(host["host_listings_count"] > 1, "Multi-listing host", "Single-listing host")
host["is_superhost"] = host["is_superhost"].astype("boolean")
dim_host = add_surrogate_key(host.dropna(subset=["host_id"]), "host_id", "host_key",
                             {"host_id": "Unknown", "host_type": "Unknown"})

first_seen = lst.groupby("listing_id")["snapshot_date"].agg(first_seen="min", last_seen="max",
                                                            snapshots_seen="nunique")
listing = (latest_first.drop_duplicates("listing_id")
           [["listing_id", "neighbourhood_cleansed", "property_type", "accommodates", "bedrooms",
             "bedroom_group", "beds", "latitude", "longitude"]]
           .rename(columns={"neighbourhood_cleansed": "neighbourhood"})
           .merge(first_seen, on="listing_id"))
listing["in_latest_snapshot"] = listing["last_seen"].eq(latest_date)
dim_listing = add_surrogate_key(listing, "listing_id", "listing_key",
                                {"listing_id": "Unknown", "neighbourhood": "Unknown",
                                 "property_type": "Unknown", "bedroom_group": "Unknown"})

# =====================================================================
# Price imputation (M2 feedback priority 2)
# Inside Airbnb removed price from the 2025-12-25 and 2026-03-27 scrapes. In the two priced
# scrapes a blank price is filled with the median actual price of similar listings in the same
# scrape, using the most specific peer group that has at least IMPUTE_MIN_GROUP priced listings.
# =====================================================================
print("Price imputation")
priced_dates = pd.to_datetime(config.PRICED_SNAPSHOTS)
lst["is_priced_snapshot"] = lst["snapshot_date"].isin(priced_dates)

unpriced_n = (~lst["is_priced_snapshot"]).sum()
actual_in_unpriced = lst.loc[~lst["is_priced_snapshot"], "price"].notna().sum()
assert actual_in_unpriced == 0, "an 'unpriced' snapshot has prices: update PRICED_SNAPSHOTS in config.py"

lst["price_used"] = lst["price"].astype("float64")
lst["price_source"] = np.where(lst["price"].notna(), "actual",
                               np.where(lst["is_priced_snapshot"], "missing", "not published"))
lst["price_impute_level"] = None

peer_levels = [
    ("ZIP + room type + bedrooms", ["snapshot_date", "zip", "room_type", "bedroom_group"]),
    ("ZIP + room type", ["snapshot_date", "zip", "room_type"]),
    ("room type", ["snapshot_date", "room_type"]),
    ("all listings", ["snapshot_date"]),
]
priced_rows = lst[lst["is_priced_snapshot"] & lst["price"].notna()]
for i, (level_name, cols) in enumerate(peer_levels):
    todo = lst["price_source"].eq("missing")
    if not todo.any():
        break
    peers = priced_rows.groupby(cols)["price"].agg(peer_median="median", peer_n="size").reset_index()
    if i < len(peer_levels) - 1:                       # last level accepts any group size
        peers = peers[peers["peer_n"] >= config.IMPUTE_MIN_GROUP]
    filled = lst.loc[todo, cols].merge(peers, on=cols, how="left")["peer_median"].to_numpy()
    ok = ~np.isnan(filled)
    idx = lst.index[todo][ok]
    lst.loc[idx, "price_used"] = filled[ok]
    lst.loc[idx, "price_source"] = "imputed"
    lst.loc[idx, "price_impute_level"] = level_name
    print(f"  {level_name}: {ok.sum():,} prices imputed")

imputed = lst["price_source"].eq("imputed")
by_level = lst.loc[imputed, "price_impute_level"].value_counts()
log_decision("Nightly price: blank in the two priced scrapes",
             "Imputed with the median actual price of similar listings in the same scrape "
             f"(peer group needs {config.IMPUTE_MIN_GROUP}+ priced listings; most specific first): "
             + ", ".join(f"{k} {v:,}" for k, v in by_level.items())
             + ". Flagged price_source = 'imputed'; actual price kept in price_actual",
             imputed.sum())
log_decision("Nightly price: not published in the 2025-12-25 and 2026-03-27 scrapes",
             "Not imputed (no prices in the same scrape to borrow from). price_source = "
             "'not published'; these scrapes are used for listing counts and saturation only",
             unpriced_n)
assert lst.loc[lst["is_priced_snapshot"], "price_used"].notna().all()

# STR revenue under the DC 90-night cap: price x min(90, nights booked in the last 12 months)
lst["str_nights_capped"] = np.minimum(lst["estimated_occupancy_l365d"], config.STR_NIGHT_CAP)
lst["str_revenue_capped"] = lst["price_used"] * lst["str_nights_capped"]
log_decision(f"STR revenue under the DC {config.STR_NIGHT_CAP}-night cap",
             f"str_revenue_capped = price_used x min({config.STR_NIGHT_CAP}, estimated_occupancy_l365d); "
             "computed for the two priced scrapes only (null elsewhere)",
             lst["str_revenue_capped"].notna().sum())

# =====================================================================
# fact_listing_snapshot: one row per listing per scrape date
# =====================================================================
print("Facts")
fls = pd.DataFrame({
    "listing_key": lookup(lst["listing_id"], dim_listing, "listing_id", "listing_key"),
    "host_key": lookup(lst["host_id"], dim_host, "host_id", "host_key"),
    "zip_key": lookup(lst["zip"], dim_zip, "zip", "zip_key"),
    "snapshot_date_key": date_key(lst["snapshot_date"]),
    "room_type_key": lookup(lst["room_type"], dim_room_type, "room_type", "room_type_key"),
    "license_status_key": lookup(lst["license_status"], dim_license_status,
                                 "license_status", "license_status_key"),
    # flags (degenerate dimensions)
    "is_str": lst["is_str"],
    "is_complete_snapshot": lst["is_complete_snapshot"],
    "is_priced_snapshot": lst["is_priced_snapshot"],
    "zip_match": lst["zip_match"],
    "price_source": lst["price_source"],
    "price_impute_level": lst["price_impute_level"],
    "bedroom_group": lst["bedroom_group"],
    # measures
    "listing_count": 1,
    "price_actual": lst["price"].astype("float64"),
    "price_used": lst["price_used"],
    "minimum_nights": lst["minimum_nights"],
    "availability_30": lst["availability_30"],
    "availability_365": lst["availability_365"],
    "est_booked_nights_l365d": lst["estimated_occupancy_l365d"],
    "ia_est_revenue_l365d": lst["estimated_revenue_l365d"],
    "str_nights_capped": lst["str_nights_capped"],
    "str_revenue_capped": lst["str_revenue_capped"],
    "number_of_reviews_ltm": lst["number_of_reviews_ltm"],
    "review_scores_rating": lst["review_scores_rating"],
    "host_listings_count": lst["calculated_host_listings_count"],
})

# =====================================================================
# fact_calendar_night: one row per listing per future night (latest scrape)
# Listing attributes (ZIP, room type, license) come from the same scrape as the calendar.
# =====================================================================
latest = lst[lst["snapshot_date"].eq(latest_date)][["listing_id", "host_id", "zip", "room_type",
                                                     "license_status", "is_str"]]
cal = cal.merge(latest, on="listing_id", how="left", validate="many_to_one")
fcn = pd.DataFrame({
    "listing_key": lookup(cal["listing_id"], dim_listing, "listing_id", "listing_key"),
    "host_key": lookup(cal["host_id"], dim_host, "host_id", "host_key"),
    "zip_key": lookup(cal["zip"], dim_zip, "zip", "zip_key"),
    "night_date_key": date_key(cal["date"]),
    "snapshot_date_key": int(latest_date.strftime("%Y%m%d")),
    "room_type_key": lookup(cal["room_type"], dim_room_type, "room_type", "room_type_key"),
    "license_status_key": lookup(cal["license_status"], dim_license_status,
                                 "license_status", "license_status_key"),
    "is_str_listing": cal["is_str"],
    "night_count": 1,
    "nights_available": cal["available"].astype("int8"),
    "nights_unavailable": (~cal["available"]).astype("int8"),   # booked OR blocked by the host
    "minimum_nights": cal["minimum_nights"],
})

# =====================================================================
# fact_zip_month_housing: one row per ZIP per month (Zillow)
# =====================================================================
fzm = pd.DataFrame({
    "zip_key": lookup(housing["zip"], dim_zip, "zip", "zip_key"),
    "month_date_key": date_key(housing["month"]),
    "zori_monthly_rent": housing["zori"],
    "zhvi_home_value": housing["zhvi"],
})

# =====================================================================
# Unknown keys used (should be zero or explained)
# =====================================================================
for fact_name, fact in [("fact_listing_snapshot", fls), ("fact_calendar_night", fcn),
                        ("fact_zip_month_housing", fzm)]:
    for col in [c for c in fact.columns if c.endswith("_key")]:
        n_unknown = (fact[col] == UNK).sum()
        if n_unknown:
            log_decision(f"{fact_name}.{col} not found in its dimension",
                         "Assigned to the Unknown member (key -1); kept in the fact", n_unknown)

# =====================================================================
# Write
# =====================================================================
tables = {"dim_date": dim_date, "dim_zip": dim_zip, "dim_listing": dim_listing, "dim_host": dim_host,
          "dim_room_type": dim_room_type, "dim_license_status": dim_license_status,
          "fact_listing_snapshot": fls, "fact_calendar_night": fcn, "fact_zip_month_housing": fzm}
source_rows = {"fact_listing_snapshot": len(lst), "fact_calendar_night": len(cal),
               "fact_zip_month_housing": len(housing)}
counts = []
for name, df in tables.items():
    df.to_parquet(config.MODEL / f"{name}.parquet", index=False)
    counts.append({"table": name, "rows": len(df), "clean_source_rows": source_rows.get(name, "")})
    print(f"  {name}: {len(df):,} rows")
pd.DataFrame(counts).to_csv(config.MODEL / "model_row_counts.csv", index=False)

# Price coverage by ZIP in the latest scrape (for the dashboard's About page)
latest_fls = fls[fls["snapshot_date_key"].eq(int(latest_date.strftime("%Y%m%d")))]
coverage = (latest_fls.assign(actual=latest_fls["price_source"].eq("actual"))
            .groupby("zip_key").agg(listings=("listing_count", "sum"), actual_price=("actual", "sum"))
            .reset_index().merge(dim_zip[["zip_key", "zip"]], on="zip_key"))
coverage["actual_price_share"] = coverage["actual_price"] / coverage["listings"]
coverage[["zip", "listings", "actual_price", "actual_price_share"]].to_csv(
    config.MODEL / "price_coverage_by_zip.csv", index=False)

lines = ["# Model build log", "",
         "_Generated by `pipeline/03_build_model.py`; every count comes from the latest run._", "",
         "| ID | Topic | Decision | Rows affected |", "|---|---|---|---|"]
lines += [f"| {d['ID']} | {d['Topic']} | {d['Decision']} | {d['Rows affected']} |" for d in decisions]
lines += ["", "## Table sizes", "", "| table | rows | clean source rows |", "|---|---|---|"]
lines += [f"| {c['table']} | {c['rows']:,} | "
          f"{c['clean_source_rows']:,} |" if c["clean_source_rows"] != "" else
          f"| {c['table']} | {c['rows']:,} | |" for c in counts]
(config.MODEL / "model_build_log.md").write_text("\n".join(lines) + "\n")
print("Done: data/model/")
