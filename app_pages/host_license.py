"""Hosts & Licensing: how licensed, multi-listing-host and entire-home listings differ in price,
occupancy and revenue (business question 4)."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import ui
from kpi import filters as flt
from kpi import kpis as k

f = ui.current_filters()
lv_all = ui.listings_all()

st.title("Hosts & Licensing")
st.caption(f"Q4. Who runs DC's listings, and do licensed listings perform differently?  ·  "
           f"{ui.filter_summary(f)}")

lv = flt.filter_listings(lv_all, f)
if lv.empty:
    ui.empty_state()
    st.stop()
priced = f.snapshot_date_key in flt.PRICED_SCRAPES
cal = flt.filter_calendar(ui.calendar(), f) if f.snapshot_date_key == flt.LATEST_SCRAPE else None

c = st.columns(4)
c[0].metric("Listings", ui.num(k.active_listings(lv)))
c[1].metric("Licensed share", ui.pct(k.licensed_share(lv)), help="KPI 16")
c[2].metric("Multi-listing-host share", ui.pct(k.multi_listing_host_share(lv)), help="KPI 17")
c[3].metric("Achieved STR revenue per listing", ui.money(k.achieved_str_revenue(lv)) if priced else "n/a",
            help="KPI 13. Average of price × min(90, estimated nights booked in the last 12 months).")
notes = []
if not priced:
    notes.append("this scrape has no prices, so price and revenue columns are blank")
if cal is None:
    notes.append("calendar occupancy exists only for the 2026-09-19 scrape")
if notes:
    st.info("Note: " + "; ".join(notes) + ".", icon="ℹ️")

# ---------------------------------------------------------------- group comparison
dim_label = {"license_status": "License status", "host_type": "Host type", "room_type": "Room type"}
by = st.segmented_control("Compare listings by", list(dim_label), default="license_status",
                          format_func=dim_label.get, key="hl_by") or "license_status"
g = flt.compare_groups(lv, by, nights=cal).sort_values("listings", ascending=False)

metric_label = {"median_nightly_price": ("Median nightly price", "$,.0f"),
                "achieved_str_revenue": ("Achieved STR revenue per listing", "$,.0f"),
                "share_reaching_cap": ("Share booked ≥90 nights", ".0%"),
                "calendar_occupancy": ("Calendar occupancy (next 12 months)", ".0%")}
available = [m_ for m_ in metric_label if m_ in g and g[m_].notna().any()]
cols = st.columns(2)
for i, measure in enumerate(available):
    title, fmt = metric_label[measure]
    d = g.dropna(subset=[measure])
    fig = go.Figure(go.Bar(
        x=d[measure], y=d[by], orientation="h", marker_color=ui.BLUE,
        text=[format(v, fmt.replace("$", "")) if "%" in fmt else f"${v:,.0f}" for v in d[measure]],
        textposition="outside", cliponaxis=False,
        customdata=d["listings"], hovertemplate="%{y}<br>" + title + ": %{x:" + fmt.replace("$", "") +
        "}<br>Listings: %{customdata:,}<extra></extra>"))
    fig.update_yaxes(type="category", autorange="reversed")
    fig.update_xaxes(tickformat=fmt.replace("$", ""), tickprefix="$" if "$" in fmt else "", showgrid=True,
                     gridcolor="rgba(128,128,128,0.18)", range=[0, float(d[measure].max()) * 1.18])
    with cols[i % 2]:
        st.markdown(f"**{title}**")
        st.plotly_chart(ui.style(fig, 70 + 45 * len(d), legend=False), width="stretch")

st.dataframe(g, hide_index=True, width="stretch", column_config={
    by: dim_label[by],
    "listings": st.column_config.NumberColumn("Listings", format="%d"),
    "share_of_listings": st.column_config.NumberColumn("Share of listings", format="percent"),
    "median_nightly_price": st.column_config.NumberColumn("Median price", format="$%,.0f"),
    "average_daily_rate": st.column_config.NumberColumn("Average daily rate", format="$%,.0f"),
    "achieved_str_revenue": st.column_config.NumberColumn("Achieved STR revenue", format="$%,.0f"),
    "share_reaching_cap": st.column_config.NumberColumn("Share booked ≥90 nights", format="percent"),
    "calendar_occupancy": st.column_config.NumberColumn("Calendar occupancy", format="percent"),
})
st.caption("Each group's rates come from its own summed rows (never an average of other rates). "
           "'Licensed' means a DC license number is shown; 'Exempt' and 'None' are not licensed (DQ08). "
           "Calendar occupancy counts nights booked or blocked by the host.")

# ---------------------------------------------------------------- licensing by ZIP and over time
left, right = st.columns([3, 2])
with left:
    st.subheader("Licensed share by ZIP")
    rows = [{"zip": z_, "listings": k.active_listings(grp), "licensed_share": k.licensed_share(grp)}
            for z_, grp in lv.groupby("zip")]
    byzip = pd.DataFrame(rows)
    byzip = byzip[byzip["listings"] >= 10].sort_values("licensed_share")
    if byzip.empty:
        ui.empty_state("ZIPs with at least 10 listings")
    else:
        fig = go.Figure(go.Bar(x=byzip["licensed_share"], y=byzip["zip"], orientation="h",
                               marker_color=ui.BLUE, customdata=byzip["listings"],
                               hovertemplate="ZIP %{y}: %{x:.0%} licensed<br>%{customdata:,} listings<extra></extra>"))
        fig.update_xaxes(tickformat=".0%", range=[0, 1], showgrid=True, gridcolor="rgba(128,128,128,0.18)")
        fig.update_yaxes(type="category")
        st.plotly_chart(ui.style(fig, 26 * len(byzip) + 80, legend=False), width="stretch")
        st.caption("ZIPs with at least 10 listings in the selection.")
with right:
    st.subheader("Licensed share in each scrape")
    t = flt.share_by_scrape(flt.filter_listings(lv_all, f, all_scrapes=True), k.licensed_share)
    colors = [ui.GRAY if d_ in flt.INCOMPLETE_SCRAPES else ui.BLUE for d_ in t["snapshot_date_key"]]
    fig = go.Figure(go.Bar(x=t["scrape"].str[:10], y=t["value"], marker_color=colors,
                           text=[ui.pct(v) for v in t["value"]], textposition="outside",
                           hovertemplate="%{x}: %{y:.1%}<extra></extra>"))
    fig.update_yaxes(tickformat=".0%", range=[0, 1])
    fig.update_xaxes(type="category")
    st.plotly_chart(ui.style(fig, 320, legend=False), width="stretch")
    st.caption("Gray = incomplete scrape (DQ04).")
