-- 会员快照：按数据截止日计算绝对未购买天数与近90天价值。
-- LEFT JOIN 在册会员，确保无交易会员进入“未首购”而不是被事实表内连接吞掉。
with as_of as (
  select max(transaction_date)::date as as_of_date
  from {{ ref('mr_fct_transactions') }}
), member_orders as (
  select
    m.member_id,
    a.as_of_date,
    max(t.transaction_date)::date as last_transaction_date,
    count(t.transaction_id)::int as transaction_count,
    coalesce(sum(t.paid_amount), 0)::numeric(18,2) as paid_amount,
    count(t.transaction_id) filter (
      where t.transaction_date > a.as_of_date - {{ var('recall_90d_days', 90) }}
        and t.transaction_date <= a.as_of_date
    )::int as transaction_count_90d,
    coalesce(sum(t.paid_amount) filter (
      where t.transaction_date > a.as_of_date - {{ var('recall_90d_days', 90) }}
        and t.transaction_date <= a.as_of_date
    ), 0)::numeric(18,2) as paid_amount_90d
  from {{ ref('mr_dim_members') }} m
  cross join as_of a
  left join {{ ref('mr_fct_transactions') }} t
    on t.member_id = m.member_id
   and t.transaction_date::date <= a.as_of_date
  group by m.member_id, a.as_of_date
), scored_purchasers as (
  select
    o.*,
    (o.as_of_date - o.last_transaction_date)::int as recency_days,
    ntile(5) over (order by o.last_transaction_date) as r_score,
    ntile(5) over (order by o.transaction_count) as f_score,
    ntile(5) over (order by o.paid_amount) as m_score
  from member_orders o
  where o.last_transaction_date is not null
)
select
  o.member_id,
  o.as_of_date,
  o.last_transaction_date,
  coalesce(s.recency_days, 0)::int as recency_days,
  o.transaction_count,
  o.paid_amount,
  o.transaction_count_90d,
  o.paid_amount_90d,
  coalesce(s.r_score, 0)::int as r_score,
  coalesce(s.f_score, 0)::int as f_score,
  coalesce(s.m_score, 0)::int as m_score
from member_orders o
left join scored_purchasers s using (member_id, as_of_date, last_transaction_date,
  transaction_count, paid_amount, transaction_count_90d, paid_amount_90d)
