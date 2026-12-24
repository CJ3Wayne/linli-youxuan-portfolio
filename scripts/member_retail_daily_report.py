"""生成邻里优选经营日报，并可选推送飞书交互卡片。"""

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

import psycopg2

try:
    from db_connection import dsn
    from member_retail_alerts import format_alert
    from member_retail_run_state import assert_output_allowed, read_state
except ModuleNotFoundError:  # pragma: no cover - 仅测试/包导入路径
    from scripts.db_connection import dsn
    from scripts.member_retail_alerts import format_alert
    from scripts.member_retail_run_state import assert_output_allowed, read_state


DSN = dsn()
OUT = Path(__file__).resolve().parent.parent / "outputs" / "邻里优选交付验收" / "evidence"

SEVERITY_NAMES = {
    "critical": "严重",
    "warning": "预警",
    "info": "提示",
}


def display_severity(value):
    """把监控层内部严重级别翻译成业务日报可读的中文。"""
    return SEVERITY_NAMES.get(str(value).lower(), "预警")


def read_model_refresh_state():
    """读取 refresh_powerbi.py 写下的刷新状态，用于判断看板缓存是否陈旧。

    缺失文件说明从未跑过刷新；outcome=skipped 说明管道成功但模型没刷新，
    这两者都必须在日报里显式说出来，不能让"管道完成"被读成"看板已更新"。
    """
    state_file = Path(__file__).resolve().parent.parent / "logs" / "refresh_state.json"
    if not state_file.exists():
        return {"outcome": "never-run", "last_success_at": None, "last_attempt_at": None}
    try:
        return json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"outcome": "unreadable", "last_success_at": None, "last_attempt_at": None}


def load_report_data():
    """从当前会员零售模型读取日报与飞书卡片所需指标。

    "日报"的所有核心指标必须是业务日期当天的量，全期累计另设一组并明确标注。
    此前实现直接对全表求和，导致 3115 笔 / 71 万元的历史累计被印在
    "业务日期：某一日"下面，任何读者都会把它当成单日结果。
    """
    with psycopg2.connect(DSN) as conn, conn.cursor() as cur:
        cur.execute("select max(transaction_date) from analytics.mr_fct_transactions")
        report_date = cur.fetchone()[0]

        cur.execute(
            """
            select count(*), coalesce(sum(gross_amount), 0), coalesce(sum(discount_amount), 0),
                   coalesce(sum(paid_amount), 0), count(distinct member_id)
            from analytics.mr_fct_transactions
            where transaction_date = %s
            """,
            (report_date,),
        )
        day_tx, day_gmv, day_discount, day_paid, day_members = cur.fetchone()

        cur.execute(
            """
            select coalesce(sum(paid_amount), 0)
            from analytics.mr_fct_transactions
            where transaction_date = (
                select max(transaction_date) from analytics.mr_fct_transactions
                where transaction_date < %s
            )
            """,
            (report_date,),
        )
        prev_paid = cur.fetchone()[0]

        cur.execute(
            """
            select count(*), coalesce(sum(paid_amount), 0)
            from analytics.mr_fct_transactions
            where transaction_date >= date_trunc('month', %s::date) and transaction_date <= %s
            """,
            (report_date, report_date),
        )
        mtd_tx, mtd_paid = cur.fetchone()

        cur.execute(
            """
            select count(*), coalesce(sum(paid_amount), 0), count(distinct member_id)
            from analytics.mr_fct_transactions
            """
        )
        total_tx, total_paid, total_members = cur.fetchone()

        cur.execute(
            """
            select redemption_rate, incremental_revenue, budget_amount, coupon_cost,
                   start_date, end_date
            from analytics.mr_fct_campaign_experiment_results
            where experiment_group = 'treatment'
            """
        )
        redemption_rate, incremental_revenue, budget_amount, activity_cost, campaign_start, campaign_end = cur.fetchone()
        cur.execute("select count(*) from analytics.mr_fct_recall_list")
        recall_count = cur.fetchone()[0]

        cur.execute("select max(alert_date) from monitoring.alert_events")
        last_alert_date = cur.fetchone()[0]
        cur.execute(
            """
            select rule_code, severity, metric_value, threshold_value
            from monitoring.alert_events
            where alert_date = %s and severity <> 'info'
            order by severity, rule_code
            """,
            (report_date,),
        )
        alerts = cur.fetchall()
        # info 行是门禁心跳而不是异常：它回答"今天门禁跑过没有"，归数据健康段。
        cur.execute(
            """
            select rule_code, severity, metric_value, threshold_value
            from monitoring.alert_events
            where alert_date = %s
              and rule_code = 'PIPELINE_HEARTBEAT'
              and severity = 'info'
            order by rule_code
            """,
            (report_date,),
        )
        heartbeat_rows = cur.fetchall()

    # 告警为空有两种完全不同的含义：真的没有异常，或者门禁那天根本没跑。
    # 原实现把后者渲染成"未触发经营告警"并把卡片标绿，属于假阴性。
    return {
        "report_date": report_date.isoformat(),
        "day_transaction_count": day_tx or 0,
        "day_gmv": float(day_gmv or 0),
        "day_discount": float(day_discount or 0),
        "day_paid": float(day_paid or 0),
        "day_active_members": day_members or 0,
        "prev_paid": float(prev_paid or 0),
        "paid_change": (float(day_paid or 0) - float(prev_paid or 0)) / float(prev_paid) if prev_paid else None,
        "mtd_transaction_count": mtd_tx or 0,
        "mtd_paid": float(mtd_paid or 0),
        "total_transaction_count": total_tx or 0,
        "total_paid": float(total_paid or 0),
        "total_active_members": total_members or 0,
        "redemption_rate": float(redemption_rate or 0),
        "incremental_revenue": float(incremental_revenue or 0),
        "activity_cost": float(activity_cost or 0),
        "campaign_window": f"{campaign_start:%Y-%m-%d}~{campaign_end:%Y-%m-%d}",
        # 不再输出"净增量收益"：paid_amount 是已扣优惠的实付，券让利已包含在实付差里，
        # 再减一次券成本等于同一笔优惠扣两次（曾得到 894.70 而非 1,590.70）。
        # 券让利单独展示，见 coupon_cost 与 lift_per_coupon_yuan。
        # 倍数在零券让利时"未定义"（不是 0——0 会被读成"没效果"）。
        "lift_per_coupon_yuan": (
            float(incremental_revenue / activity_cost) if activity_cost else None
        ),
        "budget_amount": float(budget_amount or 0),
        "budget_execution": float((activity_cost or 0) / budget_amount) if budget_amount else 0,
        "recall_count": recall_count or 0,
        "heartbeats": [
            {"severity": severity, **format_alert(rule_code, metric_value, threshold_value)}
            for rule_code, severity, metric_value, threshold_value in heartbeat_rows
        ],
        "alerts": [
            {
                "severity": severity,
                **format_alert(rule_code, metric_value, threshold_value),
            }
            for rule_code, severity, metric_value, threshold_value in alerts
        ],
        "alert_layer_current": bool(heartbeat_rows)
        or (last_alert_date is not None and last_alert_date >= report_date),
        "last_alert_date": last_alert_date.isoformat() if last_alert_date else None,
        "model_refresh": read_model_refresh_state(),
    }


def data_health_lines(data):
    """把"数据本身可信吗"独立成一段，避免全链路自动化只报成功不报陈旧。"""
    lines = []
    if data["heartbeats"]:
        lines.append(
            f"- 质量门禁已于 {data['report_date']} 运行：{data['heartbeats'][0]['actual']}。"
        )
    elif not data["alert_layer_current"]:
        lines.append(
            f"- 业务日期 {data['report_date']} 没有门禁心跳行"
            f"（告警层最近一次写入：{data['last_alert_date'] or '（空）'}）："
            "管道在生成之后、门禁之前中断过，以下告警段不可采信。"
        )
    refresh = data["model_refresh"]
    outcome = refresh.get("outcome")
    if outcome == "refreshed":
        lines.append(f"- Power BI 模型刷新成功：{refresh.get('last_success_at')}。")
    elif outcome == "skipped":
        lines.append(
            f"- Power BI 模型未刷新（{refresh.get('detail') or 'Desktop 未运行'}），"
            f"看板仍停留在 {refresh.get('last_success_at') or '更早'} 的缓存。"
        )
    else:
        lines.append(f"- Power BI 模型刷新状态异常：{outcome}（{refresh.get('detail') or '无记录'}）。")
    return lines


def build_daily_report(data):
    """生成可直接阅读的Markdown经营日报。"""
    alerts = data["alerts"]
    alert_text = (
        "\n".join(
            f"- [{display_severity(item['severity'])}] {item['summary']}"
            for item in alerts
        )
        if alerts
        else "- 当前未触发经营告警，按召回名单优先级推进会员触达。"
    )
    change_text = (
        f"{data['paid_change']:+.1%}" if data["paid_change"] is not None else "无法计算（缺上一交易日）"
    )
    return (
        f"# 邻里优选经营日报\n\n"
        f"业务日期：{data['report_date']}\n\n"
        f"## 当日表现\n\n"
        f"- 交易数：{data['day_transaction_count']}\n"
        f"- GMV（原价）：{data['day_gmv']:.2f}元\n"
        f"- 优惠成本：{data['day_discount']:.2f}元\n"
        f"- 实付GMV：{data['day_paid']:.2f}元（环比 {change_text}）\n"
        f"- 活跃会员：{data['day_active_members']}\n\n"
        f"## 月度与全期累计（对照用，非当日值）\n\n"
        f"- 本月至当日交易数：{data['mtd_transaction_count']}，实付GMV：{data['mtd_paid']:.2f}元\n"
        f"- 全期交易数：{data['total_transaction_count']}，实付GMV：{data['total_paid']:.2f}元，"
        f"累计活跃会员：{data['total_active_members']}\n\n"
        f"## 营销活动（{data['campaign_window']} 全周期口径）\n\n"
        f"- 活动核销率：{data['redemption_rate']:.2%}\n"
        f"- 实验组较对照组实付差：{data['incremental_revenue']:.2f}元\n"
        f"- 活动券让利：{data['activity_cost']:.2f}元\n"
        f"- 每 1 元券让利对应实付差：{lift_text(data['lift_per_coupon_yuan'])}\n"
        f"- 预算执行率：{data['budget_execution']:.2%}\n"
        f"- 待召回会员：{data['recall_count']}\n\n"
        f"## 数据健康\n\n{chr(10).join(data_health_lines(data))}\n\n"
        f"## 异常与行动建议\n\n{alert_text}\n"
    )


def build_feishu_card(data):
    """生成飞书自定义机器人可接受的交互卡片payload。"""
    alerts = data["alerts"]
    # 告警层停摆或模型未刷新时卡片不能标绿，否则"没消息"被读成"好消息"。
    healthy = data["alert_layer_current"] and data["model_refresh"].get("outcome") == "refreshed"
    template = "red" if alerts else ("grey" if not healthy else "green")
    alert_text = (
        "\n".join(
            f"• **{item['summary']}**"
            for item in alerts
        )
        if alerts
        else "• 当前未触发经营告警，按召回名单优先级推进会员触达。"
    )
    change_text = (
        f"{data['paid_change']:+.1%}" if data["paid_change"] is not None else "—"
    )
    metrics = (
        f"**当日核心经营指标**\n"
        f"交易数：{data['day_transaction_count']}　实付GMV：¥{data['day_paid']:,.2f}（环比 {change_text}）\n"
        f"活跃会员：{data['day_active_members']}　待召回会员：{data['recall_count']}\n"
        f"本月至当日：{data['mtd_transaction_count']}笔　¥{data['mtd_paid']:,.2f}\n"
        f"活动核销率：{data['redemption_rate']:.2%}　实付差：¥{data['incremental_revenue']:,.2f}\n"
        f"活动券让利：¥{data['activity_cost']:,.2f}　每 1 元券让利对应实付差：{lift_text(data['lift_per_coupon_yuan'])}"
    )
    health_text = "\n".join(
        line.lstrip("- ") for line in data_health_lines(data)
    )
    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {"tag": "plain_text", "content": "邻里优选经营日报"},
                "template": template,
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**业务日期：{data['report_date']}**",
                    },
                },
                {"tag": "hr"},
                {"tag": "div", "text": {"tag": "lark_md", "content": metrics}},
                {"tag": "hr"},
                {"tag": "div", "text": {"tag": "lark_md", "content": f"**数据健康**\n{health_text}"}},
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**异常与行动建议**\n{alert_text}",
                    },
                },
            ],
        },
    }


def write_outputs(data):
    """写入日报和可作为作品集证据的飞书卡片预览。"""
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "会员零售经营日报.md").write_text(build_daily_report(data), encoding="utf-8")
    card = build_feishu_card(data)
    (OUT / "飞书经营日报卡片.json").write_text(
        json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return card


def lift_text(value):
    """券让利为 0 时倍数是"未定义"，不能补成 0（0 会被读成"没效果"）。"""
    return "未定义（本期无券让利）" if value is None else f"{value:.2f}倍"


def push_to_feishu(card, webhook):
    """向飞书自定义机器人Webhook发送卡片，失败时抛出明确异常。"""
    request = urllib.request.Request(
        webhook,
        data=json.dumps(card, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"飞书Webhook请求失败：{exc}") from exc

    code = body.get("code", body.get("StatusCode"))
    if code not in (0, "0"):
        message = body.get("msg") or body.get("StatusMessage") or "未知错误"
        raise RuntimeError(f"飞书Webhook返回失败：{code}，{message}")
    return body


def main():
    parser = argparse.ArgumentParser(description="生成邻里优选经营日报并可选推送飞书")
    parser.add_argument(
        "--push",
        action="store_true",
        help="显式发送到FEISHU_WEBHOOK；不指定时只生成本地日报和卡片预览",
    )
    parser.add_argument("--run-id", help="流水线运行ID；单独生成也必须引用当前状态")
    parser.add_argument("--cutoff", help="期望数据截止日")
    parser.add_argument(
        "--preview-push",
        action="store_true",
        help="兼容旧调用，生成卡片预览但不发送",
    )
    args = parser.parse_args()

    if args.push and args.preview_push:
        parser.error("--push与--preview-push不能同时使用")

    state = read_state()
    status = assert_output_allowed(args.run_id, args.cutoff)
    data = load_report_data()
    data["delivery_status"] = status
    card = write_outputs(data)
    print(f"日报与飞书卡片预览已生成：{OUT}")

    if args.push:
        # 故意只读进程环境变量，不走 db_connection.env() 的 .env 回退：
        # 发到真实飞书群必须是当次显式决定，不能被仓库里的 .env 长期打开。
        webhook = os.getenv("FEISHU_WEBHOOK", "").strip()
        if not webhook:
            raise RuntimeError("已指定--push，但未设置FEISHU_WEBHOOK环境变量。")
        response = push_to_feishu(card, webhook)
        print(f"飞书推送成功：{response}")
    elif args.preview_push:
        print("仅生成飞书卡片预览，未发送消息。")


if __name__ == "__main__":
    main()
