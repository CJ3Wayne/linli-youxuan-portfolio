"""安全刷新正式 Power BI Desktop 模型并记录可追溯状态。"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from member_retail_run_state import definition_hash, read_state, update_state

PROJECT_DIR = Path(__file__).resolve().parent.parent
TABULAR_EDITOR = PROJECT_DIR / "tools" / "tabular-editor" / "TabularEditor.exe"
CSX_SCRIPT = PROJECT_DIR / "scripts" / "refresh_model.csx"
FORMAL_PBIP = (PROJECT_DIR / "outputs/powerbi/邻里优选经营看板.pbip").resolve()
DEFAULT_REPORT_NAME = "邻里优选经营看板"
LOG_FILE = PROJECT_DIR / "logs" / "refresh_powerbi.log"
STATE_FILE = PROJECT_DIR / "logs" / "refresh_state.json"
EXIT_REFRESHED, EXIT_FAILED, EXIT_SKIPPED = 0, 1, 3
_lines: list[str] = []


def log(message: str) -> None:
    print(message)
    _lines.append(message)


def flush_log() -> None:
    if not _lines:
        return
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M:%S} =====\n")
            f.write("\n".join(_lines) + "\n")
    except OSError as exc:
        print(f"[refresh] WARN: 无法写入日志文件 {LOG_FILE}: {exc}")


def _write_refresh_state(report_name: str, outcome: str, detail: str = "", *, run_id: str | None = None, data_cutoff: str | None = None) -> None:
    previous = {}
    try:
        previous = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        pass
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    state = {
        "model": report_name,
        "formal_pbip": str(FORMAL_PBIP),
        "outcome": outcome,
        "detail": detail,
        "run_id": run_id,
        "data_cutoff": data_cutoff,
        "last_attempt_at": now,
        "last_success_at": previous.get("last_success_at"),
    }
    if outcome == "refreshed":
        state["last_success_at"] = now
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if run_id:
        try:
            unified = {
                "outcome": outcome,
                "detail": detail,
                "run_id": run_id,
                "data_cutoff": data_cutoff,
                "formal_pbip": str(FORMAL_PBIP),
                "definition_hash": {
                    "semantic_model": definition_hash(PROJECT_DIR / "outputs/powerbi/邻里优选经营看板.SemanticModel/definition"),
                    "report": definition_hash(PROJECT_DIR / "outputs/powerbi/邻里优选经营看板.Report/definition"),
                },
                "updated_at": now,
            }
            update_state(run_id, refresh=unified, status="refresh_completed" if outcome == "refreshed" else "degraded")
        except (RuntimeError, OSError) as exc:
            log(f"[refresh] WARN: 无法更新统一运行状态：{exc}")


def _desktop_instances() -> list[dict]:
    try:
        proc = subprocess.run(["pbir", "desktop", "list", "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        if proc.returncode != 0:
            return []
        payload = json.loads(proc.stdout)
        return payload.get("instances", [])
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return []


def _target_instance(report_name: str) -> tuple[dict | None, str | None]:
    instances = _desktop_instances()
    formal = str(FORMAL_PBIP).replace("/", "\\").lower()
    exact = [x for x in instances if str(x.get("currentFilePath", "")).replace("/", "\\").lower() == formal]
    if len(exact) != 1:
        return None, f"正式 PBIP 未匹配到唯一 Desktop 实例（匹配数={len(exact)}；路径={FORMAL_PBIP}）"
    same_name = [x for x in instances if any(str(x.get("currentFilePath", "")).lower().endswith(s) for s in (".pbip", ".pbix"))]
    same_name = [x for x in same_name if report_name in Path(str(x.get("currentFilePath", ""))).stem]
    if len(same_name) > 1:
        return None, "存在多个同名 Power BI 工程，无法安全确定 -L 目标；请关闭旧副本"
    return exact[0], None


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="刷新正式 Power BI Desktop 本地模型")
    parser.add_argument("--report-name", default=DEFAULT_REPORT_NAME)
    parser.add_argument("--run-id")
    parser.add_argument("--data-cutoff")
    return parser.parse_args(argv)


def main(report_name: str, run_id: str | None = None, data_cutoff: str | None = None) -> int:
    if not data_cutoff and run_id:
        data_cutoff = read_state().get("data_cutoff")
    if not TABULAR_EDITOR.exists():
        detail = f"未找到 Tabular Editor: {TABULAR_EDITOR}"
        log(f"[refresh] SKIP: {detail}")
        _write_refresh_state(report_name, "skipped", detail, run_id=run_id, data_cutoff=data_cutoff)
        return EXIT_SKIPPED
    target, error = _target_instance(report_name)
    if error:
        log(f"[refresh] SKIP: {error}")
        _write_refresh_state(report_name, "skipped", error, run_id=run_id, data_cutoff=data_cutoff)
        return EXIT_SKIPPED
    log(f"[refresh] 已锁定正式实例 pid={target.get('pid')} path={target.get('currentFilePath')}")
    cmd = [str(TABULAR_EDITOR), "-L", report_name, "-S", str(CSX_SCRIPT)]
    try:
        proc = subprocess.run(cmd, cwd=str(PROJECT_DIR), capture_output=True, timeout=300)
    except subprocess.TimeoutExpired:
        detail = "Tabular Editor 刷新超过300秒，状态未知"
        log(f"[refresh] FAILED: {detail}")
        _write_refresh_state(report_name, "failed", detail, run_id=run_id, data_cutoff=data_cutoff)
        return EXIT_FAILED
    stdout = proc.stdout.decode("gbk", errors="replace")
    stderr = proc.stderr.decode("gbk", errors="replace")
    for stream in (stdout, stderr):
        for line in stream.splitlines():
            if line.strip():
                log("[refresh] " + line.strip())
    combined = stdout + stderr
    if proc.returncode != 0:
        detail = f"TabularEditor 退出码 {proc.returncode}"
        log(f"[refresh] FAILED: {detail}")
        _write_refresh_state(report_name, "failed", detail, run_id=run_id, data_cutoff=data_cutoff)
        return EXIT_FAILED
    if "刷新完成" not in combined:
        detail = "退出码0但缺少刷新完成标记，模型状态未知"
        log(f"[refresh] FAILED: {detail}")
        _write_refresh_state(report_name, "failed", detail, run_id=run_id, data_cutoff=data_cutoff)
        return EXIT_FAILED
    log("[refresh] Power BI 模型刷新完成")
    _write_refresh_state(report_name, "refreshed", run_id=run_id, data_cutoff=data_cutoff)
    return EXIT_REFRESHED


if __name__ == "__main__":
    args = parse_args()
    try:
        code = main(args.report_name, args.run_id, args.data_cutoff)
    except Exception as exc:  # noqa: BLE001
        log(f"[refresh] FAILED: 未预期异常 {type(exc).__name__}: {exc}")
        if args.run_id:
            try:
                _write_refresh_state(args.report_name, "failed", f"{type(exc).__name__}: {exc}", run_id=args.run_id, data_cutoff=args.data_cutoff)
            except Exception:
                pass
        code = EXIT_FAILED
    flush_log()
    sys.exit(code)
