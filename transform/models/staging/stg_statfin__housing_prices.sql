-- One row per year, municipality (2015 division) and building type.

with source as (
    select * from {{ source('statfin', 'housing_prices') }}
),

pivoted as (
    select
        cast(timeperiod_y as integer) as year,
        kunta_1_20150101 as municipality_code,
        kunta_1_20150101_label as municipality_name,
        talotyyppi_5_20111209 as building_type_code,
        max(case when contentscode = 'keskihinta_aritm_nw' then value end) as price_per_m2_eur,
        max(case when contentscode = 'keskihinta_aritm_nw' then status end) as price_status,
        max(case when contentscode = 'lkm_julk19' then value end) as sales_count_until_2019,
        max(case when contentscode = 'lkm_julk20' then value end) as sales_count_from_2020,
        max(_source_updated) as source_updated_at,
        max(_loaded_at) as loaded_at
    from source
    group by all
)

select
    year,
    municipality_code,
    municipality_name,
    building_type_code,
    price_per_m2_eur,
    -- "..." = withheld by Statistics Finland because there were too few sales to publish.
    coalesce(price_status = '...', false) as is_price_confidential,
    -- Sales counts come from two series: tax data until 2019 and from 2020 on. Never both in one year.
    cast(coalesce(sales_count_from_2020, sales_count_until_2019) as integer) as sales_count,
    case when year >= 2020 then 'tax_data_from_2020' else 'tax_data_until_2019' end as sales_count_series,
    source_updated_at,
    loaded_at
from pivoted
