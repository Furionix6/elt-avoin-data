-- One row per year and municipality (2026 division). The source also has regions; keep municipalities only.

with source as (
    select * from {{ source('statfin', 'population') }}
    where alue_23_20260101 like 'KU%'
)

select
    cast(timeperiod_y as integer) as year,
    substr(alue_23_20260101, 3) as municipality_code,
    alue_23_20260101_label as municipality_name,
    cast(max(case when contentscode = 'vaerak-vaesto' then value end) as integer) as population,
    max(case when contentscode = 'vaesto_alle15_p' then value end) as share_age_0_14_pct,
    max(case when contentscode = 'vaesto_15_64_p' then value end) as share_age_15_64_pct,
    max(case when contentscode = 'vaesto_yli64_p' then value end) as share_age_65_plus_pct,
    max(_source_updated) as source_updated_at,
    max(_loaded_at) as loaded_at
from source
group by all
