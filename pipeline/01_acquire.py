"""Stage 1: download every raw file and record it in data/raw/manifest.csv.

Sources (three independent publishers, all acquired by code):
  1. Inside Airbnb   - listings (4 snapshots), calendar and reviews (latest snapshot)
  2. Zillow Research - ZORI rent index and ZHVI home value index by ZIP
  3. U.S. Census     - ACS 5-year estimates by ZCTA (API) and ZCTA boundary shapes

Rules:
  * Files are saved exactly as downloaded and never edited.
  * A file that already exists is NOT downloaded again (cache). Run with --force
    to re-download everything.
  * The Census API key is read from the .env file (CENSUS_API_KEY=...), never
    hard-coded and never committed.

Run from the repository folder:  python pipeline/01_acquire.py
"""
import json
import os
import sys
from datetime import datetime, timezone

import geopandas as gpd
import pandas as pd
import requests
from dotenv import load_dotenv

import config

FORCE = "--force" in sys.argv
session = requests.Session()
session.headers["User-Agent"] = config.USER_AGENT


def download(url, dest, params=None):
    """Save url to dest unchanged. Returns True if a new file was downloaded."""
    if dest.exists() and not FORCE:
        print(f"  cached   {dest.relative_to(config.ROOT)}")
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  download {url}")
    with session.get(url, params=params, stream=True, timeout=300) as r:
        if r.status_code == 404:
            sys.exit(f"\nNot found (404): {url}\nThe file may have been removed. "
                     "Check the publisher's download page and update pipeline/config.py.")
        r.raise_for_status()
        part = dest.with_name(dest.name + ".part")   # write to a temp name first,
        with open(part, "wb") as f:                  # so a broken download never
            for chunk in r.iter_content(1 << 20):    # looks like a finished file
                f.write(chunk)
    part.replace(dest)
    return True


def count_rows(path):
    """Number of data rows in a raw file (header not counted)."""
    name = path.name
    if name.endswith((".csv", ".csv.gz")):
        # pandas handles quoted text with line breaks, so this is a true row count
        return len(pd.read_csv(path, usecols=[0], low_memory=False))
    if name.endswith(".json"):
        return len(json.loads(path.read_text())) - 1          # first row is the header
    if name.endswith(".zip"):
        return len(gpd.read_file(path, ignore_geometry=True))  # shapes in the shapefile
    return None


# ------------------------------------------------------------------ manifest
if config.MANIFEST.exists():
    manifest = pd.read_csv(config.MANIFEST).set_index("file").to_dict("index")
else:
    manifest = {}


def record(dest, source, publisher, url, downloaded):
    key = dest.relative_to(config.ROOT).as_posix()
    if downloaded or key not in manifest:
        manifest[key] = {
            "source": source,
            "publisher": publisher,
            "url": url,
            "retrieved_utc": datetime.fromtimestamp(dest.stat().st_mtime, timezone.utc)
                                     .strftime("%Y-%m-%d %H:%M"),
            "rows": count_rows(dest),
            "bytes": dest.stat().st_size,
        }
        print(f"           {manifest[key]['rows']:,} rows")


# ------------------------------------------------------------------ 1. Inside Airbnb
print("Inside Airbnb")
for snap in config.AIRBNB_SNAPSHOTS:
    url = f"{config.AIRBNB_BASE}/{snap}/data/listings.csv.gz"
    dest = config.RAW / "insideairbnb" / f"listings_{snap}.csv.gz"
    record(dest, f"Listings, scraped {snap}", "Inside Airbnb (CC BY 4.0)", url,
           download(url, dest))

for kind in ["calendar", "reviews"]:
    url = f"{config.AIRBNB_BASE}/{config.AIRBNB_LATEST}/data/{kind}.csv.gz"
    dest = config.RAW_LARGE / "insideairbnb" / f"{kind}_{config.AIRBNB_LATEST}.csv.gz"
    record(dest, f"{kind.title()}, scraped {config.AIRBNB_LATEST}", "Inside Airbnb (CC BY 4.0)",
           url, download(url, dest))

# ------------------------------------------------------------------ 2. Zillow
print("Zillow Research")
for name, url in [("zori", config.ZILLOW_ZORI_URL), ("zhvi", config.ZILLOW_ZHVI_URL)]:
    dest = config.RAW_LARGE / "zillow" / url.rsplit("/", 1)[1]
    record(dest, f"{name.upper()} by ZIP, monthly", "Zillow Group (Zillow Research)", url,
           download(url, dest))

# ------------------------------------------------------------------ 3. Census
print("U.S. Census Bureau")
load_dotenv(config.ROOT / ".env")
key = os.getenv("CENSUS_API_KEY")
if not key:
    sys.exit("CENSUS_API_KEY is missing. Create a file named .env in the repository "
             "folder containing the line  CENSUS_API_KEY=your_key_here")

public_url = (f"{config.ACS_URL}?get=NAME," + ",".join(config.ACS_VARIABLES)
              + "&for=zip%20code%20tabulation%20area:*")      # the key is NOT in the manifest
dest = config.RAW / "census" / f"acs5_{config.ACS_YEAR}_zcta.json"
record(dest, f"ACS 5-year {config.ACS_YEAR - 4}-{config.ACS_YEAR}, all ZCTAs", "U.S. Census Bureau",
       public_url, download(public_url, dest, params={"key": key}))

dest = config.RAW_LARGE / "census" / config.ZCTA_SHAPES_URL.rsplit("/", 1)[1]
record(dest, "2020 ZCTA boundaries (cartographic, 1:500k)", "U.S. Census Bureau",
       config.ZCTA_SHAPES_URL, download(config.ZCTA_SHAPES_URL, dest))

# ------------------------------------------------------------------ samples of large files
# Files in data/raw/large/ are too big for GitHub, so a small sample of each is
# committed instead (instructions, Section 7). Samples are copies of raw rows;
# reviewer names and review text are left out because they are personal data.
print("Samples of large files -> data/raw/samples/")
samples = config.RAW / "samples"
samples.mkdir(parents=True, exist_ok=True)
large_air = config.RAW_LARGE / "insideairbnb"
pd.read_csv(large_air / f"calendar_{config.AIRBNB_LATEST}.csv.gz", nrows=1000, dtype=str) \
  .to_csv(samples / f"calendar_{config.AIRBNB_LATEST}_first1000.csv", index=False)
pd.read_csv(large_air / f"reviews_{config.AIRBNB_LATEST}.csv.gz", nrows=1000, dtype=str,
            usecols=["listing_id", "id", "date"]) \
  .to_csv(samples / f"reviews_{config.AIRBNB_LATEST}_first1000_ids_dates.csv", index=False)
for url in [config.ZILLOW_ZORI_URL, config.ZILLOW_ZHVI_URL]:
    name = url.rsplit("/", 1)[1]
    z = pd.read_csv(config.RAW_LARGE / "zillow" / name, dtype=str)
    z[z["State"] == "DC"].to_csv(samples / name.replace(".csv", "_DC_rows.csv"), index=False)

# ------------------------------------------------------------------ save manifest
out = pd.DataFrame.from_dict(manifest, orient="index").rename_axis("file").reset_index()
out.to_csv(config.MANIFEST, index=False)
print(f"\nManifest written: {config.MANIFEST.relative_to(config.ROOT)} ({len(out)} files)")
print(out[["file", "rows"]].to_string(index=False))
