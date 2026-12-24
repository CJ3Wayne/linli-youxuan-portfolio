select campaign_id, member_id, experiment_group
from {{ source('member_retail', 'campaign_members') }}
