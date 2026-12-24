{{ config(tags=["member_retail"]) }}
-- Synthetic daily loads must stay near the bootstrap distribution.
with daily as (
    select transaction_date, count(*)::numeric as transaction_count
    from {{ ref('mr_fct_transactions') }}
    group by transaction_date
), stats as (
    select avg(transaction_count) as avg_daily,
           max(transaction_count) as max_daily
    from daily
)
select 1
from stats
where max_daily > avg_daily * 4
