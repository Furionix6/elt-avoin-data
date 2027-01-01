# elt-avoin-data

An ELT pipeline over **Statistics Finland (Tilastokeskus) open data**: Python extracts and loads three StatFin tables,
dbt transforms them into a star schema with data tests, and CI runs the whole pipeline against the live API.
The question it answers: *how active is the housing market in each Finnish municipality, relative to its population,
and what is the price level?*

> Status: Snowflake is the default target on `main`. The `duckdb` branch preserves the DuckDB-only
> milestone-1 baseline. The live Snowflake trial-account verification passed in M2.

## Architecture

```
StatFin PxWeb API ──► avoin-load (Python) ──► data/landing/*.jsonl ──► raw.* (warehouse)
                      JSON-stat 2.0 → rows                              │
                                                                         ▼
                                       dbt: staging (views) ──► marts (tables) + data tests
```

- **Extract and load** (`src/avoin_data/`): a small PxWeb client with rate limiting and retries, a JSON-stat 2.0
  parser, and a loader that lands each table as JSON Lines and loads it into the `raw` schema with load metadata
  (`_source_table`, `_source_updated`, `_loaded_at`). It skips replacing a raw table only when both the incoming and
  stored `_source_updated` values are present and equal; missing timestamps are reported and loaded. The current API
  client still downloads the response to read its timestamp. Raw data stays in long format, as published.
- **Transform** (`transform/`, dbt): staging models pivot and rename the source, marts form the star schema.
  The SQL avoids engine-specific syntax so the same models can run on Snowflake.
- **Warehouses**: Snowflake is the default target on `main`. DuckDB remains an explicit alternative target for
  local development and CI, and the `duckdb` branch preserves the DuckDB-only baseline.

## Data model

**Demo:** [Housing market dashboard](https://furionix6.github.io/elt-avoin-data/dashboard/) ·
[dbt documentation](https://furionix6.github.io/elt-avoin-data/)

To preview the site locally after installing dependencies, run the DuckDB pipeline and serve the generated files:

```bash
avoin-load --target duckdb
dbt build --project-dir transform --profiles-dir transform --target duckdb
dbt docs generate --project-dir transform --profiles-dir transform --target duckdb
python scripts/build_dashboard_data.py
python -m http.server 8000 --directory transform/target
```

Then open `http://localhost:8000/dashboard/`. The public dashboard is a static export from the DuckDB marts; it
does not connect to Snowflake or expose credentials.

| Model | Grain | Notes |
|---|---|---|
| `dim_region` | region code | The 19 Finnish maakunnat in Statistics Finland's 2026 classification |
| `dim_municipality` | municipality code | Current (2026) municipalities and the 9 merged since 2015, with `current_municipality_code` and `region_code` |
| `dim_building_type` | building type | Finnish and English names; `is_total` marks the total row |
| `fct_housing_sales` | year × municipality (2015 division) × building type | Price EUR/m², number of sales |
| `fct_population` | year × municipality (2026 division) | Population and age-group shares |
| `fct_housing_price_index` | year × region | Nominal and real housing price indices (2015=100) |
| `mart_housing_market_by_municipality` | year × current municipality | Sales per 1,000 residents, price level, population |
| `mart_housing_price_changes_by_region` | year × region | Annual nominal and real price changes from the official index |

Sources: StatFin tables [`ashi/13mx`](https://pxdata.stat.fi/PxWeb/pxweb/fi/StatFin/StatFin__ashi/13mx.px/)
(old dwelling prices, 2006–) and [`vaerak/11ra`](https://pxdata.stat.fi/PxWeb/pxweb/fi/StatFin/StatFin__vaerak/11ra.px/)
(population, 1990–), plus the annual [old-dwelling price index](https://pxdata.stat.fi/PxWeb/pxweb/en/StatFin/StatFin__ashi/13mz.px/)
(2015=100; 2015–2025 in the current extract). Municipality-region mappings use Statistics Finland's [2026 boundary layers](https://geo.stat.fi/geoserver/tilastointialueet/wfs)
and [official classifications](https://api.stat.fi/classificationservice/open/api/classifications/v2/classifications/maakunta_1_20260101/classificationItems?content=data&meta=max&lang=en&format=json).
Licence CC BY 4.0, © Statistics Finland.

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
   price level and must not be used to calculate price changes. Regional year-over-year changes instead use the
   published nominal and inflation-adjusted price indices.
7. **Current municipality regions.** The 308 current municipality codes were mapped to the 19 maakunta codes using
   Statistics Finland's 2026 boundary layers and checked against its official classifications. The `MK` prefix on
   region keys matches the area-code format used in StatFin tables. Historical municipalities inherit their
   successor municipality's region.
8. **Regional index coverage.** Table `ashi/13mz` publishes the 2015-base series from 2015 onward for 18 maakunnat;
   it does not publish the index for Åland. The fact table preserves that source coverage.

Further tests: unique keys on every model, accepted values, age-group shares summing to 100 % (±0.15 for rounding),
prices within a plausible range, and building-type sales never exceeding the total.

## Run it

Requires Python 3.11+.

```bash
python -m venv .venv && .venv/Scripts/activate        # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev,snowflake]"
avoin-load                                             # defaults to Snowflake
dbt build --project-dir transform --profiles-dir transform
pytest && ruff check .
```

### Snowflake (default target)

The Snowflake extra installs the connector, dbt adapter, and `.env` support. Set the following environment
variables before running the pipeline:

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

For a new or changed table, the loader stages its JSON Lines file, creates/replaces the raw table and loads it with
`COPY INTO`. Unchanged tables are skipped. Snowflake is the default for both the loader and dbt profile:

```bash
avoin-load
dbt build --project-dir transform --profiles-dir transform
```

Keep credentials in environment variables or your secret manager; never commit `.env`.

### DuckDB alternative

Select DuckDB explicitly to load data into the local `warehouse/avoin.duckdb` file and build the same dbt models:

```bash
avoin-load --target duckdb
dbt build --project-dir transform --profiles-dir transform --target duckdb
```

Explore a DuckDB result, for example with the DuckDB CLI or Python:

```sql
select municipality_name, sales_per_1000_residents, price_per_m2_eur
from marts.mart_housing_market_by_municipality
where year = 2025 and population >= 50000
order by sales_per_1000_residents desc;
```

## CI

GitHub Actions runs lint, formatting and unit tests on every push, then runs the full pipeline against the live
Statistics Finland API using the explicit DuckDB target. A separate manual workflow-dispatch job runs the Snowflake
pipeline when the required GitHub repository secrets are configured. Successful pushes to `main` also generate and
deploy dbt docs to GitHub Pages. Enable **Settings → Pages → Build and deployment → Source: GitHub Actions** in the
repository before the first deployment.

## Roadmap

- [x] **M1:** extract and load, staging and star schema in dbt, data tests and a unit test, CI on DuckDB.
- [x] **M2:** Snowflake loader and dbt target as the default on `main`, with the same models and tests.
  - [x] dbt profile and optional Python dependencies
  - [x] Snowflake raw loader using stage + `COPY INTO`
  - [x] live trial-account verification
- [x] **M3:** region (maakunta) dimension and housing price changes based on the official index.
  - [x] Verified municipality-to-region crosswalk and region dimension
  - [x] Load and model the 2015-base nominal and real regional price indices
  - [x] Verify the new source and models against the trial Snowflake account
- [x] **M4:** incremental loads that skip unchanged tables (compare `_source_updated`), dbt docs published.
  - [x] Skip unchanged raw tables based on matching non-null source timestamps
  - [x] Generate dbt docs and add the GitHub Pages deployment workflow
  - [x] Enable GitHub Pages and verify the first deployment
- [ ] **M5:** an interactive, static dashboard over the municipality and regional marts.
  - [x] Add a dashboard with municipality/year/region filters and index trends
  - [x] Generate dashboard data from the built DuckDB marts in CI
  - [ ] Publish the dashboard from `main` and verify the live page

## Why dbt-core 1.11

dbt-core 1.12 downloads an extra parser package from GitHub during installation, which fails behind TLS-inspecting
corporate proxies. The project pins `dbt-core<1.12` until that is resolved.
