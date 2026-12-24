select transaction_id, item_no, product_id, quantity, list_amount, discount_amount, paid_amount
from {{ source('member_retail', 'transaction_items') }}
