-- Sales of the individual building types can never add up to more than the published total.

with by_type as (
    select
        f.year,
        f.municipality_code,
        sum(case when b.is_total then f.sales_count end) as total_sales,
        sum(case when not b.is_total then f.sales_count end) as sum_of_types
    from {{ ref('fct_housing_sales') }} as f
    inner join {{ ref('dim_building_type') }} as b on b.building_type_code = f.building_type_code
    group by f.year, f.municipality_code
)

select *
from by_type
where sum_of_types > total_sales
