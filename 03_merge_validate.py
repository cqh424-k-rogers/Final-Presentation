import json
from functools import reduce
from pathlib import Path

import numpy as np
import pandas as pd
import requests

BASE = "https://api.worldbank.org/v2"
CLEAN_DIR = Path("data/clean")
OUT_DIR = Path("outputs")
OUT_DIR.mkdir(parents=True, exist_ok=True)

INDICATORS = {
    "life_expectancy":    "SP.DYN.LE00.IN",
    "gdp_per_capita":     "NY.GDP.PCAP.CD",
    "infant_mortality":   "SP.DYN.IMRT.IN",
    "health_exp_pct_gdp": "SH.XPD.CHEX.GD.ZS",
}
COLS = list(INDICATORS)
MIN_COMPLETE_COUNTRIES = 150   # a year must give at least this many complete countries

# allowed ranges for the validation step
RANGES = {
    "life_expectancy":    (40, 90),
    "gdp_per_capita":     (100, 250_000),
    "infant_mortality":   (0, 150),
    "health_exp_pct_gdp": (0.5, 30),
}

summary = {}

# 1. Load the output of 02_clean.py
long = pd.read_csv(CLEAN_DIR / "indicators_long.csv")
real = pd.read_csv(CLEAN_DIR / "countries.csv")
summary["rows_long_input"] = len(long)

# 2. Outer-merge the four indicators on country_code + year.
#    Outer (not inner) so unmatched country-years stay visible.
frames = [
    long[long["indicator_key"] == k][["country_code", "year", "value"]].rename(columns={"value": k})
    for k in COLS
]
merged = reduce(lambda a, b: a.merge(b, on=["country_code", "year"], how="outer"), frames)
merged = merged.merge(real[["country_code", "country_name"]], on="country_code", how="left")
merged["n_indicators"] = merged[COLS].notna().sum(axis=1)
summary["country_year_keys_after_merge"] = len(merged)

# 3. For each year, how many countries have all four indicators?
coverage = merged.groupby("year").agg(
    has_all_four=("n_indicators", lambda s: int((s == 4).sum())),
    life_expectancy=("life_expectancy", lambda s: int(s.notna().sum())),
    gdp_per_capita=("gdp_per_capita", lambda s: int(s.notna().sum())),
    infant_mortality=("infant_mortality", lambda s: int(s.notna().sum())),
    health_exp_pct_gdp=("health_exp_pct_gdp", lambda s: int(s.notna().sum())),
)
print(coverage.to_string())
summary["coverage_by_year"] = coverage.reset_index().to_dict("records")

# 4. Choose the most recent year with enough complete countries
eligible = coverage[coverage["has_all_four"] >= MIN_COMPLETE_COUNTRIES]
if len(eligible) > 0:
    target_year = int(eligible.index.max())
else:
    target_year = int(coverage["has_all_four"].idxmax())
summary["target_year"] = target_year
summary["complete_in_latest_year"] = int(coverage.loc[coverage.index.max(), "has_all_four"])
summary["complete_in_target_year"] = int(coverage.loc[target_year, "has_all_four"])
print(f"\nChosen year: {target_year}")

# 5. Match rates in the target year (share of real countries with each indicator)
yr = merged[merged["year"] == target_year]
n_real = len(real)
summary["match_rates_pct"] = {k: round(float(yr[k].notna().sum() / n_real * 100), 1) for k in COLS}

# 6. Final table: target year, complete cases only
final = (
    yr[yr["n_indicators"] == 4]
    .rename(columns={"country_name": "country"})
    [["country", "country_code", "year"] + COLS]
    .sort_values("country")
    .reset_index(drop=True)
)
final.to_csv(CLEAN_DIR / "country_health_wealth.csv", index=False)
summary["final_rows"] = len(final)
summary["final_columns"] = list(final.columns)

# 7. Exclusion log: every real country that is not in the final table, and why
yr_idx = yr.set_index("country_code")
excluded = real[~real["country_code"].isin(final["country_code"])].copy()


def missing_for(code):
    if code not in yr_idx.index:
        return "all (no data for this year)"
    row = yr_idx.loc[code]
    return ", ".join(k for k in COLS if pd.isna(row[k]))


excluded["missing_indicators"] = excluded["country_code"].map(missing_for)
excluded.to_csv(OUT_DIR / "excluded_countries.csv", index=False)
summary["excluded_countries"] = len(excluded)

# 8. Bias check: who was dropped, by income group and region?
def dropped_table(column):
    t = pd.DataFrame({
        "in_universe": real[column].value_counts(),
        "kept": real[real["country_code"].isin(final["country_code"])][column].value_counts(),
    }).fillna(0).astype(int)
    t["dropped"] = t["in_universe"] - t["kept"]
    t["pct_dropped"] = (t["dropped"] / t["in_universe"] * 100).round(1)
    return t


by_income = dropped_table("income_level")
by_region = dropped_table("region")
print("\nDropped by income group:\n", by_income.to_string())
print("\nDropped by region:\n", by_region.to_string())
summary["dropped_by_income"] = by_income.reset_index(names="group").to_dict("records")
summary["dropped_by_region"] = by_region.reset_index(names="group").to_dict("records")

# 9. Validation checks
checks = {
    "country_code is unique": bool(final["country_code"].is_unique),
    "country name is unique": bool(final["country"].is_unique),
    "country_code is 3 letters": bool(final["country_code"].str.fullmatch(r"[A-Z]{3}").all()),
    "only one year present": bool(final["year"].nunique() == 1),
    "no nulls in any column": bool(final.isna().sum().sum() == 0),
    "only real countries (no aggregates)": bool(final["country_code"].isin(real["country_code"]).all()),
}
out_of_range = {}
for col, (lo, hi) in RANGES.items():
    bad = final[(final[col] < lo) | (final[col] > hi)][["country", col]]
    out_of_range[col] = bad.values.tolist()
    checks[f"{col} within [{lo}, {hi}]"] = bad.empty
for name, ok in checks.items():
    print(("PASS  " if ok else "FAIL  ") + name)
for col, rows in out_of_range.items():
    if rows:
        print("  out of range:", col, rows)
summary["checks"] = checks
summary["out_of_range"] = out_of_range
summary["summary_statistics"] = final[COLS].describe().round(2).to_dict()

# 10. Spot check against the source: re-query the live API for 3 random countries
rng = np.random.default_rng(42)
sample_codes = list(rng.choice(final["country_code"], size=3, replace=False))
spot = []
for iso in sample_codes:
    row = final.set_index("country_code").loc[iso]
    for key, code in INDICATORS.items():
        r = requests.get(
            f"{BASE}/country/{iso}/indicator/{code}",
            params={"date": str(target_year), "format": "json"},
            timeout=60,
        ).json()
        live = r[1][0]["value"] if len(r) > 1 and r[1] else None
        spot.append({
            "country": row["country"],
            "indicator": key,
            "our_csv": round(float(row[key]), 3),
            "live_api": None if live is None else round(float(live), 3),
            "match": live is not None and bool(np.isclose(float(row[key]), float(live))),
        })
spot = pd.DataFrame(spot)
print("\n", spot.to_string(index=False))
summary["spot_check"] = spot.to_dict("records")
summary["spot_check_matches"] = f"{int(spot['match'].sum())}/{len(spot)}"

# 11. Save the summary
(OUT_DIR / "validation_summary.json").write_text(json.dumps(summary, indent=2, default=str))

print("\n=== NUMBERS FOR THE SLIDES ===")
print("target year:", target_year)
print("complete countries: latest year", summary["complete_in_latest_year"], "| target year", summary["complete_in_target_year"])
print("final rows x cols:", len(final), "x", final.shape[1])
print("excluded countries:", len(excluded))
print("match rates (%):", summary["match_rates_pct"])
print("all checks pass:", all(checks.values()))
print("spot check:", summary["spot_check_matches"])
