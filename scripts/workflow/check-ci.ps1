[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TaskId,

    [string]$LocalConfigPath = 'D:\Deepseek\DDZM-automation\project.local.json'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'common.ps1')

$cfg = Read-ProjectConfig -LocalConfigPath $LocalConfigPath
$paths = Get-TaskPaths -TaskId $TaskId -Config $cfg
$state = Read-JsonFile -Path $paths.StateJson

if (-not $state.pr_number) {
    throw "No PR number recorded in state.json for task '$TaskId'."
}

$prJson = & gh pr view $state.pr_number --repo $cfg.git.upstream_repo --json number,url,state,mergedAt,headRefOid,statusCheckRollup 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "gh pr view failed: $prJson"
}
$pr = ($prJson -join "`n") | ConvertFrom-Json

$shaMatch = ($pr.headRefOid -eq $state.head_sha)
$checks = @($pr.statusCheckRollup)
function Get-CheckValue($Check, [string]$Name) {
    if ($Check.PSObject.Properties[$Name]) { return $Check.$Name }
    return $null
}

$ciStatus = 'not_configured'
if ($checks.Count -gt 0) {
    $pending = @($checks | Where-Object { (Get-CheckValue $_ 'status') -ne 'COMPLETED' -and (Get-CheckValue $_ 'state') -notin @('SUCCESS', 'FAILURE', 'ERROR') })
    $failed = @($checks | Where-Object { (Get-CheckValue $_ 'conclusion') -in @('FAILURE', 'TIMED_OUT', 'CANCELLED', 'ACTION_REQUIRED', 'STALE', 'STARTUP_FAILURE') -or (Get-CheckValue $_ 'state') -in @('FAILURE', 'ERROR') })
    if ($failed.Count -gt 0) {
        $ciStatus = 'failed'
    } elseif ($pending.Count -gt 0) {
        $ciStatus = 'running'
    } else {
        $ciStatus = 'passed'
    }
}

$nextState = $state.status
if (-not $shaMatch) {
    $nextState = 'stale_pr_head'
} elseif ($pr.state -eq 'CLOSED') {
    $nextState = 'closed'
} elseif ($pr.state -eq 'MERGED') {
    $nextState = 'merged'
} elseif ($ciStatus -eq 'running') {
    $nextState = 'ci_running'
} elseif ($ciStatus -in @('passed', 'not_configured')) {
    $nextState = 'awaiting_upstream'
} elseif ($ciStatus -eq 'failed') {
    $nextState = 'failed'
}

Update-TaskState -StatePath $paths.StateJson -Patch @{
    status = $nextState
} | Out-Null

[PSCustomObject]@{
    timestamp         = Get-NowIso
    task_id           = $TaskId
    pr_number         = $pr.number
    pr_url            = $pr.url
    pr_state          = $pr.state
    expected_head_sha = $state.head_sha
    pr_head_sha       = $pr.headRefOid
    head_sha_matched  = $shaMatch
    ci_status         = $ciStatus
    checks_count      = $checks.Count
    workflow_state    = $nextState
} | ConvertTo-Json -Depth 6
