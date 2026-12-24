"""导出中文会员零售召回名单；只接受当前流水线有效状态。"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import psycopg2

try:
    from db_connection import dsn
    from member_retail_run_state import assert_output_allowed, read_state
except ModuleNotFoundError:  # pragma: no cover
    from scripts.db_connection import dsn
    from scripts.member_retail_run_state import assert_output_allowed, read_state

DSN = dsn()
OUT = Path(__file__).resolve().parent.parent / "outputs" / "邻里优选交付验收" / "evidence"


def export(run_id: str | None = None, cutoff: str | None = None) -> int:
    state = read_state()
    status = assert_output_allowed(run_id, cutoff)
    expected_cutoff = cutoff or state.get("data_cutoff")
    with psycopg2.connect(DSN) as conn, conn.cursor() as cur:
        cur.execute(
            "select member_id, churn_risk_level, segment_name, last_transaction_date, "
            "paid_amount, paid_amount_90d, recall_priority, action_suggestion "
            "from analytics.mr_fct_recall_list order by recall_priority, paid_amount desc, member_id"
        )
        rows = cur.fetchall()
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "会员召回名单.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["会员ID", "流失风险", "会员分层", "最近交易日", "历史实付金额", "近90天实付金额", "召回优先级", "行动建议"])
        writer.writerows(rows)
    print(f"已导出{len(rows)}名待召回会员（截止{expected_cutoff}，状态{status}）")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id")
    parser.add_argument("--cutoff")
    args = parser.parse_args()
    return export(args.run_id, args.cutoff)


if __name__ == "__main__":
    raise SystemExit(main())
