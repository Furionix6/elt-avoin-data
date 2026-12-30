"""Extract StatFin tables, land them as JSON Lines and load them into the warehouse `raw` schema."""

import argparse
import json
import os
import sys
from collections.abc import Callable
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
    # Annual nominal and real price indices by maakunta, total building type and total room count.
    # The table has no index series for Åland; select only the 18 region codes it publishes.
    Source(
        name="regional_price_index",
        table="ashi/13mz.px",
        selection={
            "timeperiod_y": "*",
            "alue_43_20220407": [
                "MK01",
                "MK02",
                "MK04",
                "MK05",
                "MK06",
                "MK07",
                "MK08",
                "MK09",
                "MK10",
                "MK11",
                "MK12",
                "MK13",
                "MK14",
                "MK15",
                "MK16",
                "MK17",
                "MK18",
                "MK19",
            ],
            "talotyyppi_5_20111209": ["0"],
            "huoneluku_1_20111212": ["00"],
            "contentscode": ["ind15", "rind15"],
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


def raw_source_state(con: duckdb.DuckDBPyConnection, name: str) -> tuple[bool, datetime | None]:
    table = con.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_schema = 'raw' AND table_name = ?",
        [name],
    ).fetchone()
    if table is None:
        return False, None

    column = con.execute(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_schema = 'raw' AND table_name = ? AND column_name = '_source_updated'",
        [name],
    ).fetchone()
    if column is None:
        return True, None

    row = con.execute(f"SELECT MAX(_source_updated) FROM raw.{name}").fetchone()
    if row is None:
        raise RuntimeError(f"DuckDB did not return source metadata for raw.{name}")
    updated = row[0]
    if updated is not None and not isinstance(updated, datetime):
        raise TypeError(f"Unexpected _source_updated type for raw.{name}: {type(updated).__name__}")
    return True, updated


def _normalize_source_updated(value: str | datetime | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def extract_and_load(
    client: StatFinClient,
    sources: list[Source],
    landing_dir: Path,
    loaded_at: str,
    load: Callable[[str, Path, list[str]], int],
    source_state: Callable[[str], tuple[bool, datetime | None]],
) -> None:
    for source in sources:
        dataset = client.fetch(source)
        source_updated = _normalize_source_updated(dataset.get("updated"))
        table_exists, stored_updated = source_state(source.name)
        stored_updated = _normalize_source_updated(stored_updated)

        if table_exists and source_updated is not None and stored_updated == source_updated:
            print(f"raw.{source.name}: unchanged (source updated {dataset.get('updated')}); skipped")
            continue

        reasons = []
        if not table_exists:
            reasons.append("no raw table exists")
        if source_updated is None:
            reasons.append("source _source_updated is missing")
        elif table_exists and stored_updated is None:
            reasons.append("raw _source_updated is missing")
        elif table_exists and stored_updated != source_updated:
            reasons.append(
                f"source timestamp changed ({stored_updated.isoformat()} -> {source_updated.isoformat()})"
            )
        print(f"raw.{source.name}: {'; '.join(reasons)}; loading")

        path, data_columns = land(source, dataset, landing_dir, loaded_at)
        count = load(source.name, path, data_columns)
        print(f"raw.{source.name}: {count} rows (source updated {dataset.get('updated')})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        choices=("duckdb", "snowflake"),
        default=os.getenv("AVOIN_TARGET", "snowflake"),
        help="Warehouse target (default: snowflake)",
    )
    parser.add_argument("--db", default=os.getenv("DUCKDB_PATH", "warehouse/avoin.duckdb"))
    parser.add_argument("--landing-dir", default="data/landing")
    parser.add_argument("--only", nargs="*", help="Load only these sources")
    args = parser.parse_args(argv)

    sources = [s for s in SOURCES if not args.only or s.name in args.only]
    loaded_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")

    if args.target == "snowflake":
        from .snowflake_loader import SnowflakeLoader

        with StatFinClient() as client, SnowflakeLoader.from_env() as loader:
            extract_and_load(
                client,
                sources,
                Path(args.landing_dir),
                loaded_at,
                loader.load_raw,
                loader.raw_source_state,
            )
    else:
        Path(args.db).parent.mkdir(parents=True, exist_ok=True)
        with StatFinClient() as client, duckdb.connect(args.db) as con:
            extract_and_load(
                client,
                sources,
                Path(args.landing_dir),
                loaded_at,
                lambda name, path, columns: load_raw(con, name, path, columns),
                lambda name: raw_source_state(con, name),
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
