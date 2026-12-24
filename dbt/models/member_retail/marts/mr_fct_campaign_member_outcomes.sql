-- 活动会员级结果：保留全部分派会员（含零购买），供配对完整性和金额分解自测。
with windows as (
  select campaign_id, campaign_name, start_date, end_date,
         (end_date - start_date + 1)::int as window_days
  from {{ ref('stg_member_retail__campaigns') }}
), assigned as (
  select cm.campaign_id, cm.member_id, cm.experiment_group,
         ((substring(cm.member_id from 2)::int - 1) / 2)::int as pair_id,
         w.campaign_name, w.start_date, w.end_date, w.window_days
  from {{ ref('stg_member_retail__campaign_members') }} cm
  join windows w using (campaign_id)
), member_metrics as (
  select
    a.*,
    count(t.transaction_id) filter (where t.transaction_date between a.start_date and a.end_date) as transaction_count,
    coalesce(sum(t.paid_amount) filter (where t.transaction_date between a.start_date and a.end_date), 0)::numeric(18,2) as paid_amount,
    coalesce(sum(t.discount_amount) filter (where t.transaction_date between a.start_date and a.end_date), 0)::numeric(18,2) as discount_amount
  from assigned a
  left join {{ ref('mr_fct_transactions') }} t on t.member_id = a.member_id
  group by a.campaign_id, a.member_id, a.experiment_group, a.pair_id, a.campaign_name,
           a.start_date, a.end_date, a.window_days
), redemptions as (
  select c.campaign_id, c.member_id, count(r.coupon_id)::int as redemption_count,
         coalesce(sum(r.redeemed_amount),0)::numeric(18,2) as coupon_cost
  from {{ ref('stg_member_retail__coupons') }} c
  left join {{ ref('stg_member_retail__coupon_redemptions') }} r using (coupon_id)
  group by c.campaign_id, c.member_id
), baseline as (
  select a.campaign_id, a.member_id,
         count(t.transaction_id) as baseline_transaction_count,
         coalesce(sum(t.paid_amount),0)::numeric(18,2) as baseline_paid_amount
  from assigned a
  left join {{ ref('mr_fct_transactions') }} t
    on t.member_id = a.member_id
   and t.transaction_date >= a.start_date - a.window_days
   and t.transaction_date < a.start_date
  group by a.campaign_id, a.member_id
)
select m.campaign_id, m.member_id, m.experiment_group, m.pair_id,
       m.campaign_name, m.start_date, m.end_date, m.window_days,
       m.transaction_count, m.paid_amount, m.discount_amount,
       coalesce(r.redemption_count,0) as redemption_count,
       coalesce(r.coupon_cost,0) as coupon_cost,
       b.baseline_transaction_count, b.baseline_paid_amount
from member_metrics m
left join redemptions r using (campaign_id, member_id)
left join baseline b using (campaign_id, member_id)
