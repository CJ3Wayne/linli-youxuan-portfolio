{{ config(tags=["member_retail"]) }}

-- 交易实付已包含券让利；活动增量不能再次减 coupon_cost。
-- 该测试返回任何错误的实验结果行，合法结果为空集。
with grouped as (
  select
    experiment_group,
    member_count,
    paid_amount,
    incremental_revenue,
    coupon_cost,
    round((paid_amount / nullif(member_count, 0)), 2) as rounded_per_member
  from {{ ref('mr_fct_campaign_experiment_results') }}
), pairs as (
  select
    t.paid_amount as treatment_paid,
    c.paid_amount as control_paid,
    t.member_count as treatment_members,
    c.member_count as control_members,
    t.incremental_revenue
  from grouped t
  join grouped c on c.experiment_group = 'control'
  where t.experiment_group = 'treatment'
)
select *
from pairs
where treatment_members = 0
   or control_members = 0
   or incremental_revenue is distinct from round(
       (treatment_paid / treatment_members - control_paid / control_members) * treatment_members, 2
     )
