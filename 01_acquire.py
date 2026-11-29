"""

import json
import time
import datetime as dt
from pathlib import Path

import requests

BASE = "https://api.worldbank.org/v2"

INDICATORS = {
    "life_expectancy":    "SP.DYN.LE00.IN",
    "gdp_per_capita":     "NY.GDP.PCAP.CD",
    "infant_mortality":   "SP.DYN.IMRT.IN",
    "health_exp_pct_gdp": "SH.XPD.CHEX.GD.ZS",
}

YEAR_RANGE = "2015:2024"
RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)


def fetch_all(path, params=None, per_page=1000, retries=3):
    """Download every page of an API endpoint and return (records, url)."""
    params = dict(params or {})
    url = f"{BASE}/{path}"
    records, page = [], 1

    while True:
        query = {**params, "format": "json", "per_page": per_page, "page": page}

        for attempt in range(retries):
            try:
                response = requests.get(url, params=query, timeout=60)
                response.raise_for_status()
                payload = response.json()
                break
            except (requests.RequestException, ValueError):
                if attempt == retries - 1:
                    raise
                time.sleep(2 ** attempt)   # wait 1s, 2s, then give up

        # The API returns [metadata, records]. An error is a one-item list.
        if len(payload) < 2 or payload[1] is None:
            raise RuntimeError(f"Unexpected response: {str(payload)[:300]}")

        meta, rows = payload
        records.extend(rows)

        if page >= int(meta["pages"]):
            return records, response.url
        page += 1


def save_raw(name, path, params=None):
    """Fetch an endpoint and write the raw records plus a retrieval record."""
    records, url = fetch_all(path, params)
    out = {
        "url": url,
        "retrieved_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "n_records": len(records),
        "records": records,
    }
    (RAW_DIR / f"{name}.json").write_text(json.dumps(out))
    print(f"{name:20s} {len(records):>6,} records saved")


if __name__ == "__main__":
    for name, code in INDICATORS.items():
        save_raw(name, f"country/all/indicator/{code}", {"date": YEAR_RANGE})
    save_raw("countries", "country") 
