select
  action_id,
  member_id,
  snapshot_date,
  assigned_date,
  owner_name,
  contacted_at,
  status,
  result,
  notes,
  created_at,
  updated_at
from {{ source('member_retail', 'recall_actions') }}
