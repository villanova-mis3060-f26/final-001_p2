"""DC Short-Term Rental Investment Screen: Streamlit entry point.

Run locally:   streamlit run streamlit_app.py
The sidebar filters are drawn here, on every page run, so one selection is shared by all pages.
Pages are in app_pages/; KPI logic is in kpi/ (no Streamlit code there).
"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))   # so `kpi` and `dashboard` import on Cloud

from dashboard import ui            # noqa: E402
from kpi import filters as flt      # noqa: E402

st.set_page_config(page_title="DC STR Investment Screen", page_icon="🏠", layout="wide")

lv = ui.listings_all()

# ---------------------------------------------------------------- shared filters (sidebar)
with st.sidebar:
    st.markdown("### Filters")
    st.caption("Shared by every page.")
    scrapes = sorted(lv["snapshot_date_key"].unique(), reverse=True)
    st.selectbox("Inside Airbnb scrape", scrapes, key="f_scrape", format_func=flt.scrape_label,
                 help="Listing counts are a snapshot: each scrape is shown on its own, never added "
                      "together. Prices exist only in the 2026-06-24 and 2026-09-19 scrapes.")
    zips = sorted(z for z in lv["zip"].dropna().unique() if z != "Unknown")
    st.multiselect("ZIP code", zips, key="f_zips", placeholder="All ZIPs")
    st.multiselect("Room type", sorted(lv["room_type"].dropna().unique()), key="f_room",
                   placeholder="All room types")
    st.multiselect("License status", sorted(lv["license_status"].dropna().unique()),
                   key="f_license", placeholder="All statuses")
    st.multiselect("Host type", sorted(h for h in lv["host_type"].dropna().unique() if h != "Unknown"),
                   key="f_host", placeholder="All hosts")
    st.toggle("Short-term rentals only", key="f_str",
              help="Keep listings with a minimum stay of 30 nights or fewer (DC's STR definition). "
                   "Listings with an unknown minimum stay are dropped.")

    def _reset():
        for key in ["f_zips", "f_room", "f_license", "f_host"]:
            st.session_state[key] = []
        st.session_state["f_str"] = False
        st.session_state["f_scrape"] = flt.LATEST_SCRAPE
        st.session_state.pop("drill_zip", None)

    st.button("Reset filters", on_click=_reset, width="stretch")
    st.divider()
    st.caption("Data: Inside Airbnb (CC BY 4.0), Zillow Research, U.S. Census Bureau ACS 2020–2024. "
               "See the About page.")

# ---------------------------------------------------------------- pages
pages = [
    st.Page("app_pages/overview.py", title="Market Overview", icon="📊", default=True),
    st.Page("app_pages/scorecard.py", title="ZIP Scorecard: STR vs. LTR", icon="⚖️"),
    st.Page("app_pages/host_license.py", title="Hosts & Licensing", icon="🪪"),
    st.Page("app_pages/seasonality.py", title="Demand & Seasonality", icon="📅"),
    st.Page("app_pages/about.py", title="About & Definitions", icon="ℹ️"),
]
st.navigation(pages).run()
