[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Slug,

    [Parameter(Mandatory = $true)]
    [string]$Title,

    [string]$TaskId,

    [string]$BaseRef,

    [ValidateSet('codex')]
    [string]$FrontendOwner = 'codex',

    [string[]]$Modules = @('core'),

    [string[]]$AllowedPaths = @(),

    [string[]]$OutOfScope = @(),

    [string[]]$Acceptance = @(),

    [string]$BriefFile,

    [string]$LocalConfigPath = 'D:\Deepseek\DDZM-automation\project.local.json',

    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'common.ps1')

$cfg = Read-ProjectConfig -LocalConfigPath $LocalConfigPath
$repoRoot = $cfg.repo_root
if ([string]::IsNullOrWhiteSpace($BaseRef)) {
    $BaseRef = $cfg.development_base
}

$safeSlug = ($Slug.ToLower() -replace '[^a-z0-9\-]', '-' -replace '-+', '-').Trim('-')
if ([string]::IsNullOrWhiteSpace($safeSlug)) {
    throw "Invalid slug: '$Slug'"
}

if ([string]::IsNullOrWhiteSpace($TaskId)) {
    $TaskId = ([DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(8)).ToString('yyyyMMdd')) + '-' + $safeSlug
}

$paths = Get-TaskPaths -TaskId $TaskId -Config $cfg
$branchName = "codex/$TaskId"
if (Test-Path -LiteralPath $paths.TaskJson) {
    $existing = Read-JsonFile $paths.TaskJson
    if ($existing.title -ne $Title -or $existing.branch -ne $branchName) { throw 'Task ID belongs to a different task.' }
    if (-not (Test-Path -LiteralPath $existing.worktree_path)) { throw 'Recorded worktree is missing. Inspect resume-task.ps1 before recovery.' }
    $actualBranch = & git -C $existing.worktree_path rev-parse --abbrev-ref HEAD 2>$null
    if ($LASTEXITCODE -ne 0 -or $actualBranch -ne $existing.branch) { throw 'Recorded worktree is on a different branch. Inspect and preserve its changes before continuing.' }
    $existing | ConvertTo-Json -Depth 6
    exit 0
}

# Resolve exact base SHA without modifying original worktree
$baseSha = (& git -C $repoRoot rev-parse --verify "$BaseRef^{commit}" 2>&1)
if ($LASTEXITCODE -ne 0) {
    throw "Cannot resolve BaseRef '$BaseRef' in ${repoRoot}: $baseSha"
}
$baseSha = $baseSha.Trim()

if ($DryRun) {
    [PSCustomObject]@{
        task_id        = $TaskId
        title          = $Title
        base_ref       = $BaseRef
        base_sha       = $baseSha
        branch         = $branchName
        worktree_path  = $paths.WorktreePath
        run_dir        = $paths.RunDir
        frontend_owner = $FrontendOwner
        modules        = @($Modules)
    } | ConvertTo-Json -Depth 5
    exit 0
}

if (Test-Path -LiteralPath $paths.WorktreePath) {
    throw "Worktree already exists: $($paths.WorktreePath). Use resume-task.ps1 or choose a new TaskId."
}

$wtParent = Split-Path -Path $paths.WorktreePath -Parent
if (-not (Test-Path -LiteralPath $wtParent)) {
    New-Item -ItemType Directory -Path $wtParent -Force | Out-Null
}
New-Item -ItemType Directory -Path $paths.ChecksDir -Force | Out-Null

# Create isolated worktree on new branch from baseSha
$previousErrorPreference = $ErrorActionPreference
try {
    $ErrorActionPreference = 'Continue'
    $wtOut = & git -C $repoRoot worktree add -b $branchName $paths.WorktreePath $baseSha 2>&1
    $worktreeExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previousErrorPreference
}
if ($worktreeExit -ne 0) {
    throw "git worktree add failed: $wtOut"
}

$rev = Get-GitRevInfo -WorktreePath $paths.WorktreePath
$now = Get-NowIso

$taskObj = [PSCustomObject]@{
    schema_version = 2
    task_id        = $TaskId
    slug           = $safeSlug
    title          = $Title
    created_at     = $now
    base_repo      = $cfg.git.upstream_repo
    base_branch    = $cfg.git.base_branch
    base_ref       = $BaseRef
    base_sha       = $baseSha
    push_repo      = $cfg.git.fork_repo
    branch         = $branchName
    worktree_path  = $paths.WorktreePath
    run_dir        = $paths.RunDir
    environment    = 'test'
    frontend_owner = $FrontendOwner
    modules        = @($Modules)
    allowed_paths  = @($AllowedPaths)
    out_of_scope   = @($OutOfScope)
    acceptance     = @($Acceptance)
    auto_commit    = $false
    auto_push      = $false
    auto_open_pr   = $false
}

Write-JsonAtomic -Path $paths.TaskJson -Object $taskObj

$stateObj = [PSCustomObject]@{
    task_id             = $TaskId
    status              = 'prepared'
    last_success_stage  = 'prepared'
    base_sha            = $baseSha
    head_sha            = $rev.head_sha
    tree_sha            = $rev.tree_sha
    codex_session_id    = $null
    session_history     = @()
    active_pid          = $null
    fix_round           = 0
    last_exit_code      = 0
    verify_summary_path = $null
    review_report_path  = $null
    release_id          = $null
    acceptance_passed   = $false
    pr_number           = $null
    pr_url              = $null
    last_error          = $null
    created_at          = $now
    updated_at          = $now
}

Write-JsonAtomic -Path $paths.StateJson -Object $stateObj

if ($BriefFile -and (Test-Path -LiteralPath $BriefFile)) {
    Copy-Item -LiteralPath $BriefFile -Destination $paths.BriefMd -Force
} else {
    $allowedText = if ($AllowedPaths.Count -gt 0) { ($AllowedPaths | ForEach-Object { "- ``$_``" }) -join "`n" } else { "- （待补充）" }
    $outText = if ($OutOfScope.Count -gt 0) { ($OutOfScope | ForEach-Object { "- $_" }) -join "`n" } else { "- 不修改无关模块，不清理原工作区" }
    $accText = if ($Acceptance.Count -gt 0) { ($Acceptance | ForEach-Object { "- $_" }) -join "`n" } else { "- （待补充验收标准）" }

    $briefTemplate = @"
# 任务书：$Title

- **Task ID**：$TaskId
- **目标分支**：$($cfg.git.upstream_repo):$($cfg.git.base_branch)（Base SHA: $baseSha）
- **任务分支**：$branchName
- **独立 Worktree**：$($paths.WorktreePath)
- **前端归属（frontend_owner）**：$FrontendOwner
- **涉及测试模块**：$($Modules -join ', ')

## 1. 目标与背景
（简述当前行为、预期行为与业务边界）

## 2. 允许修改范围
$allowedText

## 3. 明确范围外事项
$outText

## 4. 验收场景
$accText
"@
    Write-TextUtf8 -Path $paths.BriefMd -Text $briefTemplate
}

[PSCustomObject]@{
    status        = 'prepared'
    task_id       = $TaskId
    branch        = $branchName
    base_sha      = $baseSha
    worktree_path = $paths.WorktreePath
    run_dir       = $paths.RunDir
    brief_md      = $paths.BriefMd
} | ConvertTo-Json -Depth 5
