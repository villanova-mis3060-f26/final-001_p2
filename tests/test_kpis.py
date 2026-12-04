"""Known-answer tests: every expected value was calculated by hand from the sample in
conftest.py (see tests/HAND_CALCULATIONS.md). Run from the repository folder:  pytest
"""
import math

import pandas as pd
import pytest

from kpi import kpis as k
from tests.conftest import EARLIER, LATEST

approx = pytest.approx


# ---------------------------------------------------------------- supply and saturation
def test_active_listings(latest_listings):
    assert k.active_listings(latest_listings) == 6


def test_active_listings_refuses_to_add_up_snapshots(model):
    """Semi-additive: summing two scrapes would count the same listing twice (6 + 5 = 11)."""
    with pytest.raises(ValueError, match="semi-additive"):
        k.active_listings(k.listing_view(model))


def test_str_share_keeps_unknown_in_denominator(latest_listings):
    # L1-L4 are STRs; L5 is not; L6 is unknown and stays in the denominator -> 4 / 6
    assert k.str_share(latest_listings) == approx(4 / 6)


def test_listings_per_1000_units():
    # ZIP 20001: 3 listings, 2,000 housing units -> 1.5
    assert k.listings_per_1000_units(3, 2000) == approx(1.5)
    assert math.isnan(k.listings_per_1000_units(3, 0))         # no housing: no divide-by-zero


def test_listing_growth(model):
    lv = k.listing_view(model)
    start = k.active_listings(lv[lv["snapshot_date_key"] == EARLIER])
    end = k.active_listings(lv[lv["snapshot_date_key"] == LATEST])
    assert (start, end) == (5, 6)
    assert k.listing_growth(start, end) == approx(0.20)


# ---------------------------------------------------------------- price
def test_median_nightly_price(latest_listings):
    # sorted prices 100, 150, 200, 250, 300, 400 -> (200 + 250) / 2
    assert k.median_nightly_price(latest_listings) == approx(225)


def test_average_daily_rate(latest_listings):
    # (200 + 300 + 100 + 150 + 400 + 250) / 6 = 1,400 / 6
    assert k.average_daily_rate(latest_listings) == approx(1400 / 6)


def test_imputed_price_share(latest_listings):
    assert k.imputed_price_share(latest_listings) == approx(2 / 6)   # L3 and L6


def test_price_kpis_ignore_unpublished_scrape(model):
    lv = k.listing_view(model)
    earlier = lv[lv["snapshot_date_key"] == EARLIER]
    assert math.isnan(k.median_nightly_price(earlier))
    assert math.isnan(k.imputed_price_share(earlier))                 # no priced rows at all


# ---------------------------------------------------------------- STR vs. long-term rent
def test_ltr_annual_rent_and_break_even():
    rent = k.ltr_annual_rent(2500)                                    # ZIP 20001, Oct 2026
    assert rent == approx(30000)
    assert k.break_even_nightly_rate(rent) == approx(30000 / 90)      # 333.33


def test_str_revenue_and_gap():
    assert k.str_revenue_at_cap(250) == approx(22500)                 # 250 x 90
    assert k.str_minus_ltr(22500, 30000) == approx(-7500)
    assert math.isnan(k.str_minus_ltr(22500, float("nan")))           # ZIP with no rent index


def test_gross_yield():
    assert k.gross_yield(30000, 500000) == approx(0.06)
    assert k.gross_yield(22500, 500000) == approx(0.045)


def test_achieved_str_revenue(latest_listings):
    # price x min(90, booked): 18,000 + 18,000 + 3,000 + 13,500 + 36,000 + 0 = 88,500 / 6
    assert k.achieved_str_revenue(latest_listings) == approx(14750)


def test_share_reaching_cap(latest_listings):
    assert k.share_reaching_cap(latest_listings) == approx(3 / 6)     # L1 (120), L4 (90), L5 (200)


def test_rent_change():
    assert k.rent_change(2000, 2500) == approx(0.25)


# ---------------------------------------------------------------- licensing and host type
def test_licensed_share(latest_listings):
    assert k.licensed_share(latest_listings) == approx(3 / 6)         # L1, L2, L5


def test_multi_listing_host_share(latest_listings):
    assert k.multi_listing_host_share(latest_listings) == approx(3 / 6)   # L1, L2, L5 (host h1)


# ---------------------------------------------------------------- demand (calendar)
def test_nights_unavailable_is_additive(model):
    cv = k.calendar_view(model)
    by_zip = cv.groupby("zip")["nights_unavailable"].sum()
    assert k.nights_unavailable(cv) == 9
    assert by_zip.sum() == k.nights_unavailable(cv)                   # parts add up to the total


def test_calendar_occupancy(model):
    assert k.calendar_occupancy(k.calendar_view(model)) == approx(9 / 12)


def test_averaging_rates_is_the_trap(model):
    """Occupancy is NON-additive. Listing L1 is 9/10 = 90% booked, L4 is 0/2 = 0%.
    Averaging the two rates gives 45%; the right answer from summed nights is 9/12 = 75%."""
    cv = k.calendar_view(model)
    per_listing = k.occupancy_by(cv, "listing_key")["occupancy"]
    wrong = per_listing.mean()
    right = k.calendar_occupancy(cv)
    assert wrong == approx(0.45)
    assert right == approx(0.75)
    assert wrong != approx(right)


def test_occupancy_by_month(model):
    by_month = k.occupancy_by(k.calendar_view(model), "month_name").set_index("month_name")
    assert by_month.loc["Jan", "occupancy"] == approx(5 / 7)          # L1 5/5 + L4 0/2
    assert by_month.loc["Feb", "occupancy"] == approx(4 / 5)


# ---------------------------------------------------------------- ZIP scorecard
def test_zip_scorecard(model):
    sc = k.zip_scorecard(model, LATEST).set_index("zip")
    a = sc.loc["20001"]          # entire-home STRs: L1 ($200) and L2 ($300); L3 is a private room
    assert a["listings"] == 2
    assert a["median_nightly_price"] == approx(250)
    assert a["str_revenue_at_cap"] == approx(22500)
    assert a["ltr_annual_rent"] == approx(30000)
    assert a["str_minus_ltr"] == approx(-7500)
    assert a["listings_per_1000_units"] == approx(1.0)
    assert a["str_gross_yield"] == approx(0.045)
    assert a["ltr_gross_yield"] == approx(0.06)
    assert a["share_reaching_cap"] == approx(0.5)                     # L1 only
    b = sc.loc["20002"]          # only L4: L5 is not an STR, L6's STR status is unknown
    assert b["listings"] == 1
    assert b["str_revenue_at_cap"] == approx(13500)
    assert b["break_even_nightly_rate"] == approx(26400 / 90)
    assert b["str_minus_ltr"] == approx(13500 - 26400)


# ---------------------------------------------------------------- empty filters
def test_empty_selection_returns_nan_not_an_error(latest_listings):
    empty = latest_listings.iloc[0:0]
    assert k.active_listings(empty) == 0
    for kpi in [k.str_share, k.licensed_share, k.median_nightly_price, k.achieved_str_revenue]:
        assert math.isnan(kpi(empty))
    assert math.isnan(k.calendar_occupancy(pd.DataFrame({"nights_unavailable": [], "night_count": []})))
