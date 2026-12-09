Set-StrictMode -Version Latest

$script:Utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = $script:Utf8NoBom
$OutputEncoding = $script:Utf8NoBom

function Get-NowIso {
    return [DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(8)).ToString('o')
}

function Read-JsonFile([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "JSON file not found: $Path"
    }
    $raw = [System.IO.File]::ReadAllText((Resolve-Path -LiteralPath $Path).Path, $script:Utf8NoBom)
    return ($raw | ConvertFrom-Json)
}

function Write-JsonAtomic([string]$Path, $Object, [int]$Depth = 10) {
    $parent = Split-Path -Path $Path -Parent
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    $tmp = "$Path.tmp.$PID"
    $json = $Object | ConvertTo-Json -Depth $Depth
    [System.IO.File]::WriteAllText($tmp, $json + "`n", $script:Utf8NoBom)
    Move-Item -LiteralPath $tmp -Destination $Path -Force
}

function Write-TextUtf8([string]$Path, [string]$Text) {
    $parent = Split-Path -Path $Path -Parent
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    [System.IO.File]::WriteAllText($Path, $Text, $script:Utf8NoBom)
}

function Read-ProjectConfig([string]$LocalConfigPath = 'D:\Deepseek\DDZM-automation\project.local.json', [string]$RepoRoot = 'D:\Deepseek\DDZM') {
    if (Test-Path -LiteralPath $LocalConfigPath) {
        $config = Read-JsonFile -Path $LocalConfigPath
        $config.worktrees_root = [Environment]::ExpandEnvironmentVariables($config.worktrees_root)
        return $config
    }
    $fallback = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) 'workflow\project.example.json'
    $config = Read-JsonFile -Path $fallback
    $config.repo_root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
    $config.worktrees_root = [Environment]::ExpandEnvironmentVariables($config.worktrees_root)
    return $config
}

function Get-TaskPaths([string]$TaskId, $Config) {
    if ($TaskId -notmatch '^[a-zA-Z0-9][a-zA-Z0-9_-]*$') { throw 'Invalid task ID' }
    $runDir = Join-Path $Config.automation_root ("runs\" + $TaskId)
    $worktreePath = Join-Path (Join-Path $Config.worktrees_root $TaskId) 'DDZM'
    $taskFile = Join-Path $runDir 'task.json'
    if (Test-Path -LiteralPath $taskFile) {
        $existingTask = Read-JsonFile -Path $taskFile
        $worktreePath = $existingTask.worktree_path
    }
    return [PSCustomObject]@{
        RunDir            = $runDir
        WorktreePath      = $worktreePath
        TaskJson          = Join-Path $runDir 'task.json'
        StateJson         = Join-Path $runDir 'state.json'
        BriefMd           = Join-Path $runDir 'brief.md'
        LiveLog           = Join-Path $runDir 'live.log'
        EventsJsonl       = Join-Path $runDir 'events.jsonl'
        CodexResultJson   = Join-Path $runDir 'codex-result.json'
        ChecksDir         = Join-Path $runDir 'checks'
        VerifySummaryJson = Join-Path $runDir 'checks\verify-summary.json'
        ReviewMd          = Join-Path $runDir 'review.md'
        ReviewJson        = Join-Path $runDir 'review.json'
        ReleaseJson       = Join-Path $runDir 'release.json'
        AcceptanceJson    = Join-Path $runDir 'acceptance.json'
        PrMd              = Join-Path $runDir 'pr.md'
    }
}

function Update-TaskState([string]$StatePath, [hashtable]$Patch) {
    $state = if (Test-Path -LiteralPath $StatePath) {
        Read-JsonFile -Path $StatePath
    } else {
        [PSCustomObject]@{}
    }
    foreach ($k in $Patch.Keys) {
        if ($state.PSObject.Properties[$k]) {
            $state.$k = $Patch[$k]
        } else {
            $state | Add-Member -NotePropertyName $k -NotePropertyValue $Patch[$k]
        }
    }
    $now = Get-NowIso
    if ($state.PSObject.Properties['updated_at']) {
        $state.updated_at = $now
    } else {
        $state | Add-Member -NotePropertyName 'updated_at' -NotePropertyValue $now
    }
    Write-JsonAtomic -Path $StatePath -Object $state
    return $state
}

function Test-PidAlive($ProcId) {
    if ($null -eq $ProcId -or "$ProcId" -eq '') { return $false }
    $p = Get-Process -Id ([int]$ProcId) -ErrorAction SilentlyContinue
    return ($null -ne $p)
}

function Get-GitRevInfo([string]$WorktreePath) {
    $head = (& git -C $WorktreePath rev-parse HEAD 2>$null)
    $tree = (& git -C $WorktreePath rev-parse 'HEAD^{tree}' 2>$null)
    $branch = (& git -C $WorktreePath rev-parse --abbrev-ref HEAD 2>$null)
    $dirty = @(& git -C $WorktreePath status --porcelain 2>$null).Count
    return [PSCustomObject]@{
        head_sha    = if ($head) { $head.Trim() } else { $null }
        tree_sha    = if ($tree) { $tree.Trim() } else { $null }
        branch      = if ($branch) { $branch.Trim() } else { $null }
        dirty_count = $dirty
    }
}
