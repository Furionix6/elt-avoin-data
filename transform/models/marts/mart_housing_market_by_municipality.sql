-- Housing market and population per current (2026) municipality and year, all building types combined.
-- Sales of municipalities merged since 2015 are added to the municipality they merged into, so the figures
-- are comparable with the population, which Statistics Finland publishes on the 2026 division.

with sales as (
    select
        f.year,
        f.current_municipality_code as municipality_code,
        sum(f.sales_count) as sales_count,
        count(*) as source_municipality_count,
        -- One source municipality: its published price. Several: their prices weighted by number of sales.
        case
            when count(*) = 1 then max(f.price_per_m2_eur)
            else
                sum(f.price_per_m2_eur * f.sales_count)
                / nullif(sum(case when f.price_per_m2_eur is not null then f.sales_count end), 0)
        end as price_per_m2_eur
    from {{ ref('fct_housing_sales') }} as f
    inner join {{ ref('dim_building_type') }} as b on b.building_type_code = f.building_type_code
    where b.is_total
    group by f.year, f.current_municipality_code
)

select
    p.year,
    p.municipality_code,
    m.municipality_name,
    p.population,
    s.sales_count,
    round(1000.0 * s.sales_count / nullif(p.population, 0), 2) as sales_per_1000_residents,
    round(s.price_per_m2_eur, 0) as price_per_m2_eur,
    coalesce(s.source_municipality_count > 1, false) as is_combined_from_merged_municipalities
from {{ ref('fct_population') }} as p
inner join {{ ref('dim_municipality') }} as m on m.municipality_code = p.municipality_code
left join sales as s on s.year = p.year and s.municipality_code = p.municipality_code
where p.year in (select distinct year from {{ ref('fct_housing_sales') }})
