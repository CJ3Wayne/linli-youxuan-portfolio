"""中文会员零售链路的阻断性质量门禁和经营告警。"""
import argparse
import hashlib
import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import psycopg2

try:
    from db_connection import dsn
    from member_retail_alerts import format_alert
    from member_retail_run_state import read_state, update_state
except ModuleNotFoundError:  # pragma: no cover - 仅测试/包导入路径
    from scripts.db_connection import dsn
    from scripts.member_retail_alerts import format_alert
    from scripts.member_retail_run_state import read_state, update_state


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DSN = dsn()
RULES = {
    "交易与明细金额平衡": "select count(*) from (select coalesce(t.transaction_id,i.transaction_id) from (select transaction_id,gross_amount,paid_amount from analytics.mr_fct_transactions) t full outer join (select transaction_id,sum(list_amount) listed,sum(paid_amount) paid from analytics.mr_fct_transaction_items group by transaction_id) i using(transaction_id) where t.transaction_id is null or i.transaction_id is null or t.gross_amount is distinct from i.listed or t.paid_amount is distinct from i.paid) x",
    "交易明细维度完整": "select count(*) from analytics.mr_fct_transaction_items i left join analytics.mr_dim_products p using(product_id) left join analytics.mr_dim_members m using(member_id) left join analytics.mr_dim_stores s using(store_id) where p.product_id is null or m.member_id is null or s.store_id is null",
    "召回名单会员唯一": "select count(*) from (select member_id from analytics.mr_fct_recall_list group by member_id having count(*) > 1) x",
    "实验组互斥": "select count(*) from (select campaign_id,member_id from raw_ext.campaign_members group by 1,2 having count(*) > 1) x",
    "券重复核销": "select count(*) from (select coupon_id from raw_ext.coupon_redemptions group by 1 having count(*) > 1) x",
}
ALERTS = {
    "GMV_DROP": ("warning", "select coalesce(sum(paid_amount), 0) from analytics.mr_fct_transactions where transaction_date=%s", "select coalesce(sum(paid_amount), 0) from analytics.mr_fct_transactions where transaction_date=(select max(transaction_date) from analytics.mr_fct_transactions where transaction_date < %s)", Decimal("0.70"), "当日实付GMV低于上一交易日70%"),
    "COUPON_REDEMPTION_DROP": ("warning", "select coalesce(redemption_rate, 0) from analytics.mr_fct_campaign_experiment_results where experiment_group='treatment' limit 1", "select 0.10", Decimal("1.00"), "实验组券核销率低于10%"),
    # 固定演示阈值，不按当前人数或上次告警值动态放宽；业务真实容量标定需另行配置。
    "HIGH_VALUE_MEMBER_INACTIVE": ("warning", "select count(*) from analytics.mr_fct_recall_list where churn_risk_level='高风险'", "select 40", Decimal("1.00"), "高风险召回会员超过40人演示阈值"),
    "CAMPAIGN_LIFT_BELOW_ZERO": ("critical", "select coalesce(incremental_revenue, 0) from analytics.mr_fct_campaign_experiment_results where experiment_group='treatment' limit 1", "select 0", Decimal("1.00"), "实验组实付差低于零"),
}

parser = argparse.ArgumentParser()
parser.add_argument("--run-date", type=str)
parser.add_argument("--run-id", type=str)
args = parser.parse_args()
failed = []
with psycopg2.connect(DSN) as conn, conn.cursor() as cur:
    cur.execute((Path(__file__).parent / "sql" / "member-retail-alert-rules.sql").read_text(encoding="utf-8"))
    total_rules = len(RULES)
    for name, query in RULES.items():
        cur.execute(query)
        count = cur.fetchone()[0]
        print(f"[质量] {name}: {'通过' if count == 0 else f'失败({count})'}")
        if count: failed.append(name)
    cur.execute("select coalesce(%s::date, max(transaction_date)) from analytics.mr_fct_transactions", (args.run_date,))
    event_date = cur.fetchone()[0]
    for rule_code, (severity, observed_sql, threshold_sql, multiplier, details) in ALERTS.items():
        cur.execute(observed_sql, (event_date,) if "%s" in observed_sql else ())
        observed = cur.fetchone()[0]
        cur.execute(threshold_sql, (event_date,) if "%s" in threshold_sql else ())
        threshold = cur.fetchone()[0]
        triggered = observed < threshold * multiplier if rule_code in {"GMV_DROP", "COUPON_REDEMPTION_DROP", "CAMPAIGN_LIFT_BELOW_ZERO"} else observed > threshold
        cur.execute(
            "insert into monitoring.alert_events(rule_code,alert_date,severity,metric_value,threshold_value,message,active,recovered_at) "
            "values(%s,%s,%s,%s,%s,%s,%s,%s) "
            "on conflict(alert_date,rule_code) do update set severity=excluded.severity,metric_value=excluded.metric_value,threshold_value=excluded.threshold_value,message=excluded.message,active=excluded.active,recovered_at=excluded.recovered_at,created_at=now()",
            (rule_code, event_date, severity if triggered else "info", observed, threshold,
             details if triggered else f"{details}；本业务日未触发，状态正常",
             triggered, None if triggered else datetime.now().replace(tzinfo=None)),
        )
        display = format_alert(rule_code, observed, threshold)
        print(f"[告警] {display['summary']}：{'触发' if triggered else '正常'}")
    # 心跳行：规则没触发时 monitoring.alert_events 一行都不会写，"告警表为空"
    # 就同时意味着"今天没异常"和"门禁根本没跑"，下游无法区分（dbt 的告警时效
    # 断言也会在无异常的日子长期误报）。每天固定落一行 info，代表门禁跑过、
    # 阻断项通过情况如何；alert_date 因此可作为业务日历新鲜度的凭据。
    cur.execute(
        "insert into monitoring.alert_events(rule_code,alert_date,severity,metric_value,threshold_value,message) "
        "values(%s,%s,'info',%s,%s,%s) "
        "on conflict(alert_date,rule_code) do update set metric_value=excluded.metric_value,threshold_value=excluded.threshold_value,message=excluded.message,created_at=now()",
        (
            "PIPELINE_HEARTBEAT",
            event_date,
            len(RULES) - len(failed),
            len(RULES),
            f"质量门禁已运行：{len(RULES) - len(failed)}/{len(RULES)} 项不变量通过"
            + ("；失败项：" + "、".join(failed) if failed else ""),
        ),
    )
    if args.run_id:
        cur.execute("select max(transaction_date)::date from analytics.mr_fct_transactions")
        cutoff = cur.fetchone()[0]
        cur.execute("select count(*)::text || ':' || coalesce(max(transaction_date)::text,'') || ':' || coalesce(round(sum(paid_amount),2)::text,'0') from analytics.mr_fct_transactions")
        fingerprint = hashlib.sha256(cur.fetchone()[0].encode("utf-8")).hexdigest()
        state = read_state()
        update_state(args.run_id, data_cutoff=cutoff.isoformat() if cutoff else None,
                     data_fingerprint=fingerprint,
                     quality={"passed": total_rules - len(failed), "total": total_rules,
                              "status": "failed" if failed else "passed"},
                     status="blocked" if failed else "quality_passed")
sys.exit(1 if failed else 0)
