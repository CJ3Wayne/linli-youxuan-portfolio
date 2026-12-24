{{ config(tags=['member_retail']) }}

-- 生成的合成活动每个槽位必须恰好一实验、一对照。
select campaign_id, pair_id
from {{ ref('mr_fct_campaign_member_outcomes') }}
group by campaign_id, pair_id
having count(*) <> 2 or count(distinct experiment_group) <> 2
