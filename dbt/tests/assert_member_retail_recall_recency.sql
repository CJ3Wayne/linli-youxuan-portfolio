{{ config(tags=["member_retail"]) }}

-- 召回名单只能包含已购买且距数据截止日 >=30 天的会员；90天实付边界决定风险等级。
select member_id
from {{ ref('mr_fct_recall_list') }}
where last_transaction_date is null
   or recency_days < {{ var('recall_inactive_days', 30) }}
   or (churn_risk_level = '高风险' and paid_amount_90d < {{ var('recall_high_value_90d', 1000) }})
   or (churn_risk_level = '中风险' and paid_amount_90d >= {{ var('recall_high_value_90d', 1000) }})
