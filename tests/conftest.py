"""A tiny hand-made star schema for known-answer tests.

Every expected number in the tests was worked out by hand from these rows; the arithmetic is
written out in tests/HAND_CALCULATIONS.md. The tables have the same columns as data/model/, so
the KPI functions cannot tell the difference.

Sample: 2 ZIPs, 6 listings in the latest scrape (2026-09-19), 5 in an earlier scrape,
12 calendar nights for 2 listings, and 2 months of Zillow data per ZIP.
"""
import numpy as np
import pandas as pd
import pytest

LATEST, EARLIER = 20260919, 20251225
NA = pd.NA


def _dim_date(keys):
    dates = pd.to_datetime([str(k) for k in keys], format="%Y%m%d")
    d = pd.DataFrame({"date_key": keys, "date": dates})
    d["year"], d["quarter"], d["month"] = d["date"].dt.year, d["date"].dt.quarter, d["date"].dt.month
    d["month_name"] = d["date"].dt.strftime("%b")
    d["month_start"] = d["date"].dt.to_period("M").dt.to_timestamp()
    d["day_of_week"] = d["date"].dt.day_of_week + 1
    d["day_name"] = d["date"].dt.strftime("%a")
    d["is_weekend"] = d["day_of_week"] >= 6
    return d


@pytest.fixture
def model():
    dim_zip = pd.DataFrame({"zip_key": [-1, 1, 2], "zip": ["Unknown", "20001", "20002"],
                            "housing_units": [np.nan, 2000, 4000]})
    dim_room_type = pd.DataFrame({"room_type_key": [-1, 1, 2],
                                  "room_type": ["Unknown", "Entire home/apt", "Private room"],
                                  "is_entire_home": [False, True, False]})
    dim_license_status = pd.DataFrame({"license_status_key": [-1, 1, 2, 3],
                                       "license_status": ["Unknown", "Exempt", "Licensed", "None"],
                                       "is_licensed": [False, False, True, False]})
    dim_host = pd.DataFrame({"host_key": [-1, 1, 2, 3], "host_id": ["Unknown", "h1", "h2", "h3"],
                             "host_type": ["Unknown", "Multi-listing host", "Single-listing host",
                                           "Single-listing host"]})

    # ---- latest scrape: 6 listings (L1-L6); prices for L3 and L6 were imputed
    latest = pd.DataFrame({
        "listing_key":        [1, 2, 3, 4, 5, 6],
        "zip_key":            [1, 1, 1, 2, 2, 2],
        "room_type_key":      [1, 1, 2, 1, 1, 1],
        "license_status_key": [2, 2, 3, 1, 2, 3],
        "host_key":           [1, 1, 2, 3, 1, 3],
        "is_str":             pd.array([True, True, True, True, False, NA], dtype="boolean"),
        "price_actual":       [200, 300, np.nan, 150, 400, np.nan],
        "price_used":         [200, 300, 100, 150, 400, 250],
        "price_source":       ["actual", "actual", "imputed", "actual", "actual", "imputed"],
        "est_booked_nights_l365d": [120, 60, 30, 90, 200, 0],
    })
    latest["snapshot_date_key"] = LATEST
    latest["is_priced_snapshot"] = True

    # ---- earlier scrape: L1-L5, no prices published
    earlier = latest[latest["listing_key"] <= 5].copy()
    earlier["snapshot_date_key"] = EARLIER
    earlier["is_priced_snapshot"] = False
    earlier[["price_actual", "price_used"]] = np.nan
    earlier["price_source"] = "not published"

    fls = pd.concat([latest, earlier], ignore_index=True)
    fls["listing_count"] = 1
    fls["str_nights_capped"] = np.minimum(fls["est_booked_nights_l365d"], 90)
    fls["str_revenue_capped"] = fls["price_used"] * fls["str_nights_capped"]

    # ---- calendar: L1 has 10 nights (9 booked/blocked), L4 has 2 nights (0 booked/blocked)
    nights = [  # listing_key, zip_key, night_date_key, unavailable
        *[(1, 1, 20270101 + i, 1) for i in range(5)],          # L1, Jan: 5 of 5 unavailable
        *[(1, 1, 20270201 + i, int(i < 4)) for i in range(5)], # L1, Feb: 4 of 5 unavailable
        (4, 2, 20270106, 0), (4, 2, 20270107, 0),              # L4, Jan: 0 of 2 unavailable
    ]
    fcn = pd.DataFrame(nights, columns=["listing_key", "zip_key", "night_date_key", "nights_unavailable"])
    fcn["room_type_key"] = 1
    fcn["night_count"] = 1
    fcn["nights_available"] = 1 - fcn["nights_unavailable"]

    # ---- Zillow: Oct 2025 and Oct 2026 for each ZIP
    fzm = pd.DataFrame({"zip_key": [1, 1, 2, 2],
                        "month_date_key": [20251001, 20261001, 20251001, 20261001],
                        "zori_monthly_rent": [2000, 2500, 2000, 2200],
                        "zhvi_home_value": [400000, 500000, 300000, 330000]})

    date_keys = sorted(set(fls["snapshot_date_key"]) | set(fcn["night_date_key"]) | set(fzm["month_date_key"]))
    return {"dim_zip": dim_zip, "dim_room_type": dim_room_type, "dim_license_status": dim_license_status,
            "dim_host": dim_host, "dim_date": _dim_date(date_keys),
            "fact_listing_snapshot": fls, "fact_calendar_night": fcn, "fact_zip_month_housing": fzm}


@pytest.fixture
def latest_listings(model):
    from kpi.kpis import listing_view
    lv = listing_view(model)
    return lv[lv["snapshot_date_key"] == LATEST]
