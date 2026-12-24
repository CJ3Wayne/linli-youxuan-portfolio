with dates as (
    select generate_series(
        date '2025-01-01',
        date '2026-12-31',
        interval '1 day'
    )::date as date_day
)
select
    date_day,
    extract(year from date_day)::int as year,
    extract(quarter from date_day)::int as quarter,
    extract(month from date_day)::int as month,
    to_char(date_day, 'YYYY-MM') as month_name,
    to_char(date_day, 'YYYY年FMMM月') as month_label,
    extract(week from date_day)::int as week_of_year,
    extract(isodow from date_day)::int as day_of_week,
    case extract(isodow from date_day)::int
        when 1 then '周一'
        when 2 then '周二'
        when 3 then '周三'
        when 4 then '周四'
        when 5 then '周五'
        when 6 then '周六'
        else '周日'
    end as day_name,
    extract(isodow from date_day)::int in (6, 7) as is_weekend
from dates
