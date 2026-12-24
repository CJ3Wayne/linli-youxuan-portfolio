select campaign_id, campaign_name, start_date, end_date, budget_amount
from {{ source('member_retail', 'campaigns') }}
