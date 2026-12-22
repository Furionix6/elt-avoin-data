-- Catches unit or parsing errors (e.g. cents instead of euros). Real municipal means are a few hundred to a few
-- thousand EUR/m2.

select *
from {{ ref('fct_housing_sales') }}
where price_per_m2_eur not between 100 and 20000
