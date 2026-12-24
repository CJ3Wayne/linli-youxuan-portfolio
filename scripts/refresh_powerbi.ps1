# Refresh the Power BI Desktop local model so the import-mode report shows
# the latest data after the daily pipeline has run.
#
# The real work lives in refresh_powerbi.py. Tabular Editor is a GUI-subsystem
# exe that writes to the inherited console handle, so this must be launched
# from a process that owns a console and propagates the exit code. PowerShell
# handles that fine here -- and run_member_retail_pipeline.ps1 wraps everything
# in Start-Transcript, so the [refresh] lines land in the pipeline log.
#
# Prerequisite: the target PBIP must be open in Power BI Desktop (default
# 邻里优选经营看板.pbip).
# If Desktop is not running, refresh_powerbi.py exits 3: the model is stale and
# the caller must say so instead of reporting a clean run.

param(
    [string]$Python = "",
    [string]$ReportName = "",
    [string]$RunId = "",
    [string]$DataCutoff = ""
)

$ErrorActionPreference = "Stop"

$ProjectDir = Resolve-Path (Join-Path $PSScriptRoot "..")
$Worker = Join-Path $PSScriptRoot "refresh_powerbi.py"

if (-not $Python) {
    $venvPython = Join-Path $ProjectDir ".venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $venvPython) {
        $Python = $venvPython
    } else {
        $Python = "python"
    }
}

if (-not (Test-Path -LiteralPath $Worker)) {
    Write-Host "[refresh] SKIP: worker script not found at $Worker"
    exit 0
}

# Remember how much of the worker log existed before the run, so afterwards we
# can echo exactly the lines this run produced.
$LogFile = Join-Path $ProjectDir "logs\refresh_powerbi.log"
$before = 0
if (Test-Path -LiteralPath $LogFile) {
    $before = @(Get-Content -LiteralPath $LogFile -Encoding UTF8).Count
}

if ($ReportName) {
    $workerArgs = @($Worker, "--report-name", $ReportName)
} else {
    $workerArgs = @($Worker)
}
if ($RunId) { $workerArgs += @("--run-id", $RunId) }
if ($DataCutoff) { $workerArgs += @("--data-cutoff", $DataCutoff) }
& $Python @workerArgs
$code = $LASTEXITCODE

# Start-Transcript does not reliably capture a grandchild process's stdout, so
# replay the new log lines through Write-Host to make sure the pipeline log
# carries the refresh outcome.
if (Test-Path -LiteralPath $LogFile) {
    $lines = @(Get-Content -LiteralPath $LogFile -Encoding UTF8)
    if ($lines.Count -gt $before) {
        $lines[$before..($lines.Count - 1)] | ForEach-Object { Write-Host $_ }
    }
}

exit $code
