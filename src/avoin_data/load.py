"""Extract StatFin tables, land them as JSON Lines and load them into the warehouse `raw` schema."""

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from .jsonstat import flatten
from .statfin import Source, StatFinClient

SOURCES = [
    # Old dwelling prices (EUR/m2) and number of sales by municipality, building type and year.
    # Uses the 2015 municipality division.
    Source(
        name="housing_prices",
        table="ashi/13mx.px",
        selection={
            "timeperiod_y": "*",
            "kunta_1_20150101": "*",
            "talotyyppi_5_20111209": "*",
            "contentscode": "*",
        },
    ),
    # Population key figures by area and year. Uses the 2026 municipality division.
    Source(
        name="population",
        table="vaerak/11ra.px",
        selection={
            "alue_23_20260101": "*",
            "contentscode": ["vaerak-vaesto", "vaesto_alle15_p", "vaesto_15_64_p", "vaesto_yli64_p"],
            "timeperiod_y": "*",
        },
    ),
]


def land(source: Source, dataset: dict, landing_dir: Path, loaded_at: str) -> tuple[Path, list[str]]:
    rows = flatten(dataset)
    if not rows:
        raise ValueError(f"{source.name}: the API returned no cells")
    landing_dir.mkdir(parents=True, exist_ok=True)
    path = landing_dir / f"{source.name}.jsonl"
    meta = {"_source_table": source.table, "_source_updated": dataset.get("updated"), "_loaded_at": loaded_at}
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row | meta, ensure_ascii=False) + "\n")
    return path, list(rows[0])


def load_raw(con: duckdb.DuckDBPyConnection, name: str, path: Path, data_columns: list[str]) -> int:
    """Replace raw.<name> with the landed file. Codes stay text (e.g. municipality "020")."""
    columns = {col: "DOUBLE" if col == "value" else "VARCHAR" for col in data_columns}
    columns |= {"_source_table": "VARCHAR", "_source_updated": "TIMESTAMP", "_loaded_at": "TIMESTAMP"}
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    con.execute(
        f"CREATE OR REPLACE TABLE raw.{name} AS "
        "SELECT * FROM read_json(?, format = 'newline_delimited', columns = ?)",
        [str(path), columns],
    )
    return con.execute(f"SELECT count(*) FROM raw.{name}").fetchone()[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.getenv("DUCKDB_PATH", "warehouse/avoin.duckdb"))
    parser.add_argument("--landing-dir", default="data/landing")
    parser.add_argument("--only", nargs="*", help="Load only these sources")
    args = parser.parse_args(argv)

    sources = [s for s in SOURCES if not args.only or s.name in args.only]
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    loaded_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")

    with StatFinClient() as client, duckdb.connect(args.db) as con:
        for source in sources:
            dataset = client.fetch(source)
            path, data_columns = land(source, dataset, Path(args.landing_dir), loaded_at)
            count = load_raw(con, source.name, path, data_columns)
            print(f"raw.{source.name}: {count} rows (source updated {dataset.get('updated')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
