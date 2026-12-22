import pytest

from avoin_data.jsonstat import flatten


def _dataset(value, status=None):
    return {
        "id": ["year", "area", "content"],
        "size": [2, 1, 2],
        "dimension": {
            "year": {"category": {"index": {"2024": 0, "2025": 1}}},
            "area": {"category": {"index": {"853": 0}, "label": {"853": "Turku"}}},
            "content": {
                "category": {"index": ["price", "sales"], "label": {"price": "Price", "sales": "Sales"}}
            },
        },
        "value": value,
        "status": status,
    }


def test_cells_follow_row_major_order_with_codes_and_labels():
    rows = flatten(_dataset([1.0, 2.0, 3.0, 4.0]))

    assert [(r["year"], r["content"], r["value"]) for r in rows] == [
        ("2024", "price", 1.0),
        ("2024", "sales", 2.0),
        ("2025", "price", 3.0),
        ("2025", "sales", 4.0),
    ]
    assert rows[0]["area"] == "853"
    assert rows[0]["area_label"] == "Turku"
    assert rows[0]["year_label"] == "2024"


def test_missing_and_confidential_cells_keep_their_status():
    rows = flatten(_dataset([1.0, None, None, 4.0], status={"1": ".", "2": "..."}))

    assert [(r["value"], r["status"]) for r in rows] == [(1.0, None), (None, "."), (None, "..."), (4.0, None)]


def test_sparse_values_by_position():
    rows = flatten(_dataset({"0": 1, "3": 4}))

    assert [r["value"] for r in rows] == [1.0, None, None, 4.0]


def test_wrong_number_of_values_is_rejected():
    with pytest.raises(ValueError, match="Expected 4 values"):
        flatten(_dataset([1.0, 2.0, 3.0]))


def test_size_that_does_not_match_categories_is_rejected():
    dataset = _dataset([1.0, 2.0, 3.0, 4.0])
    dataset["size"] = [3, 1, 2]

    with pytest.raises(ValueError, match="'year' has 2 categories"):
        flatten(dataset)
