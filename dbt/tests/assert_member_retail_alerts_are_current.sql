{{ config(tags=["member_retail"]) }}
-- 告警层必须跟上业务日历，且不得残留 Olist 时代的旧告警。
-- 质量门禁按 max(transaction_date) 写 alert_date，所以两者应当相等；
-- 只要有一天管道在生成之后、门禁之前中断（计划任务被 Ctrl+C 打断即为此例），
-- 告警就会落后于业务日历，看板告警条和日报都在展示过期结论。
-- 本条刻意不用 ref()：已验证 config(tags=...) 足以让 singular test 进入
-- tag:member_retail 的选择；加 ref 会让本测试成为下游 marts 的父节点，
-- 告警一滞后就把整个 mart 层连带 SKIP——监控断言不该有阻断产出表的能力。
with boundaries as (
    select
        (select max(transaction_date) from analytics.mr_fct_transactions) as last_transaction_date,
        (select max(alert_date) from monitoring.alert_events) as last_alert_date,
        (select min(alert_date) from monitoring.alert_events) as earliest_alert_date
)
select
    last_transaction_date,
    last_alert_date,
    earliest_alert_date,
    case
        when last_alert_date is null then '告警表为空，经营告警从未落库'
        when last_alert_date < last_transaction_date then '告警停在业务日历之后，管道在门禁前中断'
        when earliest_alert_date < date '2026-01-01' then '残留 Olist 时代告警'
    end as failure_reason
from boundaries
where last_alert_date is null
   or last_alert_date < last_transaction_date
   or earliest_alert_date < date '2026-01-01'
