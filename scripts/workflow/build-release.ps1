[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TaskId,

    [string]$CommitMessage,

    [string[]]$StagePaths,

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
if (-not (Test-Path -LiteralPath $wt)) {
    throw "Worktree not found: $wt"
}

$revBefore = Get-GitRevInfo -WorktreePath $wt
$releaseId = $TaskId + '-' + (Get-Date -Format 'yyyyMMddHHmmss')
$releaseDir = Join-Path $paths.RunDir 'releases'
$archivePath = Join-Path $releaseDir ($releaseId + '.tar.gz')

if ($DryRun) {
    [PSCustomObject]@{
        task_id      = $TaskId
        worktree     = $wt
        dirty_count  = $revBefore.dirty_count
        release_id   = $releaseId
        archive_path = $archivePath
        stage_paths  = @($StagePaths)
    } | ConvertTo-Json -Depth 5
    exit 0
}

$permittedPaths = if ($StagePaths) { @($StagePaths) } else { @($task.allowed_paths) }
foreach ($stagedPath in @(& git -C $wt -c core.quotepath=false diff --cached --name-only)) {
    $permitted = $false
    foreach ($permittedPath in $permittedPaths) {
        $prefix = $permittedPath.Replace('\', '/').TrimEnd('/')
        if ($stagedPath -eq $prefix -or $stagedPath.StartsWith($prefix + '/')) { $permitted = $true }
    }
    if (-not $permitted) { throw 'Index contains staged files outside explicit task paths. Preserve and inspect them before packaging.' }
}

# Create candidate commit if worktree has changes
if ($revBefore.dirty_count -gt 0) {
    if ([string]::IsNullOrWhiteSpace($CommitMessage)) {
        $CommitMessage = "feat($($task.slug)): $($task.title)"
    }
    if ($StagePaths -and $StagePaths.Count -gt 0) {
        foreach ($p in $StagePaths) {
            & git -C $wt add -- $p
            if ($LASTEXITCODE -ne 0) { throw "git add failed for '$p'" }
        }
    } elseif ($task.allowed_paths -and @($task.allowed_paths).Count -gt 0) {
        foreach ($p in $task.allowed_paths) {
            & git -C $wt add -- $p
            if ($LASTEXITCODE -ne 0) { throw "git add failed for '$p'" }
        }
    } else {
        throw 'Specify StagePaths or task.allowed_paths before creating a candidate commit.'
    }

    $staged = @(& git -C $wt diff --cached --name-only)
    if ($staged.Count -gt 0) {
        $commitOut = & git -C $wt commit -m $CommitMessage 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw "git commit failed: $commitOut"
        }
    }
}

$rev = Get-GitRevInfo -WorktreePath $wt
if ($rev.dirty_count -gt 0) {
    throw "Worktree still has $($rev.dirty_count) uncommitted file(s) outside staged paths. Clean or stage them explicitly before packaging."
}

# Build reproducible archive strictly from the candidate commit SHA (never dirty working tree)
New-Item -ItemType Directory -Path $releaseDir -Force | Out-Null
$archOut = & git -C $wt archive --format=tar.gz -o $archivePath $rev.head_sha 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "git archive failed: $archOut"
}

$sha256 = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLower()
$pyVer = (& python --version 2>&1) -join ' '
$nodeVer = (& node --version 2>&1) -join ' '

$releaseObj = [PSCustomObject]@{
    release_id   = $releaseId
    task_id      = $TaskId
    created_at   = Get-NowIso
    branch       = $rev.branch
    head_sha     = $rev.head_sha
    tree_sha     = $rev.tree_sha
    archive_path = $archivePath
    sha256       = $sha256
    build_cmd    = "git archive --format=tar.gz -o $archivePath $($rev.head_sha)"
    toolchain    = [PSCustomObject]@{
        python = $pyVer.Trim()
        node   = $nodeVer.Trim()
    }
    deployed     = $false
    deploy_info  = $null
}

Write-JsonAtomic -Path $paths.ReleaseJson -Object $releaseObj
Update-TaskState -StatePath $paths.StateJson -Patch @{
    status             = 'candidate_committed'
    last_success_stage = 'candidate_committed'
    head_sha           = $rev.head_sha
    tree_sha           = $rev.tree_sha
    release_id         = $releaseId
} | Out-Null

$releaseObj | ConvertTo-Json -Depth 6
