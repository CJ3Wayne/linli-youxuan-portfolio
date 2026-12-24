select coupon_id, campaign_id, member_id, coupon_amount, issued_date, expiry_date
from {{ source('member_retail', 'coupons') }}
