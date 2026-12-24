select member_id, member_name, city, member_level, registered_date
from {{ source('member_retail', 'members') }}
