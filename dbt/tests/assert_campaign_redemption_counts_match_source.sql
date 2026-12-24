{{ config(tags=["member_retail"]) }}
-- One coupon redemption must contribute one row to the campaign aggregate.
-- This catches transaction x coupon fan-out in the experiment mart.
with model_count as (
    select coalesce(sum(redemption_count), 0) as redemption_count
    from {{ ref('mr_fct_campaign_experiment_results') }}
), source_count as (
    select count(distinct coupon_id) as redemption_count
    from {{ ref('stg_member_retail__coupon_redemptions') }}
)
select 1
from model_count m
cross join source_count s
where m.redemption_count <> s.redemption_count
