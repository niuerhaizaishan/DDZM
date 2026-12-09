[CmdletBinding()]
param(
    [string]$TaskId,
    [string[]]$Modules,
    [switch]$Full,
    [switch]$AllowSkipPostgres,
    [string]$LocalConfigPath = 'D:\Deepseek\DDZM-automation\project.local.json'
)
$ErrorActionPreference = 'Stop'
$arguments = @('-X', 'utf8', (Join-Path $PSScriptRoot 'verify.py'), '--local-config', $LocalConfigPath)
if ($TaskId) { $arguments += @('--task-id', $TaskId) }
if ($Full) { $arguments += '--full' }
if ($Modules) { $arguments += @('--modules') + $Modules }
if ($AllowSkipPostgres) { $arguments += '--allow-skip-postgres' }
& python @arguments
exit $LASTEXITCODE
