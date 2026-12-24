-- 召回回执复盘：严格使用联系时间之后、观察窗口内的交易；未满窗口不判失败。
with actions as (
  select * from {{ ref('stg_member_retail__recall_actions') }}
), observed as (
  select
    a.action_id,
    a.member_id,
    a.snapshot_date,
    a.assigned_date,
    a.owner_name,
    a.contacted_at,
    a.status,
    a.result,
    a.notes,
    case when a.contacted_at is null then null else a.contacted_at::date + 7 end as window_7_end,
    case when a.contacted_at is null then null else a.contacted_at::date + 30 end as window_30_end,
    current_date as as_of_date
  from actions a
), metrics as (
  select
    o.*,
    count(t.transaction_id) filter (
      where o.contacted_at is not null
        and t.transaction_date::date > o.contacted_at::date
        and t.transaction_date::date <= o.window_7_end
    ) as transaction_count_7d,
    coalesce(sum(t.paid_amount) filter (
      where o.contacted_at is not null
        and t.transaction_date::date > o.contacted_at::date
        and t.transaction_date::date <= o.window_7_end
    ), 0)::numeric(18,2) as paid_amount_7d,
    count(t.transaction_id) filter (
      where o.contacted_at is not null
        and t.transaction_date::date > o.contacted_at::date
        and t.transaction_date::date <= o.window_30_end
    ) as transaction_count_30d,
    coalesce(sum(t.paid_amount) filter (
      where o.contacted_at is not null
        and t.transaction_date::date > o.contacted_at::date
        and t.transaction_date::date <= o.window_30_end
    ), 0)::numeric(18,2) as paid_amount_30d
  from observed o
  left join {{ ref('mr_fct_transactions') }} t on t.member_id = o.member_id
  group by o.action_id, o.member_id, o.snapshot_date, o.assigned_date, o.owner_name,
    o.contacted_at, o.status, o.result, o.notes, o.window_7_end, o.window_30_end, o.as_of_date
)
select
  m.*,
  case when m.contacted_at is null then '未联系'
       when m.as_of_date < m.window_7_end then '观察中'
       else '已完成' end as observation_7d_status,
  case when m.contacted_at is null then '未联系'
       when m.as_of_date < m.window_30_end then '观察中'
       else '已完成' end as observation_30d_status
from metrics m
