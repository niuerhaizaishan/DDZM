[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TaskId,

    [string]$PrTitle,

    [string]$PrBodyFile,

    [switch]$SkipTestAcceptance,

    [string]$LocalConfigPath = 'D:\Deepseek\DDZM-automation\project.local.json',

    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'common.ps1')

$cfg = Read-ProjectConfig -LocalConfigPath $LocalConfigPath
$paths = Get-TaskPaths -TaskId $TaskId -Config $cfg
$task = Read-JsonFile -Path $paths.TaskJson
$state = Read-JsonFile -Path $paths.StateJson

$wt = $paths.WorktreePath
$rev = Get-GitRevInfo -WorktreePath $wt
if ($rev.dirty_count -gt 0) {
    throw "Refusing to publish PR: worktree has $($rev.dirty_count) uncommitted file(s)."
}

$verification = Read-JsonFile -Path $paths.VerifySummaryJson
$fullChecks = @($verification.results | Where-Object { $_.module -eq 'full' -and $_.exit_code -eq 0 })
if ($verification.status -notin @('passed', 'partial') -or $verification.dirty -or $verification.tree_sha -ne $rev.tree_sha -or $fullChecks.Count -eq 0) {
    throw 'Publish requires completed full verification of the current clean tree. Resolve failures and blocked checks first.'
}

# Verify acceptance matches current code tree
if (-not $SkipTestAcceptance) {
    if (-not (Test-Path -LiteralPath $paths.AcceptanceJson)) {
        throw "acceptance.json not found. Complete test environment acceptance (accept-test.ps1) first."
    }
    $acc = Read-JsonFile -Path $paths.AcceptanceJson
    if (-not $acc.passed) {
        throw "Refusing to publish PR: test acceptance did not pass."
    }
    if ($acc.tree_sha -ne $rev.tree_sha) {
        throw "Refusing to publish PR: current tree_sha ($($rev.tree_sha)) does not match accepted tree_sha ($($acc.tree_sha))."
    }
}

# Verify remote URLs explicitly
$forkUrl = (& git -C $wt remote get-url $cfg.git.fork_remote 2>$null)
$upstreamUrl = (& git -C $wt remote get-url $cfg.git.upstream_remote 2>$null)
if ($forkUrl -notmatch [regex]::Escape($cfg.git.fork_repo)) {
    throw "Fork remote URL mismatch: expected '$($cfg.git.fork_repo)', got '$forkUrl'"
}
if ($upstreamUrl -notmatch [regex]::Escape($cfg.git.upstream_repo)) {
    throw "Upstream remote URL mismatch: expected '$($cfg.git.upstream_repo)', got '$upstreamUrl'"
}

$titleToUse = if (-not [string]::IsNullOrWhiteSpace($PrTitle)) { $PrTitle } else { $task.title }
$bodyPath = if (-not [string]::IsNullOrWhiteSpace($PrBodyFile)) { $PrBodyFile } else { $paths.PrMd }
if (-not (Test-Path -LiteralPath $bodyPath)) {
    throw "PR body file not found: $bodyPath. Generate pr.md from workflow/templates/pr.md first."
}

# Keep skipped checks visible to reviewers in the draft PR.
if ($verification.status -eq 'partial') {
    $counts = $fullChecks[0].counts
    $body = [System.IO.File]::ReadAllText($bodyPath, $script:Utf8NoBom)
    $body += "`n`n## Verification coverage`n`nFull verification completed with partial coverage. Passed: $($counts.passed), failed: $($counts.failures), errors: $($counts.errors), skipped: $($counts.skipped). Skipped checks remain unverified.`n"
    $bodyPath = Join-Path $paths.RunDir 'pr-with-verification.md'
    if (-not $DryRun) { Write-TextUtf8 -Path $bodyPath -Text $body }
}

$forkOwner = ($cfg.git.fork_repo -split '/')[0]
$headSpec = "${forkOwner}:$($task.branch)"

if ($DryRun) {
    [PSCustomObject]@{
        task_id       = $TaskId
        push_remote   = $cfg.git.fork_remote
        push_branch   = $task.branch
        upstream_repo = $cfg.git.upstream_repo
        base_branch   = $task.base_branch
        head_spec     = $headSpec
        head_sha      = $rev.head_sha
        tree_sha      = $rev.tree_sha
        pr_title      = $titleToUse
        pr_body_file  = $bodyPath
    } | ConvertTo-Json -Depth 5
    exit 0
}

Update-TaskState -StatePath $paths.StateJson -Patch @{ status = 'pushing' } | Out-Null

# Push strictly to personal fork (no force-push)
$pushOut = & git -C $wt push $cfg.git.fork_remote "HEAD:refs/heads/$($task.branch)" 2>&1
if ($LASTEXITCODE -ne 0) {
    Update-TaskState -StatePath $paths.StateJson -Patch @{ status = 'failed'; last_error = "git push failed: $pushOut" } | Out-Null
    throw "git push to $($cfg.git.fork_remote) failed: $pushOut"
}

# Idempotently check for existing open PR
$existingJson = & gh pr list --repo $cfg.git.upstream_repo --base $task.base_branch --head $headSpec --state open --json number,url 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "gh pr list failed: $existingJson"
}
$existingList = @(($existingJson -join "`n") | ConvertFrom-Json)

$prNumber = $null
$prUrl = $null

if ($existingList.Count -gt 0) {
    $prNumber = $existingList[0].number
    $prUrl = $existingList[0].url
    $editOut = & gh pr edit $prNumber --repo $cfg.git.upstream_repo --title $titleToUse --body-file $bodyPath 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "gh pr edit failed: $editOut"
    }
} else {
    $createOut = & gh pr create --repo $cfg.git.upstream_repo --base $task.base_branch --head $headSpec --draft --title $titleToUse --body-file $bodyPath 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "gh pr create failed: $createOut"
    }
    $prUrl = ($createOut | Select-Object -Last 1).Trim()
    if ($prUrl -match '/pull/(\d+)$') {
        $prNumber = [int]$Matches[1]
    }
}

Update-TaskState -StatePath $paths.StateJson -Patch @{
    status             = 'pr_open'
    last_success_stage = 'pr_open'
    head_sha           = $rev.head_sha
    tree_sha           = $rev.tree_sha
    pr_number          = $prNumber
    pr_url             = $prUrl
    last_error         = $null
} | Out-Null

[PSCustomObject]@{
    status    = 'pr_open'
    task_id   = $TaskId
    head_sha  = $rev.head_sha
    pr_number = $prNumber
    pr_url    = $prUrl
} | ConvertTo-Json -Depth 5
