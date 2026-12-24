{{ config(tags=["member_retail"]) }}

with item_totals as (
  select transaction_id,
         sum(list_amount) as listed,
         sum(paid_amount) as paid
  from {{ ref('mr_fct_transaction_items') }}
  group by transaction_id
)
select coalesce(t.transaction_id, i.transaction_id) as transaction_id
from {{ ref('mr_fct_transactions') }} t
full outer join item_totals i using (transaction_id)
where t.transaction_id is null
   or i.transaction_id is null
   or t.gross_amount is distinct from i.listed
   or t.paid_amount is distinct from i.paid
