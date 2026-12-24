"""会员零售流水线的单一运行状态与交付门禁。

状态文件只由流水线写入，日报/名单只读。它不保存连接字符串、Webhook 或凭据。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STATE_FILE = ROOT / "logs" / "member_retail_run_state.json"
PBIP = ROOT / "outputs/powerbi/邻里优选经营看板.pbip"
SM_DIR = ROOT / "outputs/powerbi/邻里优选经营看板.SemanticModel/definition"
RP_DIR = ROOT / "outputs/powerbi/邻里优选经营看板.Report/definition"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def definition_hash(root: Path) -> str:
    digest = hashlib.sha256()
    files = []
    for path in root.rglob("*"):
        if not path.is_file() or ".pbi" in path.parts or path.suffix.lower() in {".lock", ".tmp", ".bak"}:
            continue
        files.append(path)
    for path in sorted(files, key=lambda p: p.relative_to(root).as_posix()):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def read_state() -> dict[str, Any]:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {}


def write_state(state: dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    # 同目录临时文件 + replace，避免消费者读到半个 JSON。
    fd, temp_name = tempfile.mkstemp(prefix="member_retail_run_state.", suffix=".tmp", dir=STATE_FILE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(state, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temp_name, STATE_FILE)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def start_run(run_id: str | None = None) -> dict[str, Any]:
    state = {
        "run_id": run_id or uuid.uuid4().hex,
        "started_at": now_iso(),
        "status": "running",
        "data_cutoff": None,
        "data_fingerprint": None,
        "quality": {"passed": 0, "total": 0, "status": "pending"},
        "dbt_tests": "pending",
        "refresh": {"outcome": "pending"},
        "formal_pbip": str(PBIP),
        "definition_hash": {
            "semantic_model": definition_hash(SM_DIR) if SM_DIR.exists() else None,
            "report": definition_hash(RP_DIR) if RP_DIR.exists() else None,
        },
        "updated_at": now_iso(),
    }
    write_state(state)
    return state


def update_state(run_id: str, **updates: Any) -> dict[str, Any]:
    state = read_state()
    if not state or state.get("run_id") != run_id:
        raise RuntimeError("运行状态缺失或 run_id 不匹配，拒绝复用旧成功状态")
    state.update(updates)
    state["updated_at"] = now_iso()
    write_state(state)
    return state


def delivery_status(state: dict[str, Any], expected_run_id: str, expected_cutoff: str) -> str:
    """返回 blocked/degraded/healthy，缺字段绝不能推断为健康。"""
    if not state or state.get("run_id") != expected_run_id:
        return "blocked"
    if expected_cutoff and state.get("data_cutoff") != expected_cutoff:
        return "blocked"
    quality = state.get("quality") or {}
    if quality.get("status") != "passed" or quality.get("passed") != quality.get("total") or not quality.get("total"):
        return "blocked"
    if state.get("dbt_tests") != "passed":
        return "blocked"
    refresh = state.get("refresh") or {}
    outcome = refresh.get("outcome")
    if outcome == "failed":
        return "blocked"
    if outcome != "refreshed":
        return "degraded"
    if refresh.get("run_id") != expected_run_id or refresh.get("data_cutoff") != expected_cutoff:
        return "degraded"
    return "healthy"


def assert_output_allowed(expected_run_id: str | None = None, expected_cutoff: str | None = None) -> str:
    state = read_state()
    run_id = expected_run_id or state.get("run_id", "")
    cutoff = expected_cutoff or state.get("data_cutoff", "")
    status = delivery_status(state, run_id, cutoff)
    if status == "blocked":
        raise RuntimeError("本次流水线状态为 blocked，禁止生成/覆盖有效经营产物")
    return status


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    start = sub.add_parser("start")
    start.add_argument("--run-id")
    update = sub.add_parser("update")
    update.add_argument("--run-id", required=True)
    update.add_argument("--data-cutoff")
    update.add_argument("--dbt-tests", choices=["pending", "passed", "failed"])
    update.add_argument("--status")
    args = parser.parse_args()
    if args.command == "start":
        state = start_run(args.run_id)
    else:
        updates = {}
        if args.data_cutoff is not None:
            updates["data_cutoff"] = args.data_cutoff
        if args.dbt_tests is not None:
            updates["dbt_tests"] = args.dbt_tests
        if args.status is not None:
            updates["status"] = args.status
        state = update_state(args.run_id, **updates)
    print(json.dumps(state, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
