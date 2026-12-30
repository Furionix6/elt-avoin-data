-- One row per year and region for the total dwelling stock.

with source as (
    select *
    from {{ source('statfin', 'regional_price_index') }}
    where cast(timeperiod_y as integer) >= 2015
      and alue_43_20220407 like 'MK%'
      and talotyyppi_5_20111209 = '0'
      and huoneluku_1_20111212 = '00'
      and contentscode in ('ind15', 'rind15')
),

pivoted as (
    select
        cast(timeperiod_y as integer) as year,
        alue_43_20220407 as region_code,
        max(case when contentscode = 'ind15' then value end) as nominal_index_2015,
        max(case when contentscode = 'rind15' then value end) as real_index_2015,
        max(_source_updated) as source_updated_at,
        max(_loaded_at) as loaded_at
    from source
    group by all
)

select *
from pivoted
