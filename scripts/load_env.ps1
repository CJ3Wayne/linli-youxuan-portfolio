<#
.SYNOPSIS
    Load the repository .env into the process environment.

.DESCRIPTION
    dbt reads credentials from the process environment (dbt/profiles.yml uses
    env_var), while the Python helpers read .env directly. Dot-sourcing this
    script puts both on the same source of truth.

    Values already present in the environment win, so a scheduled task or CI
    job can override a single key without editing .env. Nothing is ever printed
    except the count of variables loaded. Keys listed in $NeverFromEnvFile below
    are deliberately skipped, so outbound-send switches stay export-only.

    Usage:  . (Join-Path $PSScriptRoot "load_env.ps1")
#>
param(
    [string]$EnvFile = (Join-Path $PSScriptRoot "..\.env")
)

# Keys that must never come from the file. FEISHU_WEBHOOK is the one switch that
# lets a run post to a real group, and the daily report reads it from the process
# environment only; importing it here would silently re-enable push for every
# -PushFeishu run. Export it in the shell (or the task action) when that is wanted.
$NeverFromEnvFile = @("FEISHU_WEBHOOK")

$resolved = Resolve-Path -LiteralPath $EnvFile -ErrorAction SilentlyContinue
$loaded = 0

if (-not $resolved) {
    Write-Warning "[env] $EnvFile not found; using the current process environment only"
} else {
    foreach ($line in Get-Content -LiteralPath $resolved.Path -Encoding UTF8) {
        $text = $line.Trim()
        if (-not $text -or $text.StartsWith("#")) { continue }
        $index = $text.IndexOf("=")
        if ($index -lt 1) { continue }
        $name = $text.Substring(0, $index).Trim()
        $value = $text.Substring($index + 1).Trim().Trim('"', "'")
        if (-not $name -or -not $value) { continue }
        if ($NeverFromEnvFile -contains $name) { continue }
        if (Test-Path -LiteralPath "Env:$name") { continue }
        Set-Item -Path "Env:$name" -Value $value
        $loaded += 1
    }
    Write-Host "[env] loaded $loaded variable(s) from $([System.IO.Path]::GetFileName($resolved.Path))"
}

# dbt does not raise on a missing env_var in profiles.yml -- it renders an empty
# password and the failure surfaces later as "password authentication failed".
# Fail here instead, where the message says what to do.
if (-not $env:POSTGRES_PASSWORD) {
    throw "[env] POSTGRES_PASSWORD is not set. Copy .env.example to .env, or export the variable before running dbt."
}
