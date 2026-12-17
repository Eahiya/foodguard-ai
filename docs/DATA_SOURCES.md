# Data sources

This page lists every source FoodGuard AI uses: what it is, its licence, how often it
updates, how the app reads it, and how to check it yourself.

> **Status: the connectors have not been checked against live data yet.**
> They were built in a sandbox that could not reach any of these hosts. So each connector
> follows the publisher's documented format and is tested against small fixture files in
> `ml/tests/fixtures/`. Before you trust real-data output, run each probe below on a
> machine with internet access and compare what it prints with what the connector
> expects. The probes print the real columns; they do not change anything.
>
> ```bash
> make probe            # runs every connector with --probe
> ```

Until that is done, use **Demo Mode** (`DEMO_MODE=true`, the default). Demo data is
synthetic, and every view labels it so.

## How the sources fit together

| Group | Source | Used for | Publication lag we assume |
|---|---|---|---|
| Domestic prices | WFP Global Food Prices (HDX) | The target series: monthly national median price | 0 months |
| Domestic prices | FAO GIEWS FPMA (manual export) | Cross-check and international export quotes | 0 months |
| International | World Bank Pink Sheet | International grain and oil prices, Brent crude, urea | 1 month |
| International | FAO Food Price Index | Global food price level | 1 month |
| Structural | FAOSTAT production and trade | Import dependency ratio (annual) | Year − 2 (what was published by then) |
| Exchange rate | Implied from WFP + World Bank WDI | Local-currency / USD rate | 0 months |
| Weather | ERA5 (Copernicus) or Open-Meteo archive | Rainfall and temperature anomalies | 1 month |
| Conflict | ACLED (API or HDX aggregates) | Events and fatalities per month | 1 month |
| Population | World Bank WDI | People exposed (not a model input) | — |

"Publication lag" means a forecast made in month *t* only sees source data dated
*t − lag* or earlier. That is what keeps the back-tests honest. The lags live in
`ml/foodguard_ml/config.py` (`PUBLICATION_LAG_MONTHS`), and the feature builder
enforces them.

Every download is logged in the `ingestion_runs` table: source, start and finish time,
row count and status. The status is `success`, `failed`, or `unavailable` (no network or
no key). Raw files go to `ml/data/raw/<source>/`, and cleaned tables go to
`ml/data/interim/`.

---

## WFP Global Food Prices (HDX)

- **What:** market-level food prices that WFP collects, one CSV per country.
- **Where:** HDX datasets `wfp-food-prices-for-<country>`, organisation `wfp`.
  They are found through the CKAN API (`package_search`).
- **Licence:** CC BY-IGO 3.0. **Attribution:** "Source: World Food Programme (WFP),
  via the Humanitarian Data Exchange."
- **Updates:** WFP refreshes the files roughly weekly. New months arrive with a short delay.
- **How we read it:**
  - We use the main price file, not the "qc" file.
  - We drop the HXL tag row (the second row, starting `#date`) and rows with no price.
  - Columns we expect: `date, admin1, admin2, market, latitude, longitude, category,
    commodity, unit, priceflag, pricetype, currency, price, usdprice`.
- **Turning it into the panel:**
  - Commodity names are mapped to our four commodities in
    `ml/foodguard_ml/reference/commodity_map.csv`. Unmapped names are dropped, and
    `series_choices.csv` reports them.
  - Prices are converted to price per kg, or per litre for oil (density 0.92 kg/L).
  - For each country and commodity we keep one series: the (WFP commodity, price type)
    pair with the longest history. If two are equally long, Retail wins.
  - The monthly value is the median across markets, and `n_markets` records how many
    markets reported.
  - Gaps of up to 2 months are forward-filled and flagged `imputed`. Longer gaps stay
    empty.
  - For the Markets tab, each market's own monthly median for the same chosen series,
    in the same units, is kept for the last 60 months (`MARKET_MONTHS`) and loaded into
    `markets` and `price_observations`. Market prices are never forward-filled.
- **Probe:**

  ```bash
  python -m foodguard_ml.ingest.wfp_hdx --probe --countries IND
  ```

## FAO GIEWS FPMA (manual)

- **What:** the FAO Food Price Monitoring and Analysis tool. It has domestic and export
  price series.
- **Licence:** FAO open data licence (CC BY-NC-SA 3.0 IGO for most FAO content). Check the
  terms shown in the tool. **Attribution:** "Source: FAO GIEWS FPMA Tool."
- **Updates:** monthly.
- **Why manual:** FPMA has no stable public download API, so you export the series by hand:
  1. Open the FPMA Tool (fpma.fao.org, then "FPMA Tool").
  2. Pick the country, market and commodity series you want, or the international export
     quotations.
  3. Export or download as CSV.
  4. Save the file in `ml/data/manual/fpma/` (any file name ending in `.csv`).
- **Columns detected:**
  - Date: `date`, `period` or `month`.
  - Value: `price` or `value`.
  - Series name: `series`, `commodity` or `market`. If none is present, the file name is
    used.
  - Optional: `country`, `unit`, `currency`.
- **Probe:**

  ```bash
  python -m foodguard_ml.ingest.fpma --probe
  ```

## World Bank Commodity Price Data (Pink Sheet)

- **What:** the monthly history workbook `CMO-Historical-Data-Monthly.xlsx`.
- **Licence:** CC BY 4.0. **Attribution:** "Source: World Bank Commodity Price Data
  (The Pink Sheet)."
- **Updates:** monthly, early in the month.
- **Series we take:** we match column names by prefix, not case-sensitive:
  - Crude oil, Brent → `brent`
  - Urea → `urea`
  - Rice, Thai 5% → `intl_rice`
  - Wheat, US HRW → `intl_wheat`
  - Maize → `intl_maize`
  - Palm oil → `intl_palm_oil`
  - Soybean oil → `intl_soybean_oil`
- **How we read it:**
  - The sheet and header row are located, not assumed. The reader looks for the
    "Crude oil, Brent" header and a date column written like `2024M05`.
  - If the World Bank moves the file, set `PINKSHEET_URL` in `.env`.
- **Probe:**

  ```bash
  python -m foodguard_ml.ingest.pinksheet --probe
  ```

## FAOSTAT (production and trade)

- **What:** the bulk "Normalized" files `Production_Crops_Livestock_E_All_Data_(Normalized).zip`
  and `Trade_CropsLivestock_E_All_Data_(Normalized).zip`, served from `FAOSTAT_BULK`.
- **Licence:** CC BY 4.0 (FAO statistical data). **Attribution:** "Source: FAOSTAT, FAO."
- **Updates:** annual, with a lag of 1–2 years.
- **Used for:** the import dependency ratio, imports / (production + imports − exports),
  per country, commodity and year.
  - A forecast made in year Y uses year Y − 2 or earlier (`STRUCTURAL_YEAR_LAG`). FAOSTAT
    publishes year Y around the end of Y + 1, so this is the latest year that was
    actually available. A forecast never sees a year that was not yet published.
- **Items (checked against the live files on 2026-12-16):**
  - Production: rice 27 (paddy), wheat 15, maize 56; palm oil 257, soya bean oil 237,
    sunflower-seed oil 268 (`FAOSTAT_ITEMS`).
  - Trade: the same codes, except rice, which uses item 30, "Rice, paddy (rice milled
    equivalent)": FAOSTAT's total of paddy, husked, milled and broken rice expressed as
    milled rice (`FAOSTAT_TRADE_ITEMS`). Adding items 27, 28, 31 or 32 to it would count
    rice twice.
- **Caveat on rice:** production is paddy and trade is milled equivalent, so paddy
  production is multiplied by `RICE_MILLED_PER_PADDY` (0.667, FAO's conventional milling
  rate) before the ratio is computed. Real milling rates vary by country and year, so
  the rice ratio is approximate.
- **Area codes:** FAO groupings have non-integer M49 codes (for example `'159.03`); they
  never match a country and are skipped.
- **Probe:**

  ```bash
  python -m foodguard_ml.ingest.faostat --probe --countries IND
  ```

## FAO Food Price Index

- **What:** the monthly FAO Food Price Index (FFPI).
- **Licence:** as FAO above. **Attribution:** "Source: FAO Food Price Index."
- **Updates:** monthly, on the first Friday of the month.
- **Setting it up:**
  - Built in: `…/wfs-library/food_price_indices_data.csv` on www.fao.org (the address
    has stayed the same across releases; checked 2026-12-16). If FAO moves it, copy the
    new CSV link from the FAO World Food Situation page into `FAO_FFPI_URL` in `.env`.
  - Or save the file as `ml/data/manual/ffpi.csv`.
  - If neither is set, the FFPI feature is left out and `build_notes.json` says so.

## Exchange rates

- **Main source:** the implied rate in the WFP files. For each country and month, it is
  the median of `price / usdprice` across all rows. It needs no extra download and
  matches the prices exactly.
- **Cross-check:** World Bank WDI indicator `PA.NUS.FCRF` (official rate, LCU per US$,
  annual average) via `WDI_API`. Licence CC BY 4.0. The probe prints each year's
  implied rate next to the official one, with the relative gap (`rel_gap`). A large gap
  usually means a parallel-market rate.
- **Probe:**

  ```bash
  python -m foodguard_ml.ingest.fx --probe --countries IND
  ```

## Weather: ERA5, with Open-Meteo as fallback

- **ERA5** (preferred):
  - Dataset `reanalysis-era5-single-levels-monthly-means`, from the Copernicus Climate
    Data Store. Licence: Copernicus licence (free, attribution required).
  - Attribution: "Contains modified Copernicus Climate Change Service information."
  - **Setup:**
    1. Create a free account at the Climate Data Store (cds.climate.copernicus.eu).
    2. Open the ERA5 monthly-means dataset page and **accept its licence**. Without this,
       every request fails.
    3. Copy your personal access token into `CDSAPI_KEY` in `.env`
       (`CDSAPI_URL=https://cds.climate.copernicus.eu/api`).
    4. Install the extra packages: `pip install -e "ml[era5]"`.
  - We average over each country's land area. Natural Earth country masks come from
    `regionmask`, and each grid cell is weighted by cos(latitude).
  - Anomalies are measured against the same calendar month in *earlier years only*
    (at least 10 years), so they never depend on later weather. See `docs/FEATURES.md`.
- **Open-Meteo** (fallback when ERA5 is not configured):
  - The historical archive API, free and with no key. Licence CC BY 4.0, "Weather data by
    Open-Meteo.com".
  - **Caveat:** it is a single point per country, at the capital city (see
    `ml/foodguard_ml/reference/countries.csv`). The capital's weather can differ a lot
    from the main growing areas, as with India, Pakistan, Ethiopia and Nigeria. The
    ingestion run records this note.
  - Months with fewer than 28 days of data are dropped.
- **Probe:**

  ```bash
  python -m foodguard_ml.ingest.weather --probe --countries IND
  ```

## ACLED conflict data

- **What:** monthly counts of political violence events and fatalities per country.
- **Licence:** ACLED terms of use. Free for non-commercial use with registration, and
  attribution is required. **Attribution:** "Armed Conflict Location & Event Data
  (ACLED), acleddata.com." Raw event rows must not be republished; the app stores only
  monthly aggregates.
- **Setup:**
  1. Register a myACLED account at acleddata.com and accept the terms.
  2. Put the account email and password in `ACLED_EMAIL` and `ACLED_PASSWORD` in `.env`.
     The connector exchanges them for a short-lived OAuth token at
     `acleddata.com/oauth/token` and refreshes it as needed. The password is never
     stored anywhere else.
- **Fallback order:**
  1. The ACLED API.
  2. ACLED's monthly aggregates on HDX (organisation `acled`).
  3. If both fail, there are no conflict features. The build continues, and
     `build_notes.json` records why.
- **Probe:**

  ```bash
  python -m foodguard_ml.ingest.acled --probe --countries KEN
  ```

---

## Population and poverty: World Bank WDI

Used only for the **People exposed** figures, never as a model input.

- **Source:** World Bank, World Development Indicators, `api.worldbank.org/v2`
  (CC BY 4.0). Indicators `SP.POP.TOTL` (total population) and `SI.POV.DDAY` (poverty
  headcount ratio at the international poverty line, currently $3.00 a day at 2021 PPP;
  the line's exact definition is stored with each value, since it changes between PPP
  rounds).
- **What is kept:** the most recent non-empty value per country and the year it refers
  to, in `ml/foodguard_ml/reference/population.csv`, shipped with the package so the app
  needs no network for it. Countries with no poverty survey are left blank, and left out
  of the poverty total; nothing is estimated.
- **Refresh:** `python -m foodguard_ml.reference.fetch_population` (from `ml/`), then commit
  the CSV.
- **Demo Mode:** the population figures are real even though the forecasts are
  synthetic; the dashboard says so.

## Which countries make the cut

- **Candidates:** the real-data pipeline tries 20 food-insecure countries, listed in
  `CANDIDATE_COUNTRIES` in `ml/foodguard_ml/config.py`. Override the list with
  `FOODGUARD_COUNTRIES`.
- **Rule:** a country–commodity series qualifies only with **at least 60 months** of data
  and **at most 20 % missing** months.
- **Report:** a real build writes the full coverage report to `docs/coverage.csv`.
  - One row per country and commodity, with the months covered, the share missing,
    whether it qualifies, and the reason if not.
  - Qualifying series are flagged `qualifies = true` in `panel_monthly`.
- **Note:** `docs/coverage.csv` does not exist yet. It needs a real-data run, and these
  hosts were blocked while this was built. Demo builds write their coverage to
  `ml/data/processed/coverage_demo.csv` instead, so synthetic results are never mistaken
  for real ones.

## Demo Mode

`python -m foodguard_ml.pipeline --demo all --load-db` (or `make demo`) generates the
demo data with fixed seeds. It covers 6 countries (IND, BGD, PAK, KEN, ETH, NGA) and the 4
commodities, monthly from 2010-01. The data has seasonality, trends, exchange-rate
pass-through and a few price shocks. Every row is stored with `is_demo = true`. For the Markets tab, each demo country gets five
synthetic markets named "Demo market 1–5" (no coordinates), placed around the national
median so that their median is exactly the national price. No network
or keys are needed. `docker compose up` does this automatically on first start through the `init`
service.
