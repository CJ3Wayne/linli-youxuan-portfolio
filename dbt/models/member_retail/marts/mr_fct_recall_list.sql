select
  c.member_id,
  c.churn_risk_level,
  c.last_transaction_date,
  c.recency_days,
  c.paid_amount,
  c.paid_amount_90d,
  c.segment_name,
  case when c.churn_risk_level = '高风险' then 1 else 2 end as recall_priority,
  case when c.churn_risk_level = '高风险' then '满减券+电话回访' else '会员专属券' end as action_suggestion
from {{ ref('mr_fct_churn_risk') }} c
where c.churn_risk_level in ('高风险', '中风险')
