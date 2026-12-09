[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TaskId,

    [Parameter(Mandatory = $true)]
    [bool]$Passed,

    [string]$Verifier = 'Codex',

    [string[]]$Checks = @(),

    [string[]]$EvidencePaths = @(),

    [string]$Notes = '',

    [string]$LocalConfigPath = 'D:\Deepseek\DDZM-automation\project.local.json'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'common.ps1')

$cfg = Read-ProjectConfig -LocalConfigPath $LocalConfigPath
$paths = Get-TaskPaths -TaskId $TaskId -Config $cfg
$state = Read-JsonFile -Path $paths.StateJson
$rev = Get-GitRevInfo -WorktreePath $paths.WorktreePath

$release = Read-JsonFile -Path $paths.ReleaseJson
if (-not $release.deployed -or $release.tree_sha -ne $rev.tree_sha -or $rev.dirty_count -gt 0) {
    throw 'Test acceptance requires the clean, deployed candidate tree.'
}
if ($Passed -and ($Checks.Count -eq 0 -or $EvidencePaths.Count -eq 0)) {
    throw 'Passing acceptance requires executed checks and evidence.'
}
foreach ($evidence in $EvidencePaths) {
    if (-not (Test-Path -LiteralPath $evidence -PathType Leaf) -or (Get-Item -LiteralPath $evidence).Length -eq 0) {
        throw 'Acceptance evidence must be a nonempty file.'
    }
}

if ($Passed) {
    $deployRoot = $cfg.test_environment.deploy_root
    if ($deployRoot -notmatch '^/[a-zA-Z0-9/_-]+$' -or $release.release_id -notmatch '^[a-zA-Z0-9_-]+$') {
        throw 'Invalid deployed release identity.'
    }
    $actualRelease = & ssh -o BatchMode=yes -o ConnectTimeout=10 $cfg.test_environment.ssh_alias "readlink -f $deployRoot/current"
    if ($LASTEXITCODE -ne 0 -or $actualRelease -ne "$deployRoot/releases/$($release.release_id)") {
        throw 'Shared test environment no longer runs this candidate. Verify the actual deployment before accepting.'
    }
}

$acceptanceObj = [PSCustomObject]@{
    task_id        = $TaskId
    environment    = 'test'
    verified_at    = Get-NowIso
    verifier       = $Verifier
    passed         = $Passed
    release_id     = $release.release_id
    head_sha       = $rev.head_sha
    tree_sha       = $rev.tree_sha
    checks         = @($Checks)
    evidence_paths = @($EvidencePaths)
    notes          = $Notes
}

Write-JsonAtomic -Path $paths.AcceptanceJson -Object $acceptanceObj

if ($Passed) {
    Update-TaskState -StatePath $paths.StateJson -Patch @{
        status             = 'test_accepted'
        last_success_stage = 'accepting_test'
        acceptance_passed  = $true
        head_sha           = $rev.head_sha
        tree_sha           = $rev.tree_sha
        last_error         = $null
    } | Out-Null
} else {
    Update-TaskState -StatePath $paths.StateJson -Patch @{
        status            = 'failed'
        acceptance_passed = $false
        last_error        = "Test acceptance failed: $Notes"
    } | Out-Null
}

$acceptanceObj | ConvertTo-Json -Depth 5
if (-not $Passed) { exit 1 } else { exit 0 }
