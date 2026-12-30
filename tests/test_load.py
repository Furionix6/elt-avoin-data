import sys
from datetime import datetime
from types import ModuleType

import duckdb
import pytest

from avoin_data.load import extract_and_load, land, load_raw, raw_source_state
from avoin_data.statfin import Source, build_query


def test_main_defaults_to_snowflake(monkeypatch):
    from avoin_data import load as load_module

    calls = []

    class FakeContext:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

    class FakeSnowflakeLoader(FakeContext):
        @classmethod
        def from_env(cls):
            calls.append("snowflake")
            return cls()

        def load_raw(self, *args):
            pass

        def raw_source_state(self, *args):
            return False, None

    snowflake_module = ModuleType("avoin_data.snowflake_loader")
    snowflake_module.SnowflakeLoader = FakeSnowflakeLoader
    monkeypatch.setitem(sys.modules, "avoin_data.snowflake_loader", snowflake_module)
    monkeypatch.setattr(load_module, "StatFinClient", FakeContext)
    monkeypatch.setattr(load_module, "extract_and_load", lambda *args: calls.append("extract"))
    monkeypatch.delenv("AVOIN_TARGET", raising=False)

    assert load_module.main([]) == 0
    assert calls == ["snowflake", "extract"]


def test_query_selects_all_or_listed_values_as_json_stat():
    query = build_query({"kunta": "*", "contentscode": ["a", "b"]})

    assert query == {
        "query": [
            {"code": "kunta", "selection": {"filter": "all", "values": ["*"]}},
            {"code": "contentscode", "selection": {"filter": "item", "values": ["a", "b"]}},
        ],
        "response": {"format": "json-stat2"},
    }


def test_loaded_codes_stay_text_and_metadata_is_kept(tmp_path):
    dataset = {
        "updated": "2026-05-19T05:00:00Z",
        "id": ["kunta", "contentscode"],
        "size": [1, 1],
        "dimension": {
            "kunta": {"category": {"index": {"020": 0}, "label": {"020": "Akaa"}}},
            "contentscode": {"category": {"index": {"price": 0}}},
        },
        "value": [1500],
    }
    source = Source(name="example", table="x/1.px")

    path, columns = land(source, dataset, tmp_path, loaded_at="2026-12-22 08:00:00")
    with duckdb.connect(str(tmp_path / "test.duckdb")) as con:
        assert raw_source_state(con, "example") == (False, None)
        count = load_raw(con, "example", path, columns)
        exists, updated_at = raw_source_state(con, "example")
        code, value, table, updated = con.execute(
            "select kunta, value, _source_table, _source_updated from raw.example"
        ).fetchone()

    assert count == 1
    assert exists
    assert updated_at == datetime(2026, 5, 19, 5)
    assert code == "020"
    assert value == 1500.0
    assert table == "x/1.px"
    assert str(updated) == "2026-05-19 05:00:00"


def test_raw_source_state_reports_table_without_source_timestamp(tmp_path):
    with duckdb.connect(str(tmp_path / "test.duckdb")) as con:
        con.execute("CREATE SCHEMA raw")
        con.execute("CREATE TABLE raw.legacy (value DOUBLE)")

        assert raw_source_state(con, "legacy") == (True, None)


@pytest.mark.parametrize(
    ("table_exists", "stored_updated", "source_updated", "should_load", "message"),
    [
        (False, None, "2026-01-01T00:00:00Z", True, "no raw table exists"),
        (True, datetime(2026, 1, 1), "2026-01-01T00:00:00Z", False, "unchanged"),
        (True, datetime(2026, 1, 1), "2026-02-01T00:00:00Z", True, "source timestamp changed"),
        (True, datetime(2026, 1, 1), None, True, "source _source_updated is missing"),
        (True, None, "2026-01-01T00:00:00Z", True, "raw _source_updated is missing"),
    ],
)
def test_extract_and_load_skips_only_when_both_timestamps_match(
    tmp_path, capsys, table_exists, stored_updated, source_updated, should_load, message
):
    class FakeClient:
        def fetch(self, source):
            dataset = {
                "id": ["kunta"],
                "size": [1],
                "dimension": {"kunta": {"category": {"index": {"020": 0}, "label": {"020": "Akaa"}}}},
                "value": [1500],
                "updated": source_updated,
            }
            return dataset

    loaded = []
    source = Source(name="example", table="x/1.px")

    extract_and_load(
        FakeClient(),
        [source],
        tmp_path,
        "2026-12-30 20:00:00",
        lambda name, path, columns: loaded.append(name) or 1,
        lambda name: (table_exists, stored_updated),
    )

    assert bool(loaded) is should_load
    assert message in capsys.readouterr().out
    assert (tmp_path / "example.jsonl").exists() is should_load
