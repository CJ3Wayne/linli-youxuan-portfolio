select
  r.*,
  case
    when r.last_transaction_date is null then '未首购'
    when r.recency_days >= {{ var('recall_inactive_days', 30) }} then '沉默待召回'
    when r.r_score >= 4 and r.f_score >= 4 and r.m_score >= 4 then '高价值活跃'
    when r.f_score >= 4 then '高频潜力'
    else '稳定成长'
  end as segment_name,
  case
    when r.last_transaction_date is null then 5
    when r.recency_days >= {{ var('recall_inactive_days', 30) }} then 4
    when r.r_score >= 4 and r.f_score >= 4 and r.m_score >= 4 then 1
    when r.f_score >= 4 then 2
    else 3
  end as segment_rank
from {{ ref('mr_fct_member_rfm') }} r
