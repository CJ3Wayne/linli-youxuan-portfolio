{{ config(tags=["member_retail"]) }}
-- Item list amount must be based on the product master price and quantity.
select 1
from {{ ref('mr_fct_transaction_items') }} i
join {{ ref('mr_dim_products') }} p using (product_id)
where i.list_amount <> round(p.list_price * i.quantity, 2)
