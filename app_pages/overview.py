"""Market Overview: how much Airbnb supply DC has, where it is concentrated, and how it is
changing (business question 3: saturation)."""
import plotly.graph_objects as go
import streamlit as st

from dashboard import ui
from kpi import filters as flt
from kpi import kpis as k

m, f = ui.model(), ui.current_filters()
lv_all = ui.listings_all()

st.title("Market Overview")
st.caption(f"Where is DC's short-term rental supply, and is it growing?  ·  {ui.filter_summary(f)}")

lv = flt.filter_listings(lv_all, f)
if lv.empty:
    ui.empty_state()
    st.stop()

priced = f.snapshot_date_key in flt.PRICED_SCRAPES
trend = flt.listings_by_scrape(flt.filter_listings(lv_all, f, all_scrapes=True))
start = trend.loc[trend["snapshot_date_key"] == flt.FIRST_COMPLETE_SCRAPE, "listings"]
growth = (k.listing_growth(start.iloc[0], k.active_listings(lv))
          if not start.empty and f.snapshot_date_key not in flt.INCOMPLETE_SCRAPES + [flt.FIRST_COMPLETE_SCRAPE]
          else float("nan"))

# ---------------------------------------------------------------- headline KPIs
c = st.columns(4)
c[0].metric("Active listings", ui.num(k.active_listings(lv)),
            delta=None if growth != growth else f"{growth * 100:+.1f}% since 2025-12-25",
            help="KPI 1. Listings in the selected scrape (semi-additive: never summed across scrapes). "
                 "The change is KPI 4, listing growth from the first complete scrape.")
c[1].metric("Listings per 1,000 homes", ui.num(flt.overall_saturation(lv, m["dim_zip"]), 1),
            help="KPI 3. Listings × 1,000 ÷ ACS housing units, for the ZIPs in the selection that have housing.")
c[2].metric("STR share", ui.pct(k.str_share(lv)),
            help="KPI 2. Share of listings with a minimum stay of 30 nights or fewer.")
c[3].metric("Median nightly price", ui.money(k.median_nightly_price(lv)) if priced else "n/a",
            help="KPI 5. Median listed price (actual or imputed). Only the 2026-06-24 and 2026-09-19 "
                 "scrapes have prices.")
c = st.columns(4)
c[0].metric("Licensed share", ui.pct(k.licensed_share(lv)),
            help="KPI 16. Share of listings showing a DC license number.")
c[1].metric("Multi-listing-host share", ui.pct(k.multi_listing_host_share(lv)),
            help="KPI 17. Share of listings run by hosts with more than one listing.")
c[2].metric("Average daily rate", ui.money(k.average_daily_rate(lv)) if priced else "n/a",
            help="KPI 6. Mean listed price; above the median because luxury listings pull it up.")
c[3].metric("Imputed-price share", ui.pct(k.imputed_price_share(lv)) if priced else "n/a",
            help="KPI 7. Share of prices filled in from similar listings (data trust).")
if not priced:
    st.warning("This scrape has no prices (Inside Airbnb did not publish them), so price KPIs show "
               "n/a. Choose 2026-06-24 or 2026-09-19 for prices.", icon="⚠️")

# ---------------------------------------------------------------- trend and map
left, right = st.columns([2, 3])
with left:
    st.subheader("Listings in each scrape")
    colors = [ui.BLUE if c_ else ui.GRAY for c_ in trend["complete"]]
    fig = go.Figure(go.Bar(x=trend["scrape"].str[:10], y=trend["listings"], marker_color=colors,
                           text=[f"{v:,}" for v in trend["listings"]], textposition="outside",
                           hovertemplate="%{x}: %{y:,} listings<extra></extra>"))
    fig.update_yaxes(title="Listings", rangemode="tozero")
    fig.update_xaxes(type="category")
    st.plotly_chart(ui.style(fig, 360, legend=False), width="stretch")
    st.caption("Gray = 2026-03-27, an incomplete scrape (about half the listings, DQ04); it is left "
               "out of growth figures.")

sat = flt.saturation_by_zip(lv, m["dim_zip"])
with right:
    st.subheader("Saturation: listings per 1,000 homes")
    map_df = sat.dropna(subset=["listings_per_1000_units"])
    if map_df.empty:
        ui.empty_state("ZIPs with housing data")
    else:
        # ZIPs with very few homes (e.g. 20052, 82 units) would stretch the color scale, so the
        # scale tops out at the highest ZIP with 500+ homes; hover still shows the true value.
        typical = map_df.loc[map_df["housing_units"] >= 500, "listings_per_1000_units"]
        st.plotly_chart(ui.zip_map(map_df, "listings_per_1000_units", "Per 1,000 homes",
                                   hover_extra={"listings": ("Listings", ",.0f"),
                                                "housing_units": ("Housing units", ",.0f")},
                                   zmax=float(typical.max()) if not typical.empty else None),
                        width="stretch")
        st.caption("Color scale capped at the highest ZIP with 500+ homes; ZIPs with very few homes "
                   "(20052, 20059) show the darkest color. Hover for exact values.")

# ---------------------------------------------------------------- ranking table
st.subheader("ZIPs ranked by saturation")
st.dataframe(
    sat, hide_index=True, width="stretch",
    column_config={
        "zip": "ZIP",
        "listings": st.column_config.NumberColumn("Listings", format="%d"),
        "housing_units": st.column_config.NumberColumn("Housing units (ACS)", format="localized"),
        "listings_per_1000_units": st.column_config.ProgressColumn(
            "Listings per 1,000 homes", format="%.1f", min_value=0,
            max_value=float(sat["listings_per_1000_units"].max() or 1)),
    })
st.caption("ZIPs 20045, 20052 and 20059 are university or federal land with few or no homes, so "
           "their per-1,000 rate is blank or not meaningful (DQ02). Source: Inside Airbnb listings; "
           "U.S. Census ACS 5-year 2020–2024 housing units.")
