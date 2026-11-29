# Final-Presentation

# World Bank Health and Wealth Country Dataset
One row per country for one recent year: life expectancy, GDP per capita, infant morality, and health expenditure (% of GDP). Data is pulled programmatically from the World Bank API, cleaned, merged, and validated.

## Team
- Sophia Tesfai
- Justis Rock
- Kalee Rogers

## Data sources
All acquired programmatically with Python requests. No manual downloads.

| Data | World Bank indicator / endpoint |
|---|---|
| Life expectancy at birth | SP.DYN.LE00.IN |
| GDP per capita (current US$) | NY.GDP.PCAP.CD |
| Infant mortality rate | SP.DYN.IMRT.IN |
| Current health expenditure (% of GDP) | SH.XPD.CHEX.GD.ZS |
| Country metadata (marks regions/aggregates) | /v2/country |

## Repo structure
```
01_acquire.py         # download raw JSON from the API
02_clean.py           # flatten, drop aggregates, fix types, de-duplicate
03_merge_validate.py  # merge, choose year, validate, write final CSV
requirements.txt
data/raw/             # untouched API JSON + retrieval time of each file
data/clean/           # country_health_wealth.csv (final output)
outputs/              # validation results and excluded-countries log
```

## How to run (raw to clean, no manual steps)
```bash
git clone https://github.com/cqh424-k-rogers/Final-Presentation.git
cd Final-Presentation
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python 01_acquire.py
python 02_clean.py
python 03_merge_validate.py
```
Run the scripts in this order. Each one reads only the output of the one before it.

## Secrets
None. The World Bank API is public and needs no key, login or token,
so there is nothing sensitive in this repo.

## Output
`data/clean/country_health_wealth.csv`: one row per country.

| Column | Meaning |
|---|---|
| country | Country name |
| country_code | World Bank / ISO3 code (unique key) |
| year | Year the values represent |
| life_expectancy | Years |
| gdp_per_capita | Current US$ |
| infant_mortality | Deaths per 1,000 live births |
| health_exp_pct_gdp | Current health spending, % of GDP |

## Data licence and credit
World Bank Open Data (https://data.worldbank.org), used under the World
Bank's open data terms (CC BY 4.0). Please credit the World Bank when
reusing the data.

## Reproducibility note
The World Bank revises past values and adds new years, so a fresh download
later can differ slightly. Each raw file records when it was retrieved.
