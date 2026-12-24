select i.*, t.transaction_date, date_trunc('month', t.transaction_date)::date as transaction_month,
  t.member_id, t.store_id, p.product_name, p.category_name
from {{ ref('stg_member_retail__transaction_items') }} i
join {{ ref('stg_member_retail__transactions') }} t using (transaction_id)
join {{ ref('stg_member_retail__products') }} p using (product_id)
