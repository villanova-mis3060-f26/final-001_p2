"""About & Definitions: the user, the questions, KPI definitions, sources and data limits."""
import re

import streamlit as st

from dashboard import ui

st.title("About this screen")

st.markdown("""
**Who it is for.** A DC homeowner-investor who already owns a primary residence in the District and
is shopping for a second property.

**The decision.** Which DC ZIP codes to target, and whether to plan for a conventional long-term
rental (LTR) or a short-term rental (STR, stays of 30 nights or fewer). DC caps whole-home
"vacation rental" nights at **90 a year**, and the proposed 2026 Short-Term Rental Regulation
Amendment Act would allow a second licensed property under the same cap. So the core question is
whether 90 STR nights can beat 12 months of rent in a given ZIP.
""")

st.subheader("Where each question is answered")
st.markdown("""
| # | Business question | Page |
|---|---|---|
| Q1 | **STR vs. LTR.** In which ZIPs do 90 STR nights beat a year of rent, and what is the break-even nightly rate? | ZIP Scorecard |
| Q2 | **Yield.** What gross yield does each strategy earn on typical home values, and how have rents and values trended? | ZIP Scorecard (select a ZIP) |
| Q3 | **Saturation.** How many listings per 1,000 housing units, and how did counts change across the four scrapes? | Market Overview |
| Q4 | **Licensing and host type.** How do licensed, multi-listing-host and entire-home listings differ? | Hosts & Licensing |
| Q5 | **Demand timing.** Which months and weekdays carry demand, and which ZIPs can fill 90 nights? | Demand & Seasonality |

**How to use it.** The sidebar filters apply to every page. On the ZIP Scorecard, click a row
(or pick a ZIP below the table) to drill down to that ZIP's rent and home-value history and its
individual listings.
""")

st.subheader("KPI definitions")
st.caption("From kpi_dictionary.md in the repository. Every KPI is computed in kpi/kpis.py and "
           "tested with known-answer pytest tests.")
text = (ui.ROOT / "kpi_dictionary.md").read_text(encoding="utf-8")
table = re.search(r"(\| # \| KPI \|.*?)(?:\n\n)", text, re.S)
if table:
    lines = table.group(1).splitlines()
    # keep #, KPI, meaning, formula, additivity (drop filter and test columns for readability)
    keep = []
    for ln in lines:
        cells = ln.strip().strip("|").split("|")
        keep.append("| " + " | ".join(c.strip() for c in cells[:5]) + " |")
    st.markdown("\n".join(keep))
st.markdown("""
**Rules for rates.** Every rate or average is computed from summed numerators and summed
denominators, never by averaging rates already computed for smaller groups. Listing counts are a
snapshot: they can be added across ZIPs but never across scrape dates. Zillow values are levels:
one month at a time, never summed.
""")

st.subheader("Data sources")
st.markdown("""
| Source | Publisher | What we use | Retrieved |
|---|---|---|---|
| [Inside Airbnb](https://insideairbnb.com/get-the-data/) (CC BY 4.0) | Inside Airbnb | Listings from 4 quarterly scrapes (2025-12-25, 2026-03-27, 2026-06-24, 2026-09-19); calendar of 2,520,690 future nights from the 2026-09-19 scrape | Nov 30, 2026 |
| [Zillow Research](https://www.zillow.com/research/data/) | Zillow Group | ZORI typical monthly rent and ZHVI typical home value, by ZIP and month | Nov 30, 2026 |
| [Census Data API](https://www.census.gov/data/developers/data-sets/acs-5year.html), ACS 5-year 2020–2024; 2020 ZCTA boundaries | U.S. Census Bureau | Housing units, renter share, median rent and income by ZCTA; ZCTA shapes to place listings in ZIPs | Nov 30, 2026 |

DC rules: [DLCP Short-Term Rental Guide](https://dlcp.dc.gov). Model: three fact tables
(listing × scrape, listing × night, ZIP × month) sharing a conformed ZIP dimension that joins all
three publishers (see model_design.md).
""")

st.subheader("Limits of the data")
st.markdown("""
- **Prices are listed prices, not prices paid.** Inside Airbnb published no prices for the
  2025-12-25 and 2026-03-27 scrapes, so price and revenue figures use only 2026-06-24 and
  2026-09-19. In those two scrapes, 1,649 blank prices were filled with the median price of similar
  listings (same ZIP, room type and bedrooms where possible) and flagged as imputed.
- **Nights booked** are Inside Airbnb's review-based estimate for the last 12 months.
- **Calendar "unavailable" nights** include both bookings and nights the host blocked, so calendar
  occupancy overstates real demand.
- **The 2026-03-27 scrape is incomplete** (about half the listings) and is left out of growth figures.
- **Gross yield is before costs** (mortgage, taxes, cleaning, platform fees, furnishing, vacancy).
- **Listing locations are shifted slightly** for privacy; 81 listings outside every ZIP
  polygon were assigned to the nearest ZIP within 500 m.
- ZIPs 20006, 20045 and 20052 have no Zillow rent index, so STR vs. LTR cannot be compared there.
""")

st.subheader("Price coverage by ZIP (2026-09-19 scrape, all listings)")
cov = ui.price_coverage()
st.dataframe(cov, hide_index=True, width="stretch", column_config={
    "zip": "ZIP", "listings": st.column_config.NumberColumn("Listings", format="%d"),
    "actual_price": st.column_config.NumberColumn("With a published price", format="%d"),
    "actual_price_share": st.column_config.ProgressColumn("Actual-price share", format="percent",
                                                          min_value=0, max_value=1)})

st.divider()
st.caption("MIS3060 Business Intelligence with AI, Villanova University, Fall 2026. Team: Ian Imossi "
           "(data engineer), Tory Gauthier (modeler), Jacob Srivastava (dashboard and story lead). "
           "Built with Streamlit; code and pipeline in the team repository.")
