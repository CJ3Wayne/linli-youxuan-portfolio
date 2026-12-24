create schema if not exists monitoring;

create table if not exists monitoring.alert_events (
    id bigserial primary key,
    alert_date date not null,
    rule_code varchar(40) not null,
    severity varchar(20) not null,
    metric_value numeric(14,4),
    threshold_value numeric(14,4),
    message text not null,
    created_at timestamp not null default now(),
    unique (alert_date, rule_code)
);

create index if not exists idx_alert_events_date
    on monitoring.alert_events (alert_date desc);
