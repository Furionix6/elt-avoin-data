"""Load landed JSON Lines files into Snowflake raw tables."""

import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any


def _identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError(f"Invalid Snowflake identifier: {value!r}")
    return value


def create_table_sql(name: str, data_columns: list[str]) -> str:
    table = _identifier(name)
    columns = {
        _identifier(column).upper(): "DOUBLE" if column.lower() == "value" else "VARCHAR"
        for column in data_columns
    }
    columns |= {
        "_SOURCE_TABLE": "VARCHAR",
        "_SOURCE_UPDATED": "TIMESTAMP_NTZ",
        "_LOADED_AT": "TIMESTAMP_NTZ",
    }
    definitions = ", ".join(f'"{_identifier(column)}" {type_name}' for column, type_name in columns.items())
    return f"CREATE OR REPLACE TABLE raw.{table} ({definitions})"


class SnowflakeLoader:
    def __init__(self, connection: Any):
        self._connection = connection

    @classmethod
    def from_env(cls) -> "SnowflakeLoader":
        from dotenv import load_dotenv

        load_dotenv()
        try:
            import snowflake.connector
        except ImportError as exc:
            raise RuntimeError(
                "Snowflake support is not installed. Run `pip install -e '.[snowflake]'`."
            ) from exc

        required = (
            "SNOWFLAKE_ACCOUNT",
            "SNOWFLAKE_USER",
            "SNOWFLAKE_PASSWORD",
            "SNOWFLAKE_ROLE",
            "SNOWFLAKE_WAREHOUSE",
            "SNOWFLAKE_DATABASE",
        )
        missing = [name for name in required if not os.getenv(name)]
        if missing:
            raise RuntimeError(f"Missing Snowflake environment variables: {', '.join(missing)}")

        connection = snowflake.connector.connect(
            account=os.environ["SNOWFLAKE_ACCOUNT"],
            user=os.environ["SNOWFLAKE_USER"],
            password=os.environ["SNOWFLAKE_PASSWORD"],
            role=os.environ["SNOWFLAKE_ROLE"],
            warehouse=os.environ["SNOWFLAKE_WAREHOUSE"],
            database=os.environ["SNOWFLAKE_DATABASE"],
            schema=os.getenv("SNOWFLAKE_SCHEMA", "RAW"),
        )
        return cls(connection)

    def __enter__(self) -> "SnowflakeLoader":
        return self

    def __exit__(self, *exc: object) -> None:
        self._connection.close()

    def raw_source_state(self, name: str) -> tuple[bool, datetime | None]:
        table = _identifier(name).upper()
        cursor = self._connection.cursor()
        try:
            cursor.execute(
                "SELECT 1 FROM INFORMATION_SCHEMA.TABLES "
                f"WHERE TABLE_SCHEMA = 'RAW' AND TABLE_NAME = '{table}'"
            )
            if cursor.fetchone() is None:
                return False, None

            cursor.execute(
                "SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS "
                f"WHERE TABLE_SCHEMA = 'RAW' AND TABLE_NAME = '{table}' "
                "AND COLUMN_NAME = '_SOURCE_UPDATED'"
            )
            if cursor.fetchone() is None:
                return True, None

            cursor.execute(f'SELECT MAX("_SOURCE_UPDATED") FROM raw.{table}')
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError(f"Snowflake did not return source metadata for raw.{table}")
            updated = row[0]
            if updated is not None and not isinstance(updated, datetime):
                raise TypeError(f"Unexpected _SOURCE_UPDATED type for raw.{table}: {type(updated).__name__}")
            return True, updated
        finally:
            cursor.close()

    def load_raw(self, name: str, path: Path, data_columns: list[str]) -> int:
        table = _identifier(name)
        local_file = path.resolve().as_posix()
        staged_file = f"{path.name}.gz"

        cursor = self._connection.cursor()
        try:
            cursor.execute("CREATE SCHEMA IF NOT EXISTS raw")
            cursor.execute("CREATE OR REPLACE STAGE raw.avoin_stage")
            cursor.execute(f"PUT file://{local_file} @raw.avoin_stage AUTO_COMPRESS=TRUE OVERWRITE=TRUE")
            cursor.execute(create_table_sql(table, data_columns))
            cursor.execute(
                f"COPY INTO raw.{table} FROM @raw.avoin_stage/{staged_file} "
                "FILE_FORMAT=(TYPE=JSON) MATCH_BY_COLUMN_NAME=CASE_INSENSITIVE "
                "FORCE=TRUE PURGE=TRUE"
            )
            cursor.execute(f"SELECT count(*) FROM raw.{table}")
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError(f"Snowflake did not return a row count for raw.{table}")
            return int(row[0])
        finally:
            cursor.close()
