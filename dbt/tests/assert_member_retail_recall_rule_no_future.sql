{{ config(tags=["member_retail"]) }}

-- 任何快照交易都不能晚于观察日，防止系统今天或未来数据污染规则。
with bad as (
  select r.member_id
  from {{ ref('mr_fct_member_rfm') }} r
  join {{ ref('mr_fct_transactions') }} t using (member_id)
  where t.transaction_date::date > r.as_of_date
)
select * from bad
