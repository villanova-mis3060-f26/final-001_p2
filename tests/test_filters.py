"""Tests for the dashboard's slicer logic (kpi/filters.py), on the same hand-made sample as
test_kpis.py (tests/conftest.py). Expected values are worked out in tests/HAND_CALCULATIONS.md
(section "Dashboard filters")."""
import math

import pytest

from kpi import filters as flt
from kpi import kpis as k
from tests.conftest import EARLIER, LATEST

approx = pytest.approx


@pytest.fixture
def lv(model):
    return k.listing_view(model)


@pytest.fixture
def cal_model(model):
    """The sample calendar plus the listing attributes the real fact table carries."""
    fcn = model["fact_calendar_night"].copy()
    attrs = model["fact_listing_snapshot"].query("snapshot_date_key == @LATEST")[
        ["listing_key", "host_key", "license_status_key", "is_str"]].rename(columns={"is_str": "is_str_listing"})
    model = dict(model)
    model["fact_calendar_night"] = fcn.merge(attrs, on="listing_key", how="left")
    return model


def test_no_filter_keeps_one_scrape(lv):
    out = flt.filter_listings(lv, flt.Filters(snapshot_date_key=LATEST))
    assert k.active_listings(out) == 6


def test_all_scrapes_for_trend(lv):
    trend = flt.listings_by_scrape(flt.filter_listings(lv, flt.Filters(), all_scrapes=True))
    assert dict(zip(trend["snapshot_date_key"], trend["listings"])) == {EARLIER: 5, LATEST: 6}


def test_zip_and_license_filters(lv):
    f = flt.Filters(snapshot_date_key=LATEST, zips=["20001"], license_statuses=["Licensed"])
    assert sorted(flt.filter_listings(lv, f)["listing_key"]) == [1, 2]      # L1, L2


def test_str_only_drops_false_and_unknown(lv):
    f = flt.Filters(snapshot_date_key=LATEST, str_only=True)
    assert sorted(flt.filter_listings(lv, f)["listing_key"]) == [1, 2, 3, 4]   # not L5 (False), L6 (NA)


def test_scorecard_mode_ignores_room_and_str_filters(lv):
    f = flt.Filters(snapshot_date_key=LATEST, room_types=["Private room"], str_only=True)
    assert len(flt.filter_listings(lv, f, apply_room_and_str=False)) == 6


def test_empty_selection_returns_empty_frame_not_error(lv):
    f = flt.Filters(snapshot_date_key=LATEST, zips=["20001"], host_types=["No such host"])
    out = flt.filter_listings(lv, f)
    assert out.empty
    assert k.active_listings(out) == 0
    assert math.isnan(k.str_share(out))


def test_saturation_by_zip(lv, model):
    out = flt.filter_listings(lv, flt.Filters(snapshot_date_key=LATEST))
    sat = flt.saturation_by_zip(out, model["dim_zip"]).set_index("zip")
    assert sat.loc["20001", "listings_per_1000_units"] == approx(1.5)      # 3 x 1,000 / 2,000
    assert sat.loc["20002", "listings_per_1000_units"] == approx(0.75)     # 3 x 1,000 / 4,000


def test_compare_groups_uses_each_groups_own_rows(lv):
    out = flt.filter_listings(lv, flt.Filters(snapshot_date_key=LATEST))
    g = flt.compare_groups(out, "license_status").set_index("license_status")
    # Licensed: L1, L2, L5 at $200, $300, $400 -> median $300; share 3 / 6
    assert g.loc["Licensed", "listings"] == 3
    assert g.loc["Licensed", "share_of_listings"] == approx(0.5)
    assert g.loc["Licensed", "median_nightly_price"] == approx(300)
    # booked >= 90 nights: L1 (120) and L5 (200) of 3 -> 2 / 3
    assert g.loc["Licensed", "share_reaching_cap"] == approx(2 / 3)


def test_calendar_summary_keeps_every_night(cal_model):
    cal = flt.calendar_summary(cal_model)
    assert cal["night_count"].sum() == 12
    assert cal["nights_unavailable"].sum() == 9
    assert k.calendar_occupancy(cal) == approx(9 / 12)                    # same as the raw rows


def test_calendar_filter_by_zip(cal_model):
    cal = flt.calendar_summary(cal_model)
    out = flt.filter_calendar(cal, flt.Filters(zips=["20001"]))
    assert k.calendar_occupancy(out) == approx(9 / 10)                    # L1 only
    assert flt.filter_calendar(cal, flt.Filters(zips=["99999"])).empty


def test_rent_change_12m(model):
    hist = flt.zip_housing_history(model, "20001")
    change, start, end = flt.rent_change_12m(hist)
    assert change == approx(0.25)                                         # 2,000 -> 2,500
    assert (start.year, end.year) == (2025, 2026)


def test_zip_scorecard_accepts_filtered_listings_and_nights(model, lv):
    only_20001 = lv[lv["zip"] == "20001"]
    sc = k.zip_scorecard(model, LATEST, listings=only_20001, nights=60)
    assert sc["zip"].tolist() == ["20001"]
    # entire-home STRs in 20001: L1 $200, L2 $300 -> median $250; x 60 nights = $15,000
    assert sc.loc[0, "str_revenue_at_cap"] == approx(15_000)
    assert sc.loc[0, "break_even_nightly_rate"] == approx(2500 * 12 / 60)  # $500


def test_scrape_labels():
    assert flt.scrape_label(20260919) == "2026-09-19 (latest)"
    assert flt.scrape_label(20260327).endswith("(incomplete, no prices)")
    assert flt.scrape_label(20251225).endswith("(no prices)")
