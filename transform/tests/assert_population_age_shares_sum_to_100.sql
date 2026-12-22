-- The three age-group shares are rounded to one decimal, so their sum may differ from 100 by rounding only.

select
    year,
    municipality_code,
    share_age_0_14_pct + share_age_15_64_pct + share_age_65_plus_pct as share_sum
from {{ ref('fct_population') }}
where abs(share_age_0_14_pct + share_age_15_64_pct + share_age_65_plus_pct - 100) > 0.15
