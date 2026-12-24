{{ config(tags=["member_retail"]) }}
-- 业务日期不得晚于系统日期。
-- daily 模式原先取 max(transaction_date)+1 自动续接业务日历，管道补跑时会把
-- 业务日期推到系统日期之后（库内曾出现 09-21 的数据而当天是 09-19），
-- 于是"数据截至"标识、告警时效和"最近刷新"全部自相矛盾。
-- 生成脚本已加上限，这条断言负责在上限失效时报警。
select transaction_date, count(*) as transaction_count
from {{ ref('mr_fct_transactions') }}
where transaction_date > current_date
group by transaction_date
order by 1
