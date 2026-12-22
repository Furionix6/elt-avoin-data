import duckdb

from avoin_data.load import land, load_raw
from avoin_data.statfin import Source, build_query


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
