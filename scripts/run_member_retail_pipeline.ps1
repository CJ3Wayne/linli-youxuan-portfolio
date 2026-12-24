# Daily pipeline for the Chinese member-retail scenario ("邻里优选").
#
# Chain: Docker guard -> synthetic data -> dbt run -> blocking quality gate
#        (writes alerts) -> dbt test -> Power BI refresh -> recall list -> report
#
# Notes
# -----
# * RunDate empty means "continue the business calendar": the generator picks up
#   the day after the latest transaction date.
#   That is what makes an unattended 09:00 run advance on its own.
# * The quality gate is BLOCKING: if the
#   accounting invariants fail, the recall list and report are not produced.
# * Script text is English on purpose: PowerShell 5.1 reads .ps1 as ANSI unless
#   the file carries a UTF-8 BOM, and Chinese here would break parsing.

param(
    [string]$RunDate = "",
    [int]$Seed = 20260914,
    [switch]$PushFeishu,
    [string]$RunId = ""
)

$ErrorActionPreference = "Stop"

# Credentials come from the repository .env: dbt/profiles.yml resolves
# POSTGRES_* through env_var, so the variables must exist in this process
# before any step runs. Existing environment values are kept, which lets a
# scheduled task override a single key without editing the file.
. (Join-Path $PSScriptRoot "load_env.ps1")

# Guard: repair/start the Docker engine and the business DB before anything
# else, so unattended runs survive a reboot where Docker Desktop is not running.
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "ensure_docker.ps1")
if ($LASTEXITCODE -ne 0) {
    throw "Docker readiness check failed with exit code $LASTEXITCODE"
}

$ProjectDir = Resolve-Path (Join-Path $PSScriptRoot "..")
$Python = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$Dbt = Join-Path $ProjectDir ".venv\Scripts\dbt.exe"
$LogDir = Join-Path $ProjectDir "logs"
$LogFile = Join-Path $LogDir ("member_retail_pipeline_" + (Get-Date -Format "yyyyMMdd_HHmmss") + ".log")
$StateWorker = Join-Path $PSScriptRoot "member_retail_run_state.py"
$LockPath = Join-Path $LogDir "member_retail_pipeline.lock"

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Python virtual environment not found: $Python"
}
if (-not (Test-Path -LiteralPath $Dbt)) {
    throw "dbt executable not found: $Dbt"
}

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
Start-Transcript -Path $LogFile -Force | Out-Null
$lock = $null
$RunSucceeded = $false

try {
    try {
        $lock = [System.IO.File]::Open($LockPath, [System.IO.FileMode]::OpenOrCreate, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
    } catch {
        throw "已有另一实例运行，拒绝并行执行：$LockPath"
    }
    Set-Location $ProjectDir
    if (-not $RunId) { $RunId = [guid]::NewGuid().ToString("N") }
    & $Python $StateWorker start --run-id $RunId | Out-Host

    $genArgs = @((Join-Path $PSScriptRoot "generate_member_retail_data.py"), "--mode", "daily", "--seed", $Seed)
    if ($RunDate) { $genArgs += @("--run-date", $RunDate) }
    & $Python @genArgs
    $genCode = $LASTEXITCODE
    if ($genCode -notin 0, 2) {
        throw "Member-retail data generation failed with exit code $genCode"
    }

    # Models first, assertions last, with the alert-writing gate in between.
    # dbt build used to run models and tests together, so the alert-currency
    # assertion always saw an alert layer one business day behind and failed
    # every rebuild day. It also let a monitoring test SKIP the whole mart
    # layer, because a failing test node is a DAG parent of downstream models.
    & $Dbt run --select tag:member_retail --project-dir (Join-Path $ProjectDir "dbt") --profiles-dir (Join-Path $ProjectDir "dbt")
    if ($LASTEXITCODE -ne 0) {
        throw "dbt run failed with exit code $LASTEXITCODE"
    }

    # Blocking quality gate: accounting invariants must hold before any
    # downstream artifact (recall list, report) is produced.
    $qualityArgs = @((Join-Path $PSScriptRoot "run_member_retail_data_quality.py"))
    if ($RunDate) { $qualityArgs += @("--run-date", $RunDate) }
    $qualityArgs += @("--run-id", $RunId)
    & $Python @qualityArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Data quality gate failed with exit code $LASTEXITCODE"
    }

    & $Dbt test --select tag:member_retail --project-dir (Join-Path $ProjectDir "dbt") --profiles-dir (Join-Path $ProjectDir "dbt")
    if ($LASTEXITCODE -ne 0) {
        & $Python $StateWorker update --run-id $RunId --dbt-tests failed --status blocked | Out-Host
        throw "dbt test failed with exit code $LASTEXITCODE"
    }
    & $Python $StateWorker update --run-id $RunId --dbt-tests passed --status dbt_passed | Out-Host

    # Refresh the Power BI Desktop model: the report is import mode, so the
    # cached copy is stale until someone refreshes it. Exit 3 means Desktop was
    # not running -- do not block the run, but this is NOT a success: the
    # dashboard keeps serving the previous cache. The marker file
    # logs/refresh_state.json lets the daily report state that explicitly
    # instead of the pipeline silently claiming it completed.
    & (Join-Path $PSScriptRoot "refresh_powerbi.ps1") -ReportName "邻里优选经营看板" -RunId $RunId -DataCutoff $RunDate
    $refreshCode = $LASTEXITCODE
    if ($refreshCode -eq 3) {
        Write-Warning "[member-retail-pipeline] Power BI 模型未刷新（Desktop 未运行），看板仍停留在上一次缓存。日报将标注此状态。"
    } elseif ($refreshCode -ne 0) {
        throw "Power BI refresh failed with exit code $refreshCode"
    }

    & $Python (Join-Path $PSScriptRoot "export_member_retail_recall_list.py") --run-id $RunId
    if ($LASTEXITCODE -ne 0) {
        throw "Recall list export failed with exit code $LASTEXITCODE"
    }

    $reportArgs = @((Join-Path $PSScriptRoot "member_retail_daily_report.py"), "--run-id", $RunId)
    if ($PushFeishu) { $reportArgs += "--push" }
    & $Python @reportArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Daily report failed with exit code $LASTEXITCODE"
    }

    $finalStatus = if ($refreshCode -eq 0) { "healthy" } else { "degraded" }
    & $Python $StateWorker update --run-id $RunId --status $finalStatus | Out-Host

    Write-Host "[member-retail-pipeline] completed"
    $RunSucceeded = $true
} catch {
    if ($RunId) {
        try { & $Python $StateWorker update --run-id $RunId --status blocked | Out-Host } catch { Write-Warning "无法更新失败状态：$_" }
    }
    throw
}
finally {
    if ($lock) { $lock.Dispose() }
    Stop-Transcript | Out-Null
}
