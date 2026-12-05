"""ZIP Scorecard: does 90 nights of short-term rental beat a year of long-term rent?
(business questions 1 and 2). Select a ZIP in the table to drill down to its detail."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from dashboard import ui
from kpi import filters as flt
from kpi import kpis as k

m, f = ui.model(), ui.current_filters()
lv_all = ui.listings_all()

st.title("ZIP Scorecard: short-term vs. long-term rental")
st.caption("Q1 and Q2. Entire-home short-term rentals (≤30-night minimum) compared with a year of "
           "Zillow typical rent, under DC's 90-night cap on vacation rentals.")

snap = f.snapshot_date_key
if snap not in flt.PRICED_SCRAPES:
    snap = flt.LATEST_SCRAPE
    st.warning(f"The selected scrape has no prices, so this page uses {flt.scrape_label(snap)}.",
               icon="⚠️")

c1, c2 = st.columns([2, 3])
nights = c1.slider("STR nights booked per year", 30, k.STR_NIGHT_CAP, k.STR_NIGHT_CAP, step=5,
                   help="90 is DC's cap on whole-home vacation-rental nights. Lower it to see what "
                        "happens if the property books fewer nights.")
c2.markdown(f"<div style='padding-top:1.9rem;color:gray'>{ui.filter_summary(flt.Filters(**{**f.__dict__, 'snapshot_date_key': snap}))}"
            "<br>Room-type and STR-only filters do not apply here: the scorecard always compares "
            "entire-home STRs.</div>", unsafe_allow_html=True)

base = flt.filter_listings(lv_all, flt.Filters(**{**f.__dict__, "snapshot_date_key": snap}),
                           apply_room_and_str=False)
sc = k.zip_scorecard(m, snap, listings=base, nights=nights) if not base.empty else base
if sc.empty:
    ui.empty_state("entire-home short-term rentals")
    st.stop()
sc = sc.sort_values("str_minus_ltr", ascending=False, na_position="last").reset_index(drop=True)
comparable = sc.dropna(subset=["str_minus_ltr"])

# ---------------------------------------------------------------- headline
wins = comparable[comparable["str_minus_ltr"] > 0]
c = st.columns(4)
c[0].metric("ZIPs where STR beats LTR", f"{len(wins)} of {len(comparable)}",
            help="KPI 11 > 0. Counts only ZIPs that have both STR listings and a Zillow rent index.")
if not comparable.empty:
    best = comparable.iloc[0]
    c[1].metric("Best ZIP for STR", best["zip"], delta=f"{ui.money(best['str_minus_ltr'])} vs. a year of rent",
                delta_color="normal" if best["str_minus_ltr"] > 0 else "inverse")
    c[2].metric("Median break-even nightly rate", ui.money(comparable["break_even_nightly_rate"].median()),
                help=f"KPI 10. ZORI × 12 ÷ {nights}: the nightly price at which {nights} STR nights "
                     "earn a year of rent. Median across the ZIPs shown.")
    c[3].metric("Median STR nightly price", ui.money(comparable["median_nightly_price"].median()),
                help="Median across ZIPs of each ZIP's median entire-home STR price (KPI 5).")

# ---------------------------------------------------------------- price vs break-even (dumbbell)
if comparable.empty:
    ui.empty_state("ZIPs with a Zillow rent index")
else:
    st.subheader(f"Typical STR price vs. the price needed to match a year of rent ({nights} nights)")
    chart_col, map_col = st.columns([3, 2])
    d = comparable.sort_values("str_minus_ltr")
    fig = go.Figure()
    for _, r in d.iterrows():
        fig.add_trace(go.Scatter(x=[r["break_even_nightly_rate"], r["median_nightly_price"]],
                                 y=[r["zip"]] * 2, mode="lines", showlegend=False, hoverinfo="skip",
                                 line=dict(color="rgba(128,128,128,0.45)", width=2)))
    fig.add_trace(go.Scatter(x=d["break_even_nightly_rate"], y=d["zip"], mode="markers",
                             name="Break-even nightly rate (LTR)",
                             marker=dict(color=ui.ORANGE, size=10, line=dict(color="white", width=2)),
                             hovertemplate="ZIP %{y}<br>Break-even: $%{x:,.0f}/night<extra></extra>"))
    fig.add_trace(go.Scatter(x=d["median_nightly_price"], y=d["zip"], mode="markers",
                             name="Median STR nightly price",
                             marker=dict(color=ui.BLUE, size=10, line=dict(color="white", width=2)),
                             hovertemplate="ZIP %{y}<br>Median STR price: $%{x:,.0f}/night<extra></extra>"))
    fig.update_xaxes(title="Dollars per night", tickprefix="$", showgrid=True,
                     gridcolor="rgba(128,128,128,0.18)")
    fig.update_yaxes(type="category", showgrid=False)
    with chart_col:
        st.plotly_chart(ui.style(fig, 30 * len(d) + 120), width="stretch")
        st.caption("STR wins where the blue dot is to the right of the orange dot. Prices are listed "
                   "prices, not prices paid. ZIPs 20006, 20045 and 20052 have no Zillow rent index and "
                   "are listed in the table only.")
    with map_col:
        st.markdown(f"**STR revenue ({nights} nights) minus a year of rent**")
        mfig = ui.zip_map(d, "str_minus_ltr", "STR − LTR ($)", colorscale=ui.DIVERGING, fmt="$,.0f",
                          midpoint=0, hover_extra={"median_nightly_price": ("Median STR price", "$,.0f"),
                                                   "break_even_nightly_rate": ("Break-even rate", "$,.0f")})
        st.plotly_chart(mfig, width="stretch")
        st.caption("Blue = STR earns more; red = long-term rent earns more; gray = about even. "
                   "White areas have no comparison.")

# ---------------------------------------------------------------- scorecard table (drill-down)
st.subheader("Scorecard by ZIP")
st.caption("👉 Click a row to drill down to that ZIP's rents, home values and listings.")
cols = ["zip", "listings", "median_nightly_price", "break_even_nightly_rate", "str_revenue_at_cap",
        "ltr_annual_rent", "str_minus_ltr", "str_gross_yield", "ltr_gross_yield",
        "share_reaching_cap", "listings_per_1000_units", "imputed_price_share"]
event = st.dataframe(
    sc[cols], hide_index=True, width="stretch", on_select="rerun",
    selection_mode="single-row", key="scorecard_table",
    column_config={
        "zip": "ZIP",
        "listings": st.column_config.NumberColumn("Entire-home STRs", format="%d"),
        "median_nightly_price": st.column_config.NumberColumn("Median price", format="$%,.0f"),
        "break_even_nightly_rate": st.column_config.NumberColumn("Break-even rate", format="$%,.0f"),
        "str_revenue_at_cap": st.column_config.NumberColumn(f"STR revenue ({nights} nights)", format="$%,.0f"),
        "ltr_annual_rent": st.column_config.NumberColumn("Year of rent (ZORI×12)", format="$%,.0f"),
        "str_minus_ltr": st.column_config.NumberColumn("STR − LTR", format="$%,.0f",
                                                       help="Positive = STR earns more"),
        "str_gross_yield": st.column_config.NumberColumn("STR yield", format="percent"),
        "ltr_gross_yield": st.column_config.NumberColumn("LTR yield", format="percent"),
        "share_reaching_cap": st.column_config.NumberColumn("Share booked ≥90 nights", format="percent"),
        "listings_per_1000_units": st.column_config.NumberColumn("Listings / 1,000 homes", format="%.1f"),
        "imputed_price_share": st.column_config.NumberColumn("Imputed prices", format="percent"),
    })
st.caption("Yield = annual gross revenue ÷ Zillow typical home value (ZHVI), before costs, taxes and "
           "vacancy. 'Share booked ≥90 nights' uses Inside Airbnb's estimated nights booked in the "
           "last 12 months (KPI 14). Every value is computed from that ZIP's own listings.")

zips = sc["zip"].tolist()
rows = event.selection.rows if event and event.selection else []
sel_key = tuple(rows)
if sel_key != st.session_state.get("_last_sel") and rows:
    st.session_state["drill_zip"] = zips[rows[0]]
st.session_state["_last_sel"] = sel_key
if st.session_state.get("drill_zip") not in zips:
    st.session_state["drill_zip"] = (comparable.iloc[0]["zip"] if not comparable.empty else zips[0])

# ---------------------------------------------------------------- drill-down: one ZIP
st.divider()
z = st.selectbox("ZIP detail", zips, key="drill_zip")
row = sc[sc["zip"] == z].iloc[0]
st.header(f"ZIP {z}")

hist = flt.zip_housing_history(m, z)
change, start_month, end_month = flt.rent_change_12m(hist)
c = st.columns(5)
c[0].metric("Median STR price", ui.money(row["median_nightly_price"]))
c[1].metric("Break-even rate", ui.money(row["break_even_nightly_rate"]))
c[2].metric(f"STR revenue ({nights} nights)", ui.money(row["str_revenue_at_cap"]))
c[3].metric("Year of rent", ui.money(row["ltr_annual_rent"]))
c[4].metric("STR − LTR", ui.money(row["str_minus_ltr"]),
            delta=None if np.isnan(row["str_minus_ltr"]) else ("STR wins" if row["str_minus_ltr"] > 0 else "LTR wins"),
            delta_color="normal" if (row["str_minus_ltr"] or 0) > 0 else "inverse")
c = st.columns(5)
c[0].metric("STR gross yield", ui.pct(row["str_gross_yield"], 2))
c[1].metric("LTR gross yield", ui.pct(row["ltr_gross_yield"], 2))
c[2].metric("Rent change, 12 months", ui.pct(change),
            help="KPI 15: ZORI in the latest month vs. the same month a year earlier." +
                 (f" ({start_month:%b %Y} → {end_month:%b %Y})" if start_month is not None else ""))
c[3].metric("Share booked ≥90 nights", ui.pct(row["share_reaching_cap"]))
c[4].metric("Actual (not imputed) prices", ui.pct(1 - row["imputed_price_share"]),
            help="Share of this ZIP's entire-home STR prices that were published, not imputed (KPI 7).")

left, right = st.columns(2)
recent = hist[hist["month"] >= "2019-01-01"]
for col, measure, title, color in [(left, "zori_monthly_rent", "Typical monthly rent (ZORI)", ui.BLUE),
                                   (right, "zhvi_home_value", "Typical home value (ZHVI)", ui.AQUA)]:
    with col:
        st.markdown(f"**{title}**")
        series = recent.dropna(subset=[measure])
        if series.empty:
            st.info(f"Zillow publishes no {title.split('(')[1][:-1]} for ZIP {z}.", icon="🔎")
            continue
        fig = go.Figure(go.Scatter(x=series["month"], y=series[measure], mode="lines",
                                   line=dict(color=color, width=2),
                                   hovertemplate="%{x|%b %Y}: $%{y:,.0f}<extra></extra>"))
        fig.update_yaxes(tickprefix="$", tickformat=",.0f")
        st.plotly_chart(ui.style(fig, 260, legend=False), width="stretch")
st.caption("Zillow indexes are levels: each month is read on its own, never added up. Since 2019.")

# listings in the ZIP
zl = base[base["zip"] == z].copy()
zl["entire_home_str"] = zl["is_str"].astype("boolean").fillna(False) & zl["room_type"].eq("Entire home/apt")
st.subheader(f"Listings in {z} ({ui.num(k.active_listings(zl))} in this scrape)")
strs = zl[zl["entire_home_str"]]
if not strs.empty and not np.isnan(row["break_even_nightly_rate"]):
    fig = go.Figure(go.Histogram(x=strs["price_used"].clip(upper=1500), nbinsx=30,
                                 marker_color=ui.BLUE, hovertemplate="$%{x}: %{y} listings<extra></extra>"))
    fig.add_vline(x=row["break_even_nightly_rate"], line_color=ui.ORANGE, line_width=2,
                  annotation_text=f"Break-even ${row['break_even_nightly_rate']:,.0f}",
                  annotation_position="top right")
    fig.update_xaxes(title="Nightly price of entire-home STRs (capped at $1,500 for display)", tickprefix="$")
    fig.update_yaxes(title="Listings")
    fig.update_traces(marker_line_color="white", marker_line_width=1)
    st.plotly_chart(ui.style(fig, 280, legend=False), width="stretch")
    st.caption(f"{ui.pct((strs['price_used'] >= row['break_even_nightly_rate']).mean())} of this ZIP's "
               "entire-home STRs list at or above the break-even rate.")
show = zl[["listing_id", "neighbourhood", "property_type", "room_type", "bedrooms", "entire_home_str",
           "price_used", "price_source", "est_booked_nights_l365d", "str_revenue_capped",
           "license_status", "host_type", "review_scores_rating"]].sort_values("price_used", ascending=False)
st.dataframe(show, hide_index=True, width="stretch", height=320, column_config={
    "listing_id": "Listing ID", "neighbourhood": "Neighborhood", "property_type": "Property type",
    "room_type": "Room type", "bedrooms": st.column_config.NumberColumn("Bedrooms", format="%d"),
    "entire_home_str": st.column_config.CheckboxColumn("In scorecard"),
    "price_used": st.column_config.NumberColumn("Nightly price", format="$%,.0f"),
    "price_source": "Price source",
    "est_booked_nights_l365d": st.column_config.NumberColumn("Est. nights booked (12 mo)", format="%d"),
    "str_revenue_capped": st.column_config.NumberColumn("Achieved revenue (≤90 nights)", format="$%,.0f"),
    "license_status": "License", "host_type": "Host type",
    "review_scores_rating": st.column_config.NumberColumn("Rating", format="%.2f"),
})
