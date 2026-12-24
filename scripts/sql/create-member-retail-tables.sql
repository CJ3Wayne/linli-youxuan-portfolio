CREATE TABLE IF NOT EXISTS raw_ext.members (
    member_id varchar(32) PRIMARY KEY, member_name varchar(32) NOT NULL,
    city varchar(32) NOT NULL, member_level varchar(16) NOT NULL,
    registered_date date NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_ext.stores (
    store_id varchar(16) PRIMARY KEY, store_name varchar(64) NOT NULL,
    city varchar(32) NOT NULL, store_type varchar(16) NOT NULL, opened_date date NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_ext.products (
    product_id varchar(16) PRIMARY KEY, product_name varchar(64) NOT NULL,
    category_name varchar(32) NOT NULL, list_price numeric(14,2) NOT NULL CHECK (list_price > 0)
);
CREATE TABLE IF NOT EXISTS raw_ext.transactions (
    transaction_id varchar(32) PRIMARY KEY, member_id varchar(32) NOT NULL REFERENCES raw_ext.members(member_id),
    store_id varchar(16) NOT NULL REFERENCES raw_ext.stores(store_id), transaction_date date NOT NULL,
    gross_amount numeric(14,2) NOT NULL CHECK (gross_amount >= 0),
    discount_amount numeric(14,2) NOT NULL CHECK (discount_amount >= 0),
    paid_amount numeric(14,2) NOT NULL CHECK (paid_amount >= 0),
    CHECK (paid_amount = gross_amount - discount_amount)
);
CREATE TABLE IF NOT EXISTS raw_ext.transaction_items (
    transaction_id varchar(32) NOT NULL REFERENCES raw_ext.transactions(transaction_id), item_no integer NOT NULL,
    product_id varchar(16) NOT NULL REFERENCES raw_ext.products(product_id), quantity integer NOT NULL CHECK (quantity > 0),
    list_amount numeric(14,2) NOT NULL, discount_amount numeric(14,2) NOT NULL, paid_amount numeric(14,2) NOT NULL,
    PRIMARY KEY (transaction_id, item_no), CHECK (paid_amount = list_amount - discount_amount)
);
CREATE TABLE IF NOT EXISTS raw_ext.campaigns (
    campaign_id varchar(16) PRIMARY KEY, campaign_name varchar(64) NOT NULL, start_date date NOT NULL,
    end_date date NOT NULL, budget_amount numeric(14,2) NOT NULL CHECK (budget_amount >= 0)
);
CREATE TABLE IF NOT EXISTS raw_ext.campaign_members (
    campaign_id varchar(16) NOT NULL REFERENCES raw_ext.campaigns(campaign_id), member_id varchar(32) NOT NULL REFERENCES raw_ext.members(member_id),
    experiment_group varchar(16) NOT NULL CHECK (experiment_group IN ('treatment','control')),
    PRIMARY KEY (campaign_id, member_id)
);
CREATE TABLE IF NOT EXISTS raw_ext.coupons (
    coupon_id varchar(32) PRIMARY KEY, campaign_id varchar(16) NOT NULL REFERENCES raw_ext.campaigns(campaign_id),
    member_id varchar(32) NOT NULL REFERENCES raw_ext.members(member_id), coupon_amount numeric(14,2) NOT NULL CHECK (coupon_amount > 0),
    issued_date date NOT NULL, expiry_date date NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_ext.promotion_exposures (
    exposure_id varchar(32) PRIMARY KEY, campaign_id varchar(16) NOT NULL REFERENCES raw_ext.campaigns(campaign_id),
    member_id varchar(32) NOT NULL REFERENCES raw_ext.members(member_id), exposure_date date NOT NULL, channel varchar(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS raw_ext.coupon_redemptions (
    coupon_id varchar(32) PRIMARY KEY REFERENCES raw_ext.coupons(coupon_id), transaction_id varchar(32) NOT NULL REFERENCES raw_ext.transactions(transaction_id),
    redeemed_date date NOT NULL, redeemed_amount numeric(14,2) NOT NULL CHECK (redeemed_amount > 0)
);
CREATE TABLE IF NOT EXISTS raw_ext.sim_run_log (
    run_date date PRIMARY KEY, mode varchar(16) NOT NULL, inserted_transactions integer NOT NULL,
    inserted_items integer NOT NULL, status varchar(16) NOT NULL, executed_at timestamp NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_member_retail_transactions_date ON raw_ext.transactions(transaction_date);
CREATE INDEX IF NOT EXISTS idx_member_retail_transactions_member ON raw_ext.transactions(member_id);
