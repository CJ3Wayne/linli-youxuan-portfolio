-- 活动窗口取自 campaigns 表，不再硬编码 8 月：日期一旦漂移，实验组/对照组的
-- 观察窗口会静默跟着错，报表上仍是"活动全周期"口径。
with campaign_window as (
  select campaign_id, campaign_name, start_date, end_date, budget_amount
  from {{ ref('stg_member_retail__campaigns') }}
), txn as (
  select cm.campaign_id, cm.experiment_group, cm.member_id,
    count(t.transaction_id) as transaction_count,
    coalesce(sum(t.paid_amount), 0) as paid_amount
  from {{ ref('stg_member_retail__campaign_members') }} cm
  join campaign_window w using (campaign_id)
  left join {{ ref('mr_fct_transactions') }} t
    on t.member_id = cm.member_id
   and t.transaction_date between w.start_date and w.end_date
  group by 1,2,3
), redemption_per_coupon as (
  -- 先按券聚合：一张券理论上只核销一次，但直接 join 明细会让成员行翻倍，
  -- 后续 sum(paid_amount) 跟着虚高。
  select coupon_id, count(*) as redemption_count, sum(redeemed_amount) as coupon_cost
  from {{ ref('stg_member_retail__coupon_redemptions') }}
  group by coupon_id
), redemptions as (
  select cm.campaign_id, cm.experiment_group, cm.member_id,
    coalesce(sum(r.redemption_count), 0) as redemption_count,
    coalesce(sum(r.coupon_cost), 0) as coupon_cost
  from {{ ref('stg_member_retail__campaign_members') }} cm
  left join {{ ref('stg_member_retail__coupons') }} c
    on c.campaign_id = cm.campaign_id and c.member_id = cm.member_id
  left join redemption_per_coupon r on r.coupon_id = c.coupon_id
  group by 1,2,3
), assigned as (
  select txn.campaign_id, txn.experiment_group, txn.member_id,
    txn.transaction_count, txn.paid_amount,
    coalesce(redemptions.redemption_count, 0) as redemption_count,
    coalesce(redemptions.coupon_cost, 0) as coupon_cost
  from txn
  left join redemptions using (campaign_id, experiment_group, member_id)
), grouped as (
  select campaign_id, experiment_group, count(*) as member_count, sum(transaction_count) as transaction_count,
    sum(paid_amount) as paid_amount, sum(redemption_count) as redemption_count,
    sum(coupon_cost) as coupon_cost
  from assigned group by 1,2
)
select g.*, campaign_window.campaign_name, campaign_window.start_date, campaign_window.end_date,
  campaign_window.budget_amount,
  round(g.redemption_count::numeric / nullif(g.member_count,0),4) as redemption_rate,
  round(g.paid_amount / nullif(g.member_count,0),2) as revenue_per_member,
  -- 增量收入：按"组内人均实付差 × 实验组人数"估计（ITT 口径，保留所有已分派会员，
  -- 含零购买者）。两组人数相等时与直接差额一致；人数不等时不会只因组更大就算出更多增量。
  --
  -- 为什么不减券成本：paid_amount 是**已扣优惠的实付**，券让利的影响已经包含在
  -- 实付差里。再减一次 coupon_cost 等于把同一笔优惠扣两次（曾得到 894.70 而非 1,590.70）。
  -- 券让利应单独展示为"活动券让利"，不并入增量。
  case when g.experiment_group = 'treatment'
       then round((g.paid_amount / nullif(g.member_count,0)
                   - c.paid_amount / nullif(c.member_count,0)) * g.member_count, 2) end as incremental_revenue,
  -- 已废弃列：原为 incremental_revenue − coupon_cost（重复扣减，见上）。
  -- 保留列名以兼容下游 schema，值等同 incremental_revenue；业务输出不再使用，
  -- 字典标注废弃，下一轮删除。
  case when g.experiment_group = 'treatment'
       then round((g.paid_amount / nullif(g.member_count,0)
                   - c.paid_amount / nullif(c.member_count,0)) * g.member_count, 2) end as net_incremental_revenue,
  -- 中文分组名：报表类目直接显示，避免中文报告里出现英文 treatment/control
  case when g.experiment_group = 'treatment' then '实验组' else '对照组' end as experiment_group_cn
from grouped g
left join grouped c on c.campaign_id = g.campaign_id and c.experiment_group = 'control'
join campaign_window on campaign_window.campaign_id = g.campaign_id
