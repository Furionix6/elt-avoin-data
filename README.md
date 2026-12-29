# elt-avoin-data

An ELT pipeline over **Statistics Finland (Tilastokeskus) open data**: Python extracts and loads two StatFin tables,
dbt transforms them into a star schema with data tests, and CI runs the whole pipeline against the live API.
The question it answers: *how active is the housing market in each Finnish municipality, relative to its population,
and what is the price level?*

> Status: milestone 1 done on DuckDB. The `snowflake-experiment` branch adds Snowflake as a second target;
> a live Snowflake run is still needed before milestone 2 is complete.

## Architecture

```
StatFin PxWeb API ──► avoin-load (Python) ──► data/landing/*.jsonl ──► raw.* (warehouse)
                      JSON-stat 2.0 → rows                              │
                                                                         ▼
                                       dbt: staging (views) ──► marts (tables) + data tests
```

- **Extract and load** (`src/avoin_data/`): a small PxWeb client with rate limiting and retries, a JSON-stat 2.0
  parser, and a loader that lands each table as JSON Lines and loads it into the `raw` schema with load metadata
  (`_source_table`, `_source_updated`, `_loaded_at`). Raw data stays in long format, as published.
- **Transform** (`transform/`, dbt): staging models pivot and rename the source, marts form the star schema.
  The SQL avoids engine-specific syntax so the same models can run on Snowflake.
- **Warehouses**: DuckDB file `warehouse/avoin.duckdb` for free local development and CI. Snowflake is an optional
  second target for the same raw tables and dbt models.

## Data model

| Model | Grain | Notes |
|---|---|---|
| `dim_municipality` | municipality code | Current (2026) municipalities and the 9 merged since 2015, with `current_municipality_code` |
| `dim_building_type` | building type | Finnish and English names; `is_total` marks the total row |
| `fct_housing_sales` | year × municipality (2015 division) × building type | Price EUR/m², number of sales |
| `fct_population` | year × municipality (2026 division) | Population and age-group shares |
| `mart_housing_market_by_municipality` | year × current municipality | Sales per 1,000 residents, price level, population |

Sources: StatFin tables [`ashi/13mx`](https://pxdata.stat.fi/PxWeb/pxweb/fi/StatFin/StatFin__ashi/13mx.px/)
(old dwelling prices, 2006–) and [`vaerak/11ra`](https://pxdata.stat.fi/PxWeb/pxweb/fi/StatFin/StatFin__vaerak/11ra.px/)
(population, 1990–). Licence CC BY 4.0, © Statistics Finland.

## Data quality findings

Profiling the raw data turned up real issues, each now handled in the models and covered by a test:

1. **Two municipal divisions.** Housing prices use the 2015 division, population the 2026 division. Nine
   municipalities have merged since 2015 (e.g. Nastola → Lahti 2016, Pertunmaa → Mäntyharju 2025). The mapping is a
   dbt seed, verified against public sources. If Statistics Finland publishes an unmapped municipality, the
   `not_null` and `relationships` tests on `fct_housing_sales` fail. I checked this by deleting a mapping row,
   which failed both tests with 60 rows.
2. **Combining merged municipalities.** Sales counts are summed; prices are weighted by number of sales and the row
   is flagged with `is_combined_from_merged_municipalities`.
3. **A break in the sales series.** Sales counts come from two series (tax data until 2019 and from 2020 on).
   Staging combines them and keeps the series name; a dbt unit test covers the logic.
4. **Withheld values.** Statistics Finland withholds prices where there are too few sales (status `...`).
   These become `is_price_confidential` instead of silently disappearing.
5. **Coverage gap.** The housing statistics do not cover the 16 Åland municipalities; `has_housing_price_data`
   says so explicitly.
6. **Price changes over time.** Statistics Finland advises that mean prices per m² describe regional differences in
   price level and must not be used to calculate price changes. The marts therefore have no year-over-year price
   change column.

Further tests: unique keys on every model, accepted values, age-group shares summing to 100 % (±0.15 for rounding),
prices within a plausible range, and building-type sales never exceeding the total.

## Run it

Requires Python 3.11+.

```bash
python -m venv .venv && .venv/Scripts/activate        # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
avoin-load                                             # extract + load, about 20 s
dbt build --project-dir transform --profiles-dir transform
pytest && ruff check .
```

### Snowflake target

Install the optional Snowflake dependencies:

```bash
pip install -e ".[snowflake]"
```

Set the following environment variables in the shell where you run the pipeline:

```text
SNOWFLAKE_ACCOUNT
SNOWFLAKE_USER
SNOWFLAKE_PASSWORD
SNOWFLAKE_ROLE
SNOWFLAKE_WAREHOUSE
SNOWFLAKE_DATABASE
SNOWFLAKE_SCHEMA=RAW
```

The loader creates the `raw` schema, stages each JSON Lines file, creates/replaces the raw table and loads it with
`COPY INTO`. The dbt models and tests are unchanged:

```bash
avoin-load --target snowflake
dbt build --project-dir transform --profiles-dir transform --target snowflake
```

Keep credentials in environment variables or your secret manager; never commit `.env`.

Explore the result, for example with the DuckDB CLI or Python:

```sql
select municipality_name, sales_per_1000_residents, price_per_m2_eur
from marts.mart_housing_market_by_municipality
where year = 2025 and population >= 50000
order by sales_per_1000_residents desc;
```

## CI

GitHub Actions runs lint, formatting and unit tests on every push, then the full pipeline (`avoin-load` and
`dbt build`) against the live API, and again weekly to catch changes in the source tables.

## Roadmap

- [x] **M1:** extract and load, staging and star schema in dbt, data tests and a unit test, CI on DuckDB.
- [ ] **M2:** Snowflake as a second dbt target and loader (trial account), same models and tests.
  - [x] dbt profile and optional Python dependencies
  - [x] Snowflake raw loader using stage + `COPY INTO`
  - [ ] live trial-account verification
- [ ] **M3:** region (maakunta) dimension, housing price index table for valid price changes over time.
- [ ] **M4:** incremental loads that skip unchanged tables (compare `_source_updated`), dbt docs published.
- [ ] **M5:** dashboard on the mart (e.g. Power BI or Evidence).

## Why dbt-core 1.11

dbt-core 1.12 downloads an extra parser package from GitHub during installation, which fails behind TLS-inspecting
corporate proxies. The project pins `dbt-core<1.12` until that is resolved.
