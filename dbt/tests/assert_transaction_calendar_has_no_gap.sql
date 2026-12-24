{{ config(tags=["member_retail"]) }}
-- 日历连续性断言：首个交易日到最后交易日之间不允许出现无交易的自然日。
-- 日更管道每次只推进一个业务日，一旦某天管道中断（计划任务被 Ctrl+C 打断、
-- Docker 未就绪、机器关机），业务日历就会留下断档；看板首页的月度趋势线会
-- 因此出现断崖，任何环比结论都不成立。assert_transaction_daily_volume_is_stable
-- 只比较峰值与均值，对整段缺失完全不敏感，所以单独设这条。
with traded_days as (
    select distinct transaction_date
    from {{ ref('mr_fct_transactions') }}
), calendar as (
    select generate_series(
        (select min(transaction_date) from traded_days),
        (select max(transaction_date) from traded_days),
        interval '1 day'
    )::date as transaction_date
)
select c.transaction_date as missing_transaction_date
from calendar c
left join traded_days d using (transaction_date)
where d.transaction_date is null
order by 1
