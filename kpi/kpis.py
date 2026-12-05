"""KPI logic for the DC short-term rental investment screen.

Plain pandas, NO Streamlit code: the dashboard, the pytest tests (tests/) and the memo audit
script all import these same functions, so a number is computed one way everywhere.

Rules every function follows
  * Rates and averages are computed from SUMMED numerators and denominators
    (sum(booked) / sum(nights)), never by averaging rates that were already computed.
  * Listing counts are a snapshot (semi-additive): they can be summed across ZIPs or room
    types, but never across scrape dates. Functions that count listings refuse mixed dates.
  * Zillow indexes (ZORI rent, ZHVI value) are levels, not flows: use one month, never a sum.
  * Empty input returns NaN (not an error), so the dashboard can show "no data".

Each KPI's definition, formula, additivity and test are listed in kpi_dictionary.md.
"""
from pathlib import Path

import numpy as np
import pandas as pd

STR_NIGHT_CAP = 90           # DC cap on whole-home vacation-rental nights per year
MODEL_DIR = Path(__file__).resolve().parent.parent / "data" / "model"


# =====================================================================
# Loading and joining the model (used by the app and the audit script)
# =====================================================================
def load_model(model_dir=MODEL_DIR):
    """Read every dimension and fact table into a dict of DataFrames."""
    model_dir = Path(model_dir)
    return {p.stem: pd.read_parquet(p) for p in sorted(model_dir.glob("*.parquet"))}


def listing_view(model):
    """fact_listing_snapshot joined to its dimensions (one row per listing per scrape)."""
    f = model["fact_listing_snapshot"]
    return (f.merge(model["dim_zip"][["zip_key", "zip", "housing_units"]], on="zip_key", how="left")
             .merge(model["dim_room_type"], on="room_type_key", how="left")
             .merge(model["dim_license_status"], on="license_status_key", how="left")
             .merge(model["dim_host"][["host_key", "host_type"]], on="host_key", how="left"))


def calendar_view(model):
    """fact_calendar_night joined to ZIP, room type and night date (one row per listing-night)."""
    d = model["dim_date"][["date_key", "date", "month", "month_name", "day_of_week", "day_name",
                           "is_weekend"]].rename(columns={"date_key": "night_date_key"})
    return (model["fact_calendar_night"]
            .merge(model["dim_zip"][["zip_key", "zip"]], on="zip_key", how="left")
            .merge(model["dim_room_type"], on="room_type_key", how="left")
            .merge(d, on="night_date_key", how="left"))


def housing_view(model):
    """fact_zip_month_housing joined to ZIP and month."""
    d = model["dim_date"][["date_key", "date"]].rename(columns={"date_key": "month_date_key",
                                                                "date": "month"})
    return (model["fact_zip_month_housing"]
            .merge(model["dim_zip"][["zip_key", "zip"]], on="zip_key", how="left")
            .merge(d, on="month_date_key", how="left"))


# =====================================================================
# Helpers
# =====================================================================
def ratio(numerator, denominator):
    """numerator / denominator, or NaN when the denominator is 0 or missing."""
    if denominator is None or pd.isna(denominator) or denominator == 0:
        return np.nan
    return float(numerator) / float(denominator)


def _one_snapshot(df):
    dates = df["snapshot_date_key"].unique()
    if len(dates) > 1:
        raise ValueError("Listing counts are semi-additive: filter to ONE snapshot_date_key first "
                         f"(got {len(dates)} scrape dates).")


def _is_true(series):
    """Nullable boolean -> plain bool, treating unknown (NA) as False."""
    return series.astype("boolean").fillna(False).astype(bool)


# =====================================================================
# Supply and saturation  (business question 3)
# =====================================================================
def active_listings(listings):
    """KPI 1 - Number of listings in one scrape. Semi-additive (not across dates)."""
    if listings.empty:
        return 0
    _one_snapshot(listings)
    return int(listings["listing_count"].sum())


def str_share(listings):
    """KPI 2 - Share of listings that are short-term rentals (minimum stay <= 30 nights).
    Listings whose STR status is unknown stay in the denominator."""
    if listings.empty:
        return np.nan
    _one_snapshot(listings)
    return ratio(_is_true(listings["is_str"]).sum(), listings["listing_count"].sum())


def listings_per_1000_units(listing_count, housing_units):
    """KPI 3 - STR listings per 1,000 housing units (Census). Non-additive ratio."""
    return ratio(listing_count * 1000, housing_units)


def listing_growth(count_start, count_end):
    """KPI 4 - Percent change in listings between two complete scrapes. Non-additive."""
    return ratio(count_end - count_start, count_start)


# =====================================================================
# Price  (business questions 1 and 4)
# =====================================================================
def median_nightly_price(listings):
    """KPI 5 - Median nightly price (actual or imputed) in the priced scrapes. Non-additive."""
    priced = listings.loc[listings["price_used"].notna(), "price_used"]
    return float(priced.median()) if len(priced) else np.nan


def average_daily_rate(listings):
    """KPI 6 - Average nightly price = sum(price) / number of priced listings. Non-additive."""
    priced = listings["price_used"].dropna()
    return ratio(priced.sum(), len(priced))


def imputed_price_share(listings):
    """KPI 7 - Share of priced-scrape listings whose price was imputed (data coverage)."""
    priced = listings[listings["is_priced_snapshot"]]
    return ratio(priced["price_source"].eq("imputed").sum(), len(priced))


# =====================================================================
# STR vs. long-term rent and yield  (business questions 1 and 2)
# =====================================================================
def ltr_annual_rent(zori_monthly_rent):
    """KPI 8 - A year of long-term rent = latest ZORI x 12. ZORI is a level: one month only."""
    return float(zori_monthly_rent) * 12 if pd.notna(zori_monthly_rent) else np.nan


def str_revenue_at_cap(nightly_price, nights=STR_NIGHT_CAP):
    """KPI 9 - STR gross revenue if all 90 allowed nights are booked at the typical price."""
    return float(nightly_price) * nights if pd.notna(nightly_price) else np.nan


def break_even_nightly_rate(annual_rent, nights=STR_NIGHT_CAP):
    """KPI 10 - Nightly price at which 90 STR nights earn as much as a year of rent."""
    return ratio(annual_rent, nights)


def str_minus_ltr(str_revenue, annual_rent):
    """KPI 11 - STR revenue at the cap minus a year of rent. Positive = STR wins."""
    if pd.isna(str_revenue) or pd.isna(annual_rent):
        return np.nan
    return float(str_revenue) - float(annual_rent)


def gross_yield(annual_revenue, home_value):
    """KPI 12 - Gross yield = annual revenue / typical home value (ZHVI). Non-additive."""
    return ratio(annual_revenue, home_value)


def achieved_str_revenue(listings):
    """KPI 13 - Average STR revenue a listing actually earned under the cap:
    sum(price x min(90, booked nights)) / number of listings. Non-additive (numerator additive)."""
    priced = listings[listings["str_revenue_capped"].notna()]
    return ratio(priced["str_revenue_capped"].sum(), priced["listing_count"].sum())


def share_reaching_cap(listings, nights=STR_NIGHT_CAP):
    """KPI 14 - Share of listings booked at least 90 nights in the last year (can fill the cap)."""
    if listings.empty:
        return np.nan
    return ratio((listings["est_booked_nights_l365d"] >= nights).sum(), listings["listing_count"].sum())


def rent_change(rent_start, rent_end):
    """KPI 15 - Percent change in ZORI rent between two months (e.g. 12 months apart)."""
    if pd.isna(rent_start) or pd.isna(rent_end):
        return np.nan
    return ratio(rent_end - rent_start, rent_start)


# =====================================================================
# Licensing, host type and demand  (business questions 4 and 5)
# =====================================================================
def licensed_share(listings):
    """KPI 16 - Share of listings showing a DC license number. Non-additive."""
    if listings.empty:
        return np.nan
    _one_snapshot(listings)
    return ratio(_is_true(listings["is_licensed"]).sum(), listings["listing_count"].sum())


def multi_listing_host_share(listings):
    """KPI 17 - Share of listings run by hosts with more than one listing. Non-additive."""
    if listings.empty:
        return np.nan
    _one_snapshot(listings)
    return ratio(listings["host_type"].eq("Multi-listing host").sum(), listings["listing_count"].sum())


def nights_unavailable(nights):
    """KPI 18 - Future nights already booked or blocked. Fully additive."""
    return int(nights["nights_unavailable"].sum())


def calendar_occupancy(nights):
    """KPI 19 - Share of future nights booked or blocked = sum(unavailable) / sum(nights).
    Non-additive: always computed from summed nights, never by averaging listing rates."""
    return ratio(nights["nights_unavailable"].sum(), nights["night_count"].sum())


def occupancy_by(nights, by):
    """KPI 19 by month, weekday, ZIP, ...: each group's rate from its own summed nights."""
    g = nights.groupby(by, observed=True)[["nights_unavailable", "night_count"]].sum()
    g["occupancy"] = g["nights_unavailable"] / g["night_count"]
    return g.reset_index()


# =====================================================================
# ZIP scorecard: the STR-vs-LTR answer for every ZIP (dashboard + memo)
# =====================================================================
def zip_scorecard(model, snapshot_date_key, entire_home_str_only=True, listings=None,
                  nights=STR_NIGHT_CAP):
    """One row per ZIP: typical price, 90-night STR revenue, a year of rent, break-even rate,
    gap, yields and saturation, all from the KPI functions above.

    listings: optional listing_view() rows that are already filtered (the dashboard passes its
    slicer selection); default is every listing. nights: STR nights booked per year (default
    the 90-night cap; the dashboard's sensitivity slider can lower it)."""
    lv = listing_view(model) if listings is None else listings
    lv = lv[lv["snapshot_date_key"] == snapshot_date_key]
    if entire_home_str_only:
        lv = lv[_is_true(lv["is_str"]) & lv["room_type"].eq("Entire home/apt")]
    hv = housing_view(model)
    latest = (hv.sort_values("month_date_key").groupby("zip")
                .agg(zori=("zori_monthly_rent", "last"), zhvi=("zhvi_home_value", "last")))
    zips = model["dim_zip"].set_index("zip")

    rows = []
    for z, grp in lv.groupby("zip"):
        price = median_nightly_price(grp)
        rent = ltr_annual_rent(latest["zori"].get(z, np.nan))
        value = latest["zhvi"].get(z, np.nan)
        str_rev = str_revenue_at_cap(price, nights)
        rows.append({
            "zip": z,
            "listings": active_listings(grp),
            "listings_per_1000_units": listings_per_1000_units(active_listings(grp),
                                                               zips["housing_units"].get(z, np.nan)),
            "median_nightly_price": price,
            "imputed_price_share": imputed_price_share(grp),
            "str_revenue_at_cap": str_rev,
            "ltr_annual_rent": rent,
            "break_even_nightly_rate": break_even_nightly_rate(rent, nights),
            "str_minus_ltr": str_minus_ltr(str_rev, rent),
            "str_gross_yield": gross_yield(str_rev, value),
            "ltr_gross_yield": gross_yield(rent, value),
            "share_reaching_cap": share_reaching_cap(grp),
        })
    return pd.DataFrame(rows)
