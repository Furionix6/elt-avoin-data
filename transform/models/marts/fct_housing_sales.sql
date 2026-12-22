-- Grain: year x municipality (as published, 2015 division) x building type.

select
    h.year,
    h.municipality_code,
    m.current_municipality_code,
    h.building_type_code,
    h.price_per_m2_eur,
    h.is_price_confidential,
    h.sales_count,
    h.sales_count_series
from {{ ref('stg_statfin__housing_prices') }} as h
left join {{ ref('dim_municipality') }} as m on m.municipality_code = h.municipality_code
