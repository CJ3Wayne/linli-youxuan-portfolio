select store_id, store_name, city, store_type, opened_date
from {{ source('member_retail', 'stores') }}
