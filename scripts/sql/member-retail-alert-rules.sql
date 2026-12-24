CREATE TABLE IF NOT EXISTS monitoring.alert_events (
    id bigserial PRIMARY KEY,
    rule_code varchar(64) NOT NULL,
    alert_date date NOT NULL,
    severity varchar(20) NOT NULL,
    metric_value numeric(14,4) NOT NULL,
    threshold_value numeric(14,2) NOT NULL,
    message text NOT NULL,
    created_at timestamp NOT NULL DEFAULT now(),
    UNIQUE (rule_code, alert_date)
);

ALTER TABLE monitoring.alert_events
  ADD COLUMN IF NOT EXISTS active boolean NOT NULL DEFAULT true;
ALTER TABLE monitoring.alert_events
  ADD COLUMN IF NOT EXISTS recovered_at timestamp NULL;
