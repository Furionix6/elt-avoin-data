select
    building_type_code,
    building_type_name_fi,
    building_type_name_en,
    is_total
from {{ ref('building_types') }}
