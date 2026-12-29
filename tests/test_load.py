import sys
from types import ModuleType

import duckdb

from avoin_data.load import land, load_raw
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
        count = load_raw(con, "example", path, columns)
        code, value, table, updated = con.execute(
            "select kunta, value, _source_table, _source_updated from raw.example"
        ).fetchone()

    assert count == 1
    assert code == "020"
    assert value == 1500.0
    assert table == "x/1.px"
    assert str(updated) == "2026-05-19 05:00:00"
