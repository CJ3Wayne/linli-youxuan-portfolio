{{ config(tags=['member_retail']) }}

-- 回执结果必须不把联系当日或观察窗外交易计入7/30天。
select *
from {{ ref('mr_fct_recall_action_results') }}
where transaction_count_7d < 0
   or transaction_count_30d < transaction_count_7d
   or paid_amount_7d < 0
   or paid_amount_30d < paid_amount_7d
