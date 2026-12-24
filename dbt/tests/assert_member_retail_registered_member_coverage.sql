{{ config(tags=["member_retail"]) }}

-- 每个在册会员都必须在快照中恰好一行；无交易会员留在“未首购”。
with counts as (
  select m.member_id, count(r.member_id) as snapshot_rows
  from {{ ref('mr_dim_members') }} m
  left join {{ ref('mr_fct_member_rfm') }} r using (member_id)
  group by m.member_id
)
select member_id
from counts
where snapshot_rows <> 1
