-- One row per municipality code in either division: current (2026) municipalities and those merged since 2015.

with current_municipalities as (
    select municipality_code, municipality_name
    from {{ ref('stg_statfin__population') }}
    qualify row_number() over (partition by municipality_code order by year desc) = 1
),

housing_codes as (
    select distinct municipality_code from {{ ref('stg_statfin__housing_prices') }}
),

municipalities as (
    select
        municipality_code,
        municipality_name,
        true as is_current,
        municipality_code as current_municipality_code,
        cast(null as integer) as merged_in_year
    from current_municipalities

    union all

    select
        old_municipality_code,
        old_municipality_name,
        false,
        new_municipality_code,
        effective_year
    from {{ ref('municipality_mergers') }}
)

select
    m.municipality_code,
    m.municipality_name,
    m.is_current,
    m.current_municipality_code,
    m.merged_in_year,
    r.region_code,
    -- False for the Åland municipalities, which the housing price statistics do not cover.
    h.municipality_code is not null as has_housing_price_data
from municipalities as m
left join housing_codes as h on h.municipality_code = m.municipality_code
left join {{ ref('municipality_regions') }} as r on r.municipality_code = m.current_municipality_code
