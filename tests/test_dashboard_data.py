import duckdb
import pytest

from scripts.build_dashboard_data import build_dashboard_data, write_dashboard_site


def test_build_dashboard_data_exports_current_marts():
    with duckdb.connect(":memory:") as con:
        con.execute("create schema marts")
        con.execute(
            """
            create table marts.mart_housing_market_by_municipality (
                year integer,
                municipality_code varchar,
                municipality_name varchar,
                population integer,
                sales_count integer,
                sales_per_1000_residents double,
                price_per_m2_eur double,
                is_combined_from_merged_municipalities boolean
            )
            """
        )
        con.execute(
            """
            insert into marts.mart_housing_market_by_municipality
            values (2025, '091', 'Helsinki', 684018, 12000, 17.54, 4900, false)
            """
        )
        con.execute(
            """
            create table marts.dim_municipality (
                municipality_code varchar,
                region_code varchar
            )
            """
        )
        con.execute("insert into marts.dim_municipality values ('091', 'MK01')")
        con.execute("create table marts.dim_region (region_code varchar, region_name varchar)")
        con.execute("insert into marts.dim_region values ('MK01', 'Uusimaa')")
        con.execute(
            """
            create table marts.mart_housing_price_changes_by_region (
                year integer,
                region_code varchar,
                region_name varchar,
                nominal_index_2015 double,
                real_index_2015 double,
                nominal_change_pct double,
                real_change_pct double
            )
            """
        )
        con.execute(
            """
            insert into marts.mart_housing_price_changes_by_region
            values (2025, 'MK01', 'Uusimaa', 103.2, 84.1, -2.37, -2.66)
            """
        )

        result = build_dashboard_data(con)

    assert result["municipality_market"] == [
        {
            "year": 2025,
            "municipality_code": "091",
            "municipality_name": "Helsinki",
            "region_code": "MK01",
            "region_name": "Uusimaa",
            "population": 684018,
            "sales_count": 12000,
            "sales_per_1000_residents": 17.54,
            "price_per_m2_eur": 4900.0,
            "is_combined_from_merged_municipalities": False,
        }
    ]
    assert result["regional_price_index"][0]["nominal_change_pct"] == -2.37


def test_write_dashboard_site_copies_assets_and_serializes_data(tmp_path):
    data = {"municipality_market": [], "regional_price_index": []}

    write_dashboard_site(data, tmp_path)

    assert (tmp_path / "data.json").read_text(encoding="utf-8") == (
        '{"municipality_market":[],"regional_price_index":[]}'
    )
    for asset in ("index.html", "dashboard.css", "dashboard.js"):
        assert (tmp_path / asset).is_file()


@pytest.mark.parametrize(
    ("table_name", "expected_error"),
    [
        ("mart_housing_market_by_municipality", "municipality mart contains no rows"),
        ("mart_housing_price_changes_by_region", "regional price-index mart contains no rows"),
    ],
)
def test_build_dashboard_data_rejects_empty_marts(table_name, expected_error):
    with duckdb.connect(":memory:") as con:
        con.execute("create schema marts")
        con.execute(
            """
            create table marts.mart_housing_market_by_municipality (
                year integer,
                municipality_code varchar,
                municipality_name varchar,
                population integer,
                sales_count integer,
                sales_per_1000_residents double,
                price_per_m2_eur double,
                is_combined_from_merged_municipalities boolean
            )
            """
        )
        con.execute(
            """
            create table marts.dim_municipality (
                municipality_code varchar,
                region_code varchar
            )
            """
        )
        con.execute("create table marts.dim_region (region_code varchar, region_name varchar)")
        con.execute(
            """
            create table marts.mart_housing_price_changes_by_region (
                year integer,
                region_code varchar,
                region_name varchar,
                nominal_index_2015 double,
                real_index_2015 double,
                nominal_change_pct double,
                real_change_pct double
            )
            """
        )
        con.execute("insert into marts.dim_municipality values ('091', 'MK01')")
        con.execute("insert into marts.dim_region values ('MK01', 'Uusimaa')")
        if table_name != "mart_housing_market_by_municipality":
            con.execute(
                """
                insert into marts.mart_housing_market_by_municipality
                values (2025, '091', 'Helsinki', 684018, 12000, 17.54, 4900, false)
                """
            )
        if table_name != "mart_housing_price_changes_by_region":
            con.execute(
                """
                insert into marts.mart_housing_price_changes_by_region
                values (2025, 'MK01', 'Uusimaa', 103.2, 84.1, -2.37, -2.66)
                """
            )

        with pytest.raises(ValueError, match=expected_error):
            build_dashboard_data(con)
