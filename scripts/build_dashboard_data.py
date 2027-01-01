"""Export the public dashboard's curated data from the built DuckDB marts."""

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

import duckdb


def build_dashboard_data(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    municipality_count = con.execute(
        "select count(*) from marts.mart_housing_market_by_municipality"
    ).fetchone()[0]
    if not municipality_count:
        raise ValueError("The municipality mart contains no rows; build the dbt models before exporting.")

    regional_count = con.execute(
        "select count(*) from marts.mart_housing_price_changes_by_region"
    ).fetchone()[0]
    if not regional_count:
        raise ValueError(
            "The regional price-index mart contains no rows; build the dbt models before exporting."
        )

    municipality_rows = con.execute(
        """
        select
            m.year,
            m.municipality_code,
            m.municipality_name,
            d.region_code,
            r.region_name,
            m.population,
            m.sales_count,
            m.sales_per_1000_residents,
            m.price_per_m2_eur,
            m.is_combined_from_merged_municipalities
        from marts.mart_housing_market_by_municipality as m
        inner join marts.dim_municipality as d
            on d.municipality_code = m.municipality_code
        inner join marts.dim_region as r
            on r.region_code = d.region_code
        order by m.year, r.region_name, m.municipality_name
        """
    ).fetchall()
    municipality_columns = [column[0] for column in con.description]

    regional_rows = con.execute(
        """
        select
            year,
            region_code,
            region_name,
            nominal_index_2015,
            real_index_2015,
            nominal_change_pct,
            real_change_pct
        from marts.mart_housing_price_changes_by_region
        order by region_code, year
        """
    ).fetchall()
    regional_columns = [column[0] for column in con.description]

    return {
        "municipality_market": [
            dict(zip(municipality_columns, row, strict=True)) for row in municipality_rows
        ],
        "regional_price_index": [dict(zip(regional_columns, row, strict=True)) for row in regional_rows],
    }


def write_dashboard_site(data: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "data.json").write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    assets_dir = Path(__file__).resolve().parent.parent / "dashboard"
    for asset in ("index.html", "dashboard.css", "dashboard.js"):
        source = assets_dir / asset
        if not source.is_file():
            raise FileNotFoundError(f"Dashboard asset not found: {source}")
        shutil.copy2(source, output_dir / asset)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="warehouse/avoin.duckdb")
    parser.add_argument("--output-dir", default="transform/target/dashboard")
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    with duckdb.connect(args.db, read_only=True) as con:
        data = build_dashboard_data(con)
    write_dashboard_site(data, output_dir)
    print(
        f"Dashboard data exported: {len(data['municipality_market'])} municipality-year rows, "
        f"{len(data['regional_price_index'])} region-year rows to {output_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
