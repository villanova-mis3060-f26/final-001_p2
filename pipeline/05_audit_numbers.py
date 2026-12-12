"""Stage 5: recompute every number in memo.pdf from the model and write audit.md.

Each number the memo states is listed in MEMO_CLAIMS with the value as printed. The script
recomputes it from data/model/ with the team's own KPI functions (kpi/kpis.py), compares the
two at the precision the memo prints, and writes audit.md with the status of each number.

Run from the repository folder:  python pipeline/05_audit_numbers.py
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from kpi import kpis  # noqa: E402  (the same functions the dashboard and tests use)

LATEST, FIRST = 20260919, 20251225     # snapshot_date_key of the latest and first complete scrape

model = kpis.load_model()
lv = kpis.listing_view(model)
latest = lv[lv["snapshot_date_key"] == LATEST]
first = lv[lv["snapshot_date_key"] == FIRST]
card = kpis.zip_scorecard(model, LATEST)                 # entire-home STRs, 90 nights
rated = card[card["ltr_annual_rent"].notna()]            # ZIPs with a Zillow rent index
z04 = card.set_index("zip").loc["20004"]
z32 = card.set_index("zip").loc["20032"]
hv = kpis.housing_view(model)
latest_index = (hv.sort_values("month_date_key").groupby("zip")
                  .agg(zori=("zori_monthly_rent", "last"), zhvi=("zhvi_home_value", "last")))
nights = kpis.calendar_view(model)
by_month = kpis.occupancy_by(nights, "month").set_index("month")["occupancy"]
fact = model["fact_listing_snapshot"]
housing_units = model["dim_zip"]["housing_units"].sum()

# (memo wording, value as printed in the memo, recomputed value, how printed, source)
MEMO_CLAIMS = [
    ("Active DC listings, Sep 2026 scrape", 6906, kpis.active_listings(latest), "int",
     "kpis.active_listings, snapshot 2026-09-19"),
    ("Listing growth since Dec 2025", 0.069,
     kpis.listing_growth(kpis.active_listings(first), kpis.active_listings(latest)), "pct1",
     "kpis.listing_growth, 2025-12-25 to 2026-09-19 (complete scrapes)"),
    ("Listings per 1,000 DC homes", 19.1,
     kpis.listings_per_1000_units(kpis.active_listings(latest), housing_units), "dec1",
     "kpis.listings_per_1000_units; housing units = sum of dim_zip.housing_units (ACS)"),
    ("Median nightly price, all DC listings", 211, kpis.median_nightly_price(latest), "int",
     "kpis.median_nightly_price, snapshot 2026-09-19"),
    ("Typical monthly rent (median of DC ZIPs, latest ZORI)", 2427,
     latest_index["zori"].dropna().median(), "int", "fact_zip_month_housing, latest ZORI per ZIP, median"),
    ("Typical home value (median of DC ZIPs, latest ZHVI)", 550862,
     latest_index["zhvi"].dropna().median(), "int", "fact_zip_month_housing, latest ZHVI per ZIP, median"),
    ("ZIPs compared (have a Zillow rent index)", 21, len(rated), "int",
     "kpis.zip_scorecard rows with a rent index"),
    ("ZIPs where STR at 90 nights beats a year of rent", 2, int((rated["str_minus_ltr"] > 0).sum()), "int",
     "kpis.zip_scorecard, str_minus_ltr > 0"),
    ("ZIPs where a year of rent wins", 19, int((rated["str_minus_ltr"] <= 0).sum()), "int",
     "kpis.zip_scorecard, str_minus_ltr <= 0"),
    ("Median break-even nightly rate across ZIPs", 324, rated["break_even_nightly_rate"].median(), "int",
     "kpis.break_even_nightly_rate (ZORI x 12 / 90), median over ZIPs with a rent index"),
    ("Median entire-home STR nightly price across ZIPs", 243, rated["median_nightly_price"].median(), "int",
     "kpis.median_nightly_price per ZIP (entire-home STRs), median over ZIPs with a rent index"),
    ("20004: STR minus a year of rent", 17469, z04["str_minus_ltr"], "int", "kpis.zip_scorecard, ZIP 20004"),
    ("20004: STR revenue at 90 nights", 50100, z04["str_revenue_at_cap"], "int", "kpis.zip_scorecard, ZIP 20004"),
    ("20004: a year of rent", 32631, z04["ltr_annual_rent"], "int", "kpis.zip_scorecard, ZIP 20004"),
    ("20004: median STR nightly price", 557, z04["median_nightly_price"], "int", "kpis.zip_scorecard, ZIP 20004"),
    ("20004: break-even nightly rate", 363, z04["break_even_nightly_rate"], "int", "kpis.zip_scorecard, ZIP 20004"),
    ("20004: entire-home STR listings", 14, z04["listings"], "int", "kpis.zip_scorecard, ZIP 20004"),
    ("20004: share booked 90+ nights last year", 0.143, z04["share_reaching_cap"], "pct1",
     "kpis.share_reaching_cap, ZIP 20004"),
    ("20032: STR minus a year of rent", 1172, z32["str_minus_ltr"], "int", "kpis.zip_scorecard, ZIP 20032"),
    ("Calendar occupancy, next 12 months", 0.358, kpis.calendar_occupancy(nights), "pct1",
     "kpis.calendar_occupancy, fact_calendar_night"),
    ("Occupancy in September (peak)", 0.521, by_month.get(9), "pct1", "kpis.occupancy_by(month)"),
    ("Occupancy in February (low)", 0.247, by_month.get(2), "pct1", "kpis.occupancy_by(month)"),
    ("Licensed share of listings", 0.516, kpis.licensed_share(latest), "pct1", "kpis.licensed_share, 2026-09-19"),
    ("Multi-listing-host share", 0.660, kpis.multi_listing_host_share(latest), "pct1",
     "kpis.multi_listing_host_share, 2026-09-19"),
    ("Share of listing records with no usable price (all 4 scrapes)", 0.48,
     fact["price_actual"].isna().mean(), "pct0", "fact_listing_snapshot.price_actual is null"),
    ("Imputed-price share, Sep 2026 scrape", 0.134, kpis.imputed_price_share(latest), "pct1",
     "kpis.imputed_price_share, 2026-09-19"),
    ("Listing records across the four scrapes", 23625, len(fact), "int", "fact_listing_snapshot rows"),
    ("Calendar nights (2.5 million)", 2_500_000, len(model["fact_calendar_night"]), "mil1",
     "fact_calendar_night rows"),
    ("Nights at the median price that equal a month of typical rent (about 12)", 12,
     latest_index["zori"].dropna().median() / kpis.median_nightly_price(latest), "int",
     "typical monthly rent / median nightly price"),
    ("Typical STR price short of break-even (about $80)", 80,
     rated["break_even_nightly_rate"].median() - rated["median_nightly_price"].median(), "r10",
     "median break-even rate minus median entire-home STR price"),
    ("KPI and filter tests (pytest)", 36,
     sum(t.read_text(encoding="utf-8").count("\ndef test_") for t in (ROOT / "tests").glob("test_*.py")), "int",
     "count of test functions in tests/test_*.py"),
    ("Validation checks passed", 74,
     sum(1 for line in (ROOT / "data/model/validation_results.md").read_text(encoding="utf-8").splitlines()
         if line.rstrip().endswith("| PASS |")), "int", "data/model/validation_results.md (04_validate.py)"),
]

FMT = {"int": lambda v: f"{v:,.0f}", "dec1": lambda v: f"{v:,.1f}",
       "pct0": lambda v: f"{v:.0%}", "pct1": lambda v: f"{v:.1%}",
       "mil1": lambda v: f"{v / 1e6:.1f} million", "r10": lambda v: f"about ${round(v / 10) * 10:,.0f}"}

rows, bad = [], 0
for i, (claim, memo, actual, how, source) in enumerate(MEMO_CLAIMS, 1):
    f = FMT[how]
    ok = pd.notna(actual) and f(memo) == f(actual)
    bad += not ok
    rows.append({"#": i, "Number in the memo": claim, "Memo says": f(memo),
                 "Recomputed": f(actual) if pd.notna(actual) else "n/a",
                 "Status": "correct" if ok else "MISMATCH", "Produced by": source})
audit = pd.DataFrame(rows)

lines = ["| " + " | ".join(audit.columns) + " |", "|" + "---|" * len(audit.columns)]
lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in audit.itertuples(index=False)]
(ROOT / "audit.md").write_text(
    "# Accuracy audit of memo.pdf\n\n"
    "_Generated by `pipeline/05_audit_numbers.py`, which recomputes every number in the memo from "
    "`data/model/` with the KPI functions in `kpi/kpis.py` and compares it at the precision the memo "
    "prints. Rerun it after any change to the memo or the model._\n\n"
    f"**{len(audit) - bad} of {len(audit)} numbers correct, {bad} mismatched.**\n\n"
    + "\n".join(lines) + "\n\n"
    "## Errors caught in AI drafts\n\n"
    "Every AI-assisted step is logged in `ai_log.md`. Errors we caught in Claude's drafts:\n\n"
    "- **Cleaning (M2):** the first `02_clean.py` deleted 913 reviews as duplicate IDs. Checking the raw "
    "file showed they were the same review attached to 2–4 linked listings; Claude's first explanation "
    "(IDs garbled as numbers) was also wrong. Now kept and flagged `is_shared_review`.\n"
    "- **Cleaning (M2):** 57 listings with a blank minimum stay were counted as \"not STR\"; now unknown.\n"
    "- **Validation (M3):** the first `04_validate.py` counted empty Zillow cells as values, giving 2 false "
    "failures (2,982 vs. 2,215).\n"
    "- **Documentation (M3):** two numbers in the draft `model_design.md` were wrong (price coverage 82–94% "
    "instead of 81–94%; 22 ZIPs with a rent index instead of 21).\n"
    "- **Dashboard (M4):** the first maps used a downloaded basemap and drew blank without internet.\n"
    "- **Memo (M4):** the memo was drafted with Claude; every number in it is checked in the table above.\n",
    encoding="utf-8")

print(audit[["#", "Memo says", "Recomputed", "Status"]].to_string(index=False))
print(f"\n{len(audit) - bad} of {len(audit)} correct. audit.md written.")
