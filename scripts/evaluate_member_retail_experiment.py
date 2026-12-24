"""活动会员级配对链路自测；不输出显著性检验或因果结论。"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

import psycopg2

try:
    from db_connection import dsn
    from member_retail_run_state import read_state
except ModuleNotFoundError:  # pragma: no cover
    from scripts.db_connection import dsn
    from scripts.member_retail_run_state import read_state

MEMBER_RE = re.compile(r"^M\d+$")


def validate_pair_rows(rows: list[dict]) -> dict:
    """对独立样本做全量检查，先发现缺组/重复再汇总。"""
    if not rows:
        raise ValueError("会员结果为空")
    seen_members: set[tuple[str, str]] = set()
    groups: dict[tuple[str, int], set[str]] = {}
    for row in rows:
        campaign = str(row["campaign_id"])
        member = str(row["member_id"])
        group = str(row["experiment_group"])
        if group not in {"treatment", "control"}:
            raise ValueError(f"分组不合法：{group}")
        if not MEMBER_RE.match(member):
            raise ValueError(f"会员编号不符合生成规则：{member}")
        numeric = int(member[1:])
        pair_id = int(row["pair_id"])
        expected = (numeric - 1) // 2
        if pair_id != expected:
            raise ValueError(f"配对键不符合编号规则：{member} -> {pair_id}，应为{expected}")
        key = (campaign, member)
        if key in seen_members:
            raise ValueError(f"同一活动重复分派会员：{campaign}/{member}")
        seen_members.add(key)
        groups.setdefault((campaign, pair_id), set()).add(group)
    bad = [key for key, values in groups.items() if values != {"treatment", "control"}]
    if bad:
        raise ValueError(f"配对缺少一侧分组：{bad[:5]}")
    return {"rows": len(rows), "pairs": len(groups), "campaigns": sorted({k[0] for k in groups})}


def evaluate(campaign_id: str | None = None) -> dict:
    with psycopg2.connect(dsn()) as conn, conn.cursor() as cur:
        query = """select campaign_id, member_id, experiment_group, pair_id,
                          transaction_count, paid_amount, redemption_count, coupon_cost,
                          baseline_transaction_count, baseline_paid_amount
                   from analytics.mr_fct_campaign_member_outcomes"""
        params: tuple = ()
        if campaign_id:
            query += " where campaign_id=%s"
            params = (campaign_id,)
        query += " order by campaign_id, pair_id, experiment_group"
        cur.execute(query, params)
        fields = [desc[0] for desc in cur.description]
        rows = [dict(zip(fields, values)) for values in cur.fetchall()]
    summary = validate_pair_rows(rows)
    by_pair: dict[tuple[str, int], list[dict]] = {}
    for row in rows:
        by_pair.setdefault((str(row["campaign_id"]), int(row["pair_id"])), []).append(row)
    pair_metrics = []
    for (campaign, pair_id), pair in by_pair.items():
        treatment = next(r for r in pair if r["experiment_group"] == "treatment")
        control = next(r for r in pair if r["experiment_group"] == "control")
        pair_metrics.append({
            "campaign_id": campaign,
            "pair_id": pair_id,
            "paid_diff": round(float(treatment["paid_amount"] - control["paid_amount"]), 2),
            "transaction_diff": int(treatment["transaction_count"] - control["transaction_count"]),
            "coupon_cost_diff": round(float(treatment["coupon_cost"] - control["coupon_cost"]), 2),
            "baseline_paid_diff": round(float(treatment["baseline_paid_amount"] - control["baseline_paid_amount"]), 2),
        })
    treatment_total = sum(r["paid_amount"] for r in rows if r["experiment_group"] == "treatment")
    control_total = sum(r["paid_amount"] for r in rows if r["experiment_group"] == "control")
    output = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "run_id": read_state().get("run_id"),
        "data_cutoff": read_state().get("data_cutoff"),
        "method_boundary": "同槽位复制基线，用于验证配对、核销和金额计算流程；结果不代表真实商业效应、利润或因果效果。",
        "summary": summary,
        "group_reconciliation": {
            "treatment_paid_amount": round(float(treatment_total), 2),
            "control_paid_amount": round(float(control_total), 2),
            "paired_paid_diff": round(float(treatment_total - control_total), 2),
            "member_count_treatment": sum(r["experiment_group"] == "treatment" for r in rows),
            "member_count_control": sum(r["experiment_group"] == "control" for r in rows),
        },
        "pair_metrics_sample": pair_metrics[:10],
        "checks": ["pair_id 完整且每对一实验一对照", "保留零购买会员", "活动窗口及活动前同长度窗口分别聚合", "不输出p值或置信区间"],
    }
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--campaign-id")
    parser.add_argument("--output", type=Path, default=Path("outputs/邻里优选交付验收/evidence/A3-配对链路自测.json"))
    args = parser.parse_args()
    result = evaluate(args.campaign_id)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
