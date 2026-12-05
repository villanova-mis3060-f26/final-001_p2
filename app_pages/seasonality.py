"""Demand & Seasonality: which months and weekdays carry demand, and which ZIPs can fill the
90 nights the cap allows (business question 5)."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import ui
from kpi import filters as flt
from kpi import kpis as k

f = ui.current_filters()
cal = flt.filter_calendar(ui.calendar(), f)

st.title("Demand & Seasonality")
st.caption("Q5. Forward calendar from the 2026-09-19 scrape: nights from 2026-09-19 to 2027-09-19 "
           "that are booked or blocked by the host. The scrape filter does not apply to the calendar; "
           f"the other filters do.  ·  {ui.filter_summary(f)}")

if cal.empty or cal["night_count"].sum() == 0:
    ui.empty_state("calendar nights")
    st.stop()

by_month = k.occupancy_by(cal, ["month", "month_name"]).sort_values("month")
by_day = k.occupancy_by(cal, ["day_of_week", "day_name"]).sort_values("day_of_week")
wk = k.occupancy_by(cal, ["is_weekend"]).set_index("is_weekend")["occupancy"]
peak = by_month.loc[by_month["occupancy"].idxmax()]
low = by_month.loc[by_month["occupancy"].idxmin()]

c = st.columns(4)
c[0].metric("Calendar occupancy", ui.pct(k.calendar_occupancy(cal)),
            help="KPI 19. Nights booked or blocked ÷ all nights, from summed nights (never an average "
                 "of listing rates).")
c[1].metric("Nights booked or blocked", ui.num(k.nights_unavailable(cal)), help="KPI 18 (additive).")
c[2].metric("Peak month", f"{peak['month_name']} {ui.pct(peak['occupancy'])}",
            help=f"Lowest month: {low['month_name']} at {ui.pct(low['occupancy'])}.")
c[3].metric("Weekend / weekday", f"{ui.pct(wk.get(True))} / {ui.pct(wk.get(False))}",
            help="Saturday and Sunday nights (dim_date.is_weekend) vs. Monday to Friday.")

left, right = st.columns([3, 2])
with left:
    st.subheader("Occupancy by month")
    fig = go.Figure(go.Bar(x=by_month["month_name"], y=by_month["occupancy"], marker_color=ui.BLUE,
                           text=[ui.pct(v, 0) for v in by_month["occupancy"]], textposition="outside",
                           customdata=by_month[["nights_unavailable", "night_count"]],
                           hovertemplate="%{x}: %{y:.1%}<br>%{customdata[0]:,} of %{customdata[1]:,} "
                                         "nights<extra></extra>"))
    fig.update_yaxes(tickformat=".0%", rangemode="tozero")
    fig.update_xaxes(type="category")
    st.plotly_chart(ui.style(fig, 340, legend=False), width="stretch")
    st.caption("September combines the last 11 nights of Sep 2026 and the first 19 of Sep 2027.")
with right:
    st.subheader("Occupancy by night of the week")
    fig = go.Figure(go.Bar(x=by_day["day_name"], y=by_day["occupancy"], marker_color=ui.BLUE,
                           text=[ui.pct(v, 0) for v in by_day["occupancy"]], textposition="outside",
                           hovertemplate="%{x}: %{y:.1%}<extra></extra>"))
    fig.update_yaxes(tickformat=".0%", rangemode="tozero")
    fig.update_xaxes(type="category")
    st.plotly_chart(ui.style(fig, 340, legend=False), width="stretch")

# ---------------------------------------------------------------- ZIP x month heatmap
st.subheader("Occupancy by ZIP and month")
zm = k.occupancy_by(cal, ["zip", "month", "month_name"])
big = cal.groupby("zip")["listing_key"].nunique()
keep = big[big >= 10].index
zm = zm[zm["zip"].isin(keep)]
if zm.empty:
    ui.empty_state("ZIPs with at least 10 listings on the calendar")
else:
    grid = zm.pivot(index="zip", columns="month", values="occupancy").sort_index()
    names = zm.drop_duplicates("month").set_index("month")["month_name"].reindex(grid.columns)
    fig = go.Figure(go.Heatmap(z=grid.values, x=list(names), y=list(grid.index), colorscale=ui.SEQUENTIAL,
                               xgap=2, ygap=2, colorbar=dict(title="Occupancy", tickformat=".0%", thickness=12),
                               hovertemplate="ZIP %{y}, %{x}: %{z:.1%}<extra></extra>"))
    fig.update_yaxes(type="category", autorange="reversed")
    st.plotly_chart(ui.style(fig, 24 * len(grid) + 90, legend=False), width="stretch")
    st.caption("ZIPs with at least 10 listings on the calendar. Darker = more nights booked or blocked.")

# ---------------------------------------------------------------- can the ZIP fill 90 nights?
st.subheader("Which ZIPs can fill the 90 nights the cap allows?")
lv = flt.filter_listings(ui.listings_all(), f)
rows = []
for z, g in cal.groupby("zip"):
    n_list = g["listing_key"].nunique()
    occ = k.occupancy_by(g, ["month"]).sort_values("occupancy", ascending=False)
    lz = lv[lv["zip"] == z]
    rows.append({"zip": z, "listings_on_calendar": n_list,
                 "booked_nights_per_listing": k.ratio(k.nights_unavailable(g), n_list),
                 "peak_3_month_occupancy": k.ratio(occ.head(3)["nights_unavailable"].sum(),
                                                   occ.head(3)["night_count"].sum()),
                 "share_reaching_cap": k.share_reaching_cap(lz) if not lz.empty else float("nan")})
fill = pd.DataFrame(rows)
fill = fill[fill["listings_on_calendar"] >= 10].sort_values("share_reaching_cap", ascending=False)
if fill.empty:
    ui.empty_state("ZIPs with at least 10 listings")
else:
    fig = go.Figure(go.Bar(x=fill["zip"], y=fill["share_reaching_cap"], marker_color=ui.BLUE,
                           customdata=fill[["booked_nights_per_listing", "peak_3_month_occupancy"]],
                           hovertemplate="ZIP %{x}<br>Booked ≥90 nights last year: %{y:.0%}"
                                         "<br>Forward nights booked/blocked per listing: %{customdata[0]:.0f}"
                                         "<br>Peak-3-month occupancy: %{customdata[1]:.0%}<extra></extra>"))
    fig.update_yaxes(tickformat=".0%", range=[0, 1], title="Share of listings booked ≥90 nights")
    fig.update_xaxes(type="category")
    st.plotly_chart(ui.style(fig, 340, legend=False), width="stretch")
    st.dataframe(fill, hide_index=True, width="stretch", column_config={
        "zip": "ZIP",
        "listings_on_calendar": st.column_config.NumberColumn("Listings on calendar", format="%d"),
        "booked_nights_per_listing": st.column_config.NumberColumn("Forward nights booked/blocked per listing",
                                                                   format="%.0f"),
        "peak_3_month_occupancy": st.column_config.NumberColumn("Occupancy in its 3 best months", format="percent"),
        "share_reaching_cap": st.column_config.NumberColumn("Share booked ≥90 nights (last 12 mo)",
                                                            format="percent"),
    })
    st.caption("'Share booked ≥90 nights' (KPI 14) uses Inside Airbnb's estimated nights booked in the "
               "12 months before the selected scrape. Forward nights mix bookings with host blocks, "
               "so they are an upper bound on demand.")
