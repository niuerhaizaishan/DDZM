[CmdletBinding()]
param([string]$TaskId, [string]$LocalConfigPath = 'D:\Deepseek\DDZM-automation\project.local.json')
$arguments = @('-X', 'utf8', (Join-Path $PSScriptRoot 'workflow_status.py'), 'resume', '--local-config', $LocalConfigPath)
if ($TaskId) { $arguments += @('--task-id', $TaskId) }
& python @arguments
exit $LASTEXITCODE
