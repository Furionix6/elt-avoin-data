-- Grain: year x municipality (2026 division).

select
    year,
    municipality_code,
    population,
    share_age_0_14_pct,
    share_age_15_64_pct,
    share_age_65_plus_pct
from {{ ref('stg_statfin__population') }}
