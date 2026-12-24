select coupon_id, transaction_id, redeemed_date, redeemed_amount
from {{ source('member_retail', 'coupon_redemptions') }}
