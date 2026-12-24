select
  r.member_id,
  r.as_of_date,
  r.last_transaction_date,
  r.recency_days,
  r.transaction_count,
  r.paid_amount,
  r.paid_amount_90d,
  s.segment_name,
  case
    when r.last_transaction_date is null then '未首购'
    when r.recency_days >= {{ var('recall_inactive_days', 30) }}
      and r.paid_amount_90d >= {{ var('recall_high_value_90d', 1000) }} then '高风险'
    when r.recency_days >= {{ var('recall_inactive_days', 30) }} then '中风险'
    else '低风险'
  end as churn_risk_level
from {{ ref('mr_fct_member_rfm') }} r
join {{ ref('mr_dim_member_segments') }} s using (member_id)
