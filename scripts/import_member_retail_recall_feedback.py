"""导入召回回执，默认整批校验后再事务提交。

CSV 中文列：动作ID、会员ID、快照日期、分配日期、负责人、联系时间、状态、结果、备注。
动作ID 是幂等键；重复导入同一动作只更新回执字段，不改分配日期。
"""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import date, datetime
from pathlib import Path

import psycopg2

try:
    from db_connection import dsn
except ModuleNotFoundError:  # pragma: no cover
    from scripts.db_connection import dsn

STATUS = {"待联系", "已联系", "观察中", "已完成", "已取消"}
RESULT = {"已购", "未购", "拒绝", "无回应", "无效联系方式"}
REQUIRED = ("动作ID", "会员ID", "快照日期", "分配日期", "负责人", "状态")
OPTIONAL = ("联系时间", "结果", "备注")


def parse_date(value: str, label: str) -> date:
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(f"{label}必须为YYYY-MM-DD：{value!r}") from exc


def parse_datetime(value: str) -> datetime | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"联系时间必须为ISO日期时间：{value!r}") from exc


def read_rows(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        missing = [name for name in REQUIRED if name not in fields]
        if missing:
            raise ValueError(f"缺少列：{'、'.join(missing)}")
        rows: list[dict] = []
        seen: dict[str, dict] = {}
        for line_no, raw in enumerate(reader, start=2):
            try:
                action_id = (raw.get("动作ID") or "").strip()
                member_id = (raw.get("会员ID") or "").strip()
                owner = (raw.get("负责人") or "").strip()
                status = (raw.get("状态") or "").strip()
                if not action_id or not member_id or not owner:
                    raise ValueError("动作ID、会员ID、负责人不能为空")
                if status not in STATUS:
                    raise ValueError(f"状态不合法：{status}")
                result = (raw.get("结果") or "").strip() or None
                if result and result not in RESULT:
                    raise ValueError(f"结果不合法：{result}")
                snapshot_date = parse_date(raw["快照日期"], "快照日期")
                assigned_date = parse_date(raw["分配日期"], "分配日期")
                contacted_at = parse_datetime(raw.get("联系时间"))
                if assigned_date > snapshot_date:
                    raise ValueError("分配日期不能晚于快照日期")
                if contacted_at and contacted_at.date() < assigned_date:
                    raise ValueError("联系时间不能早于分配日期")
                item = {
                    "action_id": action_id,
                    "member_id": member_id,
                    "snapshot_date": snapshot_date,
                    "assigned_date": assigned_date,
                    "owner_name": owner,
                    "contacted_at": contacted_at,
                    "status": status,
                    "result": result,
                    "notes": (raw.get("备注") or "").strip() or None,
                }
                previous = seen.get(action_id)
                if previous and previous != item:
                    raise ValueError(f"动作ID在批次内存在冲突：{action_id}")
                seen[action_id] = item
                rows.append(item)
            except ValueError as exc:
                raise ValueError(f"第{line_no}行：{exc}") from exc
    return list(seen.values())


def validate_members(cur, rows: list[dict]) -> None:
    ids = sorted({row["member_id"] for row in rows})
    if not ids:
        return
    cur.execute("select member_id from analytics.mr_dim_members where member_id = any(%s)", (ids,))
    known = {row[0] for row in cur.fetchall()}
    unknown = sorted(set(ids) - known)
    if unknown:
        raise ValueError(f"会员不存在于在册维度：{'、'.join(unknown)}")


def ensure_table(cur) -> None:
    cur.execute((Path(__file__).parent / "sql" / "member-retail-recall-actions.sql").read_text(encoding="utf-8"))


def main(path: Path, dry_run: bool) -> int:
    rows = read_rows(path)
    with psycopg2.connect(dsn()) as conn, conn.cursor() as cur:
        ensure_table(cur)
        # 表结构迁移可落库；数据行仍在后续事务中一次性提交。
        conn.commit()
        validate_members(cur, rows)
        cur.execute("select action_id, assigned_date from raw_ext.recall_actions where action_id = any(%s)", ([r["action_id"] for r in rows],))
        existing = dict(cur.fetchall())
        if dry_run:
            print(f"dry-run：读取{len(rows)}行，新增{sum(r['action_id'] not in existing for r in rows)}行，更新{sum(r['action_id'] in existing for r in rows)}行；未提交")
            return 0
        for row in rows:
            cur.execute(
                """insert into raw_ext.recall_actions
                   (action_id,member_id,snapshot_date,assigned_date,owner_name,contacted_at,status,result,notes)
                   values(%(action_id)s,%(member_id)s,%(snapshot_date)s,%(assigned_date)s,%(owner_name)s,%(contacted_at)s,%(status)s,%(result)s,%(notes)s)
                   on conflict(action_id) do update set
                     member_id=excluded.member_id, snapshot_date=excluded.snapshot_date,
                     owner_name=excluded.owner_name, contacted_at=excluded.contacted_at,
                     status=excluded.status, result=excluded.result, notes=excluded.notes,
                     updated_at=now()""",
                row,
            )
        conn.commit()
    print(f"已提交召回回执：{len(rows)}行；幂等更新{sum(r['action_id'] in existing for r in rows)}行")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        raise SystemExit(main(args.file, args.dry_run))
    except (OSError, ValueError, psycopg2.Error) as exc:
        print(f"导入失败：{exc}", file=sys.stderr)
        raise SystemExit(1)
