select product_id, product_name, category_name, list_price
from {{ source('member_retail', 'products') }}
