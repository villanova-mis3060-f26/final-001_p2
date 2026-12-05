"""Streamlit helpers shared by every page: cached data, the shared filters, formatting and
chart styling. No KPI logic here: numbers come from kpi/kpis.py and kpi/filters.py."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.colors as pcolors
import plotly.graph_objects as go
import streamlit as st

from kpi import filters as flt
from kpi import kpis as k

ROOT = Path(__file__).resolve().parent.parent
GEOJSON = ROOT / "data" / "clean" / "dc_zcta.geojson"
PRICE_COVERAGE = ROOT / "data" / "model" / "price_coverage_by_zip.csv"

# Colors (validated reference palette): categorical slots in fixed order, a one-hue
# sequential ramp for magnitude, and a blue/red diverging pair with a gray midpoint.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GRAY = "#9c9c9c"
SEQUENTIAL = ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
DIVERGING = [[0.0, "#ec4647"], [0.5, "#efefef"], [1.0, "#257de0"]]   # red = LTR wins, blue = STR wins
DC_CENTER = {"lat": 38.905, "lon": -77.02}


# ---------------------------------------------------------------- cached data (read-only)
@st.cache_resource(show_spinner="Loading the star schema…")
def model():
    return k.load_model()


@st.cache_resource(show_spinner=False)
def listings_all():
    return flt.listing_frame(model())


@st.cache_resource(show_spinner="Summing 2.5 million calendar nights…")
def calendar():
    return flt.calendar_summary(model())


@st.cache_resource(show_spinner=False)
def geojson():
    return json.loads(GEOJSON.read_text())


@st.cache_resource(show_spinner=False)
def price_coverage():
    return pd.read_csv(PRICE_COVERAGE, dtype={"zip": str})


# ---------------------------------------------------------------- shared filters
def current_filters():
    """The sidebar selection (widgets live in streamlit_app.py, so it is shared by every page)."""
    s = st.session_state
    return flt.Filters(snapshot_date_key=s.get("f_scrape", flt.LATEST_SCRAPE),
                       zips=s.get("f_zips", []), room_types=s.get("f_room", []),
                       license_statuses=s.get("f_license", []), host_types=s.get("f_host", []),
                       str_only=s.get("f_str", False))


def filter_summary(f):
    parts = [flt.scrape_label(f.snapshot_date_key)]
    for label, vals in [("ZIP", f.zips), ("Room", f.room_types), ("License", f.license_statuses),
                        ("Host", f.host_types)]:
        if vals:
            parts.append(f"{label}: {', '.join(map(str, vals))}")
    if f.str_only:
        parts.append("STR only (≤30-night minimum)")
    return " · ".join(parts)


def empty_state(what="listings"):
    """Shown instead of a chart when the filters leave nothing to plot."""
    st.info(f"No {what} match the current filters. Widen the selection in the sidebar "
            "(for example clear the ZIP or license filter).", icon="🔎")


# ---------------------------------------------------------------- formatting
def money(x, cents=False):
    if x is None or pd.isna(x):
        return "n/a"
    sign = "−" if x < 0 else ""
    return f"{sign}${abs(x):,.2f}" if cents else f"{sign}${abs(x):,.0f}"


def pct(x, digits=1):
    return "n/a" if x is None or pd.isna(x) else f"{x * 100:.{digits}f}%"


def num(x, digits=0):
    return "n/a" if x is None or pd.isna(x) else f"{x:,.{digits}f}"


# ---------------------------------------------------------------- charts
def style(fig, height=380, legend=True):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=10),
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                      font=dict(size=13), showlegend=legend, hoverlabel=dict(font_size=13),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0))
    fig.update_xaxes(showgrid=False, linecolor="rgba(128,128,128,0.4)")
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.18)", zeroline=False)
    fig.update_traces(selector=dict(type="bar"), marker_line_width=0)
    return fig


def _rings(geometry):
    """Outer rings of a Polygon or MultiPolygon as lists of (lon, lat)."""
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"][0]]
    return [poly[0] for poly in geometry["coordinates"]]


def zip_map(df, value_col, title, colorscale=None, fmt=",.1f", midpoint=None, hover_extra=None,
            zmax=None):
    """Map of one value per ZIP, drawn from the 2020 Census ZCTA shapes in data/clean/.

    Each ZIP is a filled polygon, so the map needs no basemap or downloaded outlines and works
    offline (safe for a live demo). ZIPs not in df are drawn as light outlines."""
    hover_extra = hover_extra or {}
    colorscale = colorscale or [[i / (len(SEQUENTIAL) - 1), c] for i, c in enumerate(SEQUENTIAL)]
    vals = df.set_index("zip")
    z = vals[value_col].astype(float)
    if midpoint is not None:
        lim = float(np.nanmax(np.abs(z - midpoint))) or 1.0
        lo, hi = midpoint - lim, midpoint + lim
    else:
        lo, hi = 0.0, float(zmax if zmax is not None else np.nanmax(z)) or 1.0

    fig = go.Figure()
    for feat in geojson()["features"]:
        code = feat["properties"]["zip"]
        has = code in z.index and pd.notna(z.get(code))
        if has:
            t = min(max((z[code] - lo) / (hi - lo), 0.0), 1.0)
            color = pcolors.sample_colorscale(colorscale, [t])[0]
            text = f"<b>ZIP {code}</b><br>{title}: {format(z[code], fmt.replace('$', ''))}"
            if "$" in fmt:
                text = text.replace(f"{title}: ", f"{title}: $").replace("$-", "−$")
            for col, (lab, f) in hover_extra.items():
                v = vals.at[code, col]
                if pd.notna(v):
                    sv = format(v, f.replace("$", ""))
                    text += f"<br>{lab}: {'$' if '$' in f else ''}{sv}"
        else:
            color, text = "rgba(200,200,200,0.15)", f"ZIP {code}: no data"
        for ring in _rings(feat["geometry"]):
            lon, lat = zip(*ring)
            fig.add_trace(go.Scatter(x=lon, y=lat, mode="lines", fill="toself", fillcolor=color,
                                     line=dict(color="white", width=1), hoveron="fills",
                                     text=text, hoverinfo="text", showlegend=False))
        if has:   # ZIP label at the ring's average point (largest ring)
            ring = max(_rings(feat["geometry"]), key=len)
            fig.add_annotation(x=np.mean([p[0] for p in ring]), y=np.mean([p[1] for p in ring]),
                               text=code[-3:], showarrow=False, font=dict(size=9, color="#191919"),
                               bgcolor="rgba(255,255,255,0.6)", borderpad=1)
    # invisible trace that carries the color bar
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", showlegend=False, hoverinfo="skip",
                             marker=dict(colorscale=colorscale, cmin=lo, cmax=hi, color=[lo],
                                         showscale=True,
                                         colorbar=dict(title=dict(text=title, side="right"),
                                                       thickness=12,
                                                       tickprefix="$" if "$" in fmt else ""))))
    fig.update_xaxes(visible=False)
    # one degree of longitude is cos(38.9°) ≈ 0.78 of a degree of latitude in DC
    fig.update_yaxes(visible=False, scaleanchor="x", scaleratio=1 / 0.78)
    fig.update_layout(height=470, margin=dict(l=0, r=0, t=10, b=0), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", hoverlabel=dict(font_size=13))
    return fig


def source_note(text):
    st.caption(text)


def nan_to_none(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else v
