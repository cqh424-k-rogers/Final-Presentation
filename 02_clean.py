import json
from pathlib import Path

import pandas as pd

RAW_DIR = Path("data/raw")
CLEAN_DIR = Path("data/clean")
OUT_DIR = Path("outputs")
CLEAN_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

INDICATORS = ["life_expectancy", "gdp_per_capita", "infant_mortality", "health_exp_pct_gdp"]

log = {}  

def load_records(name):
    return json.loads((RAW_DIR / f"{name}.json").read_text())["records"]


# 1. Flatten nested JSON into one long table (one row per country-year-indicator)
raw = pd.concat(
    [pd.json_normalize(load_records(k)).assign(indicator_key=k) for k in INDICATORS],
    ignore_index=True,
)
log["rows_raw"] = len(raw)
print("Raw columns:", list(raw.columns))
print("Raw rows:", len(raw))

# 2. Country metadata: anything with region 'Aggregates' is a group, not a country
meta = pd.json_normalize(load_records("countries")).rename(columns={
    "id": "country_code",
    "name": "country_name",
    "region.value": "region",
    "incomeLevel.value": "income_level",
})
real = meta.loc[meta["region"] != "Aggregates",
                ["country_code", "country_name", "region", "income_level"]]
log["n_real_countries"] = len(real)
log["n_aggregates"] = int((meta["region"] == "Aggregates").sum())

# 3. Keep and rename the columns we need
long = raw.rename(columns={
    "countryiso3code": "country_code",
    "country.value": "country",
    "date": "year",
})[["indicator_key", "country_code", "country", "year", "value"]]

# 4. Drop aggregates by keeping only codes that belong to real countries
is_real = long["country_code"].isin(real["country_code"])
log["rows_aggregates_removed"] = int((~is_real).sum())
long = long[is_real].copy()
log["rows_after_aggregates"] = len(long)

# 5. Fix types: year arrives as text, value may be None
long["year"] = pd.to_numeric(long["year"]).astype(int)
long["value"] = pd.to_numeric(long["value"], errors="coerce")
log["null_values"] = int(long["value"].isna().sum())   # kept as NaN, not 0

# 6. Duplicates: each country-year-indicator should appear once
key = ["indicator_key", "country_code", "year"]
log["duplicate_rows"] = int(long.duplicated(key, keep=False).sum())
long = long.drop_duplicates(key, keep="first")
log["rows_after_dedupe"] = len(long)

# 7. Save
long.to_csv(CLEAN_DIR / "indicators_long.csv", index=False)
real.to_csv(CLEAN_DIR / "countries.csv", index=False)
(OUT_DIR / "clean_log.json").write_text(json.dumps(log, indent=2))

print(json.dumps(log, indent=2))
