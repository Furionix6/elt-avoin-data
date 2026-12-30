-- Grain: year x region. Includes nominal and inflation-adjusted indices (2015=100).

select
    year,
    region_code,
    nominal_index_2015,
    real_index_2015,
    source_updated_at,
    loaded_at
from {{ ref('stg_statfin__regional_price_index') }}
