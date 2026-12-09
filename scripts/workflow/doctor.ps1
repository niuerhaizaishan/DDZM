[CmdletBinding()]
param([string]$LocalConfigPath = 'D:\Deepseek\DDZM-automation\project.local.json')
$arguments = @('-X', 'utf8', (Join-Path $PSScriptRoot 'workflow_status.py'), 'doctor', '--local-config', $LocalConfigPath)
& python @arguments
exit $LASTEXITCODE
