-- Annual percentage changes use the official index, not mean EUR/m2 prices.

with prior_year as (
    select
        *,
        lag(year) over (partition by region_code order by year) as previous_year,
        lag(nominal_index_2015) over (partition by region_code order by year) as previous_nominal_index,
        lag(real_index_2015) over (partition by region_code order by year) as previous_real_index
    from {{ ref('fct_housing_price_index') }}
)

select
    i.year,
    i.region_code,
    r.region_name,
    i.nominal_index_2015,
    i.real_index_2015,
    case
        when i.previous_year = i.year - 1
        then round(100.0 * (i.nominal_index_2015 / nullif(i.previous_nominal_index, 0) - 1), 2)
    end as nominal_change_pct,
    case
        when i.previous_year = i.year - 1
        then round(100.0 * (i.real_index_2015 / nullif(i.previous_real_index, 0) - 1), 2)
    end as real_change_pct
from prior_year as i
inner join {{ ref('dim_region') }} as r on r.region_code = i.region_code
