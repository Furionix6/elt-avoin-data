select
    region_code,
    region_name
from {{ ref('regions') }}
