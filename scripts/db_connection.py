"""数据库连接串的唯一来源。

口令不再写进脚本：仓库根目录的 `.env` 已被 `.gitignore` 忽略，交付时只需要给
`.env.example`。取值顺序为 `DATAPIPELINE_DB_DSN` → 由 `POSTGRES_*`/`BUSINESS_DB_PORT`
拼装 → 报错并指出缺哪一项。`os.environ` 优先于文件，方便计划任务和 CI 覆盖。

主机默认 `127.0.0.1` 而不是 `localhost`：本机 Docker Desktop 只在 IPv4 上发布 5432，
解析到 `::1` 的连接会一直等到超时（2026-09-19 实测，dbt 就是死在这里）。
"""
import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def _read_env_file():
    if not ENV_FILE.exists():
        return {}
    values = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


_FILE_ENV = _read_env_file()


def env(key, default=""):
    return (os.getenv(key) or _FILE_ENV.get(key) or default).strip()


def dsn():
    explicit = env("DATAPIPELINE_DB_DSN")
    if explicit:
        return explicit
    user = env("POSTGRES_USER")
    password = env("POSTGRES_PASSWORD")
    database = env("POSTGRES_DB")
    missing = [key for key, value in (("POSTGRES_USER", user),
                                      ("POSTGRES_PASSWORD", password),
                                      ("POSTGRES_DB", database)) if not value]
    if missing:
        raise SystemExit(
            f"缺少数据库连接配置：{'、'.join(missing)}。"
            f"请设置同名环境变量，或按 {ENV_FILE.name}.example 在仓库根目录补 {ENV_FILE.name}"
        )
    return (f"host={env('POSTGRES_HOST', '127.0.0.1')} port={env('BUSINESS_DB_PORT', '5432')} "
            f"dbname={database} user={user} password={password}")
