select t.*, date_trunc('month', t.transaction_date)::date as transaction_month,
  to_char(date_trunc('month', t.transaction_date), 'YYYY年FMMM月') as transaction_month_label,
  m.city as member_city, s.store_name, s.city as store_city
from {{ ref('stg_member_retail__transactions') }} t
join {{ ref('stg_member_retail__members') }} m using (member_id)
join {{ ref('stg_member_retail__stores') }} s using (store_id)
