param(
    # Must match the task actually installed on this host. A second default
    # here used to create a duplicate schedule alongside DataPipeline-Daily-Report.
    [string]$TaskName = "DataPipeline-Daily-Report",
    [string]$At = "09:00",
    [switch]$PushFeishu
)

$ScriptName = "run_member_retail_pipeline.ps1"
$ScriptPath = Join-Path $PSScriptRoot $ScriptName
$PipelineArgs = "-NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`""
if ($PushFeishu) { $PipelineArgs += " -PushFeishu" }
$Action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument $PipelineArgs
$Trigger = New-ScheduledTaskTrigger -Daily -At $At
$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Run the 邻里优选中文会员零售每日管道。" `
    -Force | Out-Null

Write-Host "[task] registered: $TaskName at $At"

# --- Post-registration audit -------------------------------------------------
# Registration alone proved nothing: the 2026-09-19 run ended in 0xC000013A
# (Ctrl+C) and the pipeline still looked healthy from the outside. Surface the
# three facts an operator actually needs before calling the job "automated".

$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if (-not $task) {
    Write-Error "[task] registration reported success but $TaskName is missing"
    exit 1
}

$task | Select-Object TaskName, State | Format-List | Out-String | Write-Host

# An interactive-only principal only fires while someone is logged in, so a
# rebooted or locked-down machine silently produces no daily data.
if ($task.Principal.LogonType -ne "Password" -and $task.Principal.LogonType -ne "S4U") {
    Write-Warning ("[task] LogonType=" + $task.Principal.LogonType +
        " - the job only runs while that user is signed in. For true unattended runs it must be re-registered with stored credentials.")
}

# Any other task pointing at the same pipeline means two schedules, and the
# second one is what makes row counts drift.
$duplicates = Get-ScheduledTask | Where-Object {
    $_.TaskName -ne $TaskName -and
    ($_.Actions | Where-Object { $_.Arguments -like "*$ScriptName*" })
}
foreach ($dup in $duplicates) {
    Write-Warning ("[task] duplicate schedule found: " + $dup.TaskName +
        " also runs $ScriptName - unregister one of them.")
}

$info = $task | Get-ScheduledTaskInfo
$lastResult = "0x{0:X8}" -f $info.LastTaskResult
Write-Host ("[task] last run: " + $info.LastRunTime + " result " + $lastResult +
    " | next run: " + $info.NextRunTime + " | missed: " + $info.NumberOfMissedRuns)
if ($info.LastTaskResult -ne 0) {
    Write-Warning ("[task] last run did not succeed (" + $lastResult +
        "). 0xC000013A means it was interrupted; check logs/member_retail_pipeline_*.log")
}

exit 0
