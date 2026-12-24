select transaction_id, member_id, store_id, transaction_date, gross_amount, discount_amount, paid_amount
from {{ source('member_retail', 'transactions') }}
