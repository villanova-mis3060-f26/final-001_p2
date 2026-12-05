"""Dashboard slicers and summaries, in plain pandas (NO Streamlit code).

The Streamlit app (streamlit_app.py and app_pages/) only draws widgets and charts. Everything
that decides WHICH rows a page uses lives here, so it can be tested with pytest
(tests/test_filters.py) the same way as the KPIs in kpis.py.

Rules
  * A filter value of None or an empty list means "no filter" (all values).
  * Filters never change a KPI's formula: pages filter rows here, then call kpis.py.
  * The calendar is pre-summed to listing x month x weekday. Its counts are additive, so
    any rate computed from the summary equals the rate from the 2.5 million raw rows.
"""
from dataclasses import dataclass, field

import pandas as pd

from kpi import kpis as k

LATEST_SCRAPE = 20260919                 # the only scrape with a calendar
PRICED_SCRAPES = [20260624, 20260919]    # Inside Airbnb published prices only for these
INCOMPLETE_SCRAPES = [20260327]          # DQ04: about half the listings
FIRST_COMPLETE_SCRAPE = 20251225


@dataclass
class Filters:
    """The sidebar selection shared by every page."""
    snapshot_date_key: int = LATEST_SCRAPE
    zips: list = field(default_factory=list)
    room_types: list = field(default_factory=list)
    license_statuses: list = field(default_factory=list)
    host_types: list = field(default_factory=list)
    str_only: bool = False


def scrape_label(key):
    """20260919 -> '2026-09-19' plus a note on what the scrape lacks."""
    s = str(key)
    label = f"{s[:4]}-{s[4:6]}-{s[6:]}"
    if key in INCOMPLETE_SCRAPES:
        return label + " (incomplete, no prices)"
    if key not in PRICED_SCRAPES:
        return label + " (no prices)"
    return label + (" (latest)" if key == LATEST_SCRAPE else "")


def _keep(df, column, values):
    return df if not values else df[df[column].isin(values)]


# =====================================================================
# Listings
# =====================================================================
def listing_frame(model):
    """listing_view() plus the listing attributes the drill-down table shows."""
    lv = k.listing_view(model)
    extra = model["dim_listing"][["listing_key", "listing_id", "neighbourhood", "property_type",
                                  "bedrooms", "accommodates", "latitude", "longitude"]]
    return lv.merge(extra, on="listing_key", how="left")


def filter_listings(lv, f, all_scrapes=False, apply_room_and_str=True):
    """Apply the sidebar filters to listing rows.

    all_scrapes=True keeps every scrape date (for trend charts); otherwise only f's scrape.
    apply_room_and_str=False ignores the room-type and STR-only slicers (the ZIP scorecard has
    its own fixed definition: entire-home STRs)."""
    out = lv if all_scrapes else lv[lv["snapshot_date_key"] == f.snapshot_date_key]
    out = _keep(out, "zip", f.zips)
    out = _keep(out, "license_status", f.license_statuses)
    out = _keep(out, "host_type", f.host_types)
    if apply_room_and_str:
        out = _keep(out, "room_type", f.room_types)
        if f.str_only:
            out = out[out["is_str"].astype("boolean").fillna(False).astype(bool)]
    return out


def listings_by_scrape(lv_all):
    """KPI 1 for each scrape date separately (listing counts are never added across dates)."""
    rows = [{"snapshot_date_key": d, "scrape": scrape_label(d),
             "listings": k.active_listings(g),
             "complete": d not in INCOMPLETE_SCRAPES}
            for d, g in lv_all.groupby("snapshot_date_key")]
    return pd.DataFrame(rows, columns=["snapshot_date_key", "scrape", "listings", "complete"])


def saturation_by_zip(listings, dim_zip):
    """KPI 3 by ZIP for one scrape: listings per 1,000 ACS housing units."""
    if listings.empty:
        return pd.DataFrame(columns=["zip", "listings", "housing_units", "listings_per_1000_units"])
    counts = listings.groupby("zip")["listing_count"].sum().rename("listings").reset_index()
    out = counts.merge(dim_zip[["zip", "housing_units"]], on="zip", how="left")
    out["listings_per_1000_units"] = [k.listings_per_1000_units(n, h)
                                      for n, h in zip(out["listings"], out["housing_units"])]
    return out.sort_values("listings_per_1000_units", ascending=False, na_position="last")


def overall_saturation(listings, dim_zip):
    """KPI 3 for the whole selection: listings in ZIPs with housing x 1,000 / their housing units."""
    z = dim_zip[dim_zip["has_housing"] & dim_zip["zip"].isin(listings["zip"].unique())]
    n = listings.loc[listings["zip"].isin(z["zip"]), "listing_count"].sum()
    return k.listings_per_1000_units(n, z["housing_units"].sum())


def compare_groups(listings, by, nights=None):
    """Q4 comparison: KPIs 1, 5, 6, 13, 14 (and 19 when calendar nights are given) per group.
    Every group's value comes from its own rows, never from averaging other groups' rates."""
    total = listings["listing_count"].sum()
    rows = []
    for name, g in listings.groupby(by, observed=True):
        priced = g[g["is_priced_snapshot"]]
        row = {by: name,
               "listings": int(g["listing_count"].sum()),
               "share_of_listings": k.ratio(g["listing_count"].sum(), total),
               "median_nightly_price": k.median_nightly_price(priced),
               "average_daily_rate": k.average_daily_rate(priced),
               "achieved_str_revenue": k.achieved_str_revenue(priced),
               "share_reaching_cap": k.share_reaching_cap(g)}
        if nights is not None:
            row["calendar_occupancy"] = k.calendar_occupancy(nights[nights[by] == name])
        rows.append(row)
    return pd.DataFrame(rows)


def share_by_scrape(lv_all, kpi_fn):
    """A one-scrape share KPI (e.g. licensed_share) computed separately for each scrape."""
    return pd.DataFrame([{"snapshot_date_key": d, "scrape": scrape_label(d), "value": kpi_fn(g)}
                         for d, g in lv_all.groupby("snapshot_date_key")])


# =====================================================================
# Calendar (forward availability from the 2026-09-19 scrape)
# =====================================================================
CAL_KEYS = ["listing_key", "zip_key", "room_type_key", "license_status_key", "host_key",
            "is_str_listing", "night_date_key"]


def calendar_summary(model):
    """Sum fact_calendar_night to listing x month x weekday and attach the slicer attributes.
    Additive counts only, so occupancy from this table equals occupancy from the raw rows."""
    f = model["fact_calendar_night"]
    d = model["dim_date"][["date_key", "month", "month_name", "day_of_week", "day_name",
                           "is_weekend"]].rename(columns={"date_key": "night_date_key"})
    f = f.merge(d, on="night_date_key", how="left")
    keys = [c for c in CAL_KEYS if c != "night_date_key"] + ["month", "month_name",
                                                             "day_of_week", "day_name", "is_weekend"]
    s = (f.groupby(keys, dropna=False, observed=True)[["nights_unavailable", "night_count"]]
          .sum().reset_index())
    return (s.merge(model["dim_zip"][["zip_key", "zip"]], on="zip_key", how="left")
             .merge(model["dim_room_type"], on="room_type_key", how="left")
             .merge(model["dim_license_status"], on="license_status_key", how="left")
             .merge(model["dim_host"][["host_key", "host_type"]], on="host_key", how="left"))


def filter_calendar(cal, f):
    """Apply the sidebar filters (except scrape date: the calendar is from 2026-09-19 only)."""
    out = _keep(cal, "zip", f.zips)
    out = _keep(out, "room_type", f.room_types)
    out = _keep(out, "license_status", f.license_statuses)
    out = _keep(out, "host_type", f.host_types)
    if f.str_only:
        out = out[out["is_str_listing"].astype("boolean").fillna(False).astype(bool)]
    return out


# =====================================================================
# Zillow (rent and home value)
# =====================================================================
def zip_housing_history(model, zip_code):
    """Monthly ZORI and ZHVI for one ZIP (levels: read one month at a time, never summed)."""
    hv = k.housing_view(model)
    return hv[hv["zip"] == zip_code].sort_values("month")[["month", "zori_monthly_rent",
                                                           "zhvi_home_value"]]


def rent_change_12m(history):
    """KPI 15 for the latest ZORI month vs. the same month a year earlier."""
    r = history.dropna(subset=["zori_monthly_rent"])
    if r.empty:
        return float("nan"), None, None
    end = r.iloc[-1]
    start_month = end["month"] - pd.DateOffset(years=1)
    start = r[r["month"] == start_month]
    if start.empty:
        return float("nan"), None, end["month"]
    return (k.rent_change(start["zori_monthly_rent"].iloc[0], end["zori_monthly_rent"]),
            start_month, end["month"])
