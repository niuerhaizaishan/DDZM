[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TaskId,

    [switch]$SkipMigration,

    [string]$RollbackReleaseId,

    [string]$LocalConfigPath = 'D:\Deepseek\DDZM-automation\project.local.json',

    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'common.ps1')

$cfg = Read-ProjectConfig -LocalConfigPath $LocalConfigPath
$paths = Get-TaskPaths -TaskId $TaskId -Config $cfg
$envCfg = $cfg.test_environment

if ([string]::IsNullOrWhiteSpace($envCfg.ssh_alias) -or $envCfg.ssh_alias -like '<FILL_*') {
    throw "Test environment ssh_alias is not configured in $LocalConfigPath. Fill real test_environment values before deploying."
}
if ($envCfg.env_id -ne 'test') {
    throw "Refusing to deploy: env_id must be 'test', got '$($envCfg.env_id)'."
}

$release = if (Test-Path -LiteralPath $paths.ReleaseJson) { Read-JsonFile -Path $paths.ReleaseJson } else { $null }
if (-not $RollbackReleaseId -and $null -eq $release) {
    throw "Release manifest not found: $($paths.ReleaseJson). Run build-release.ps1 first."
}

$sshAlias = $envCfg.ssh_alias
$deployRoot = if ($envCfg.deploy_root -and -not ($envCfg.deploy_root -like '<FILL_*')) { $envCfg.deploy_root } else { '/opt/dzmm' }

if ($sshAlias -notmatch '^[a-zA-Z0-9][a-zA-Z0-9_.@-]*$' -or $deployRoot -notmatch '^/[a-zA-Z0-9/_-]+$') {
    throw 'Invalid test deployment target.'
}
if ($RollbackReleaseId -and $RollbackReleaseId -notmatch '^[a-zA-Z0-9_-]+$') { throw 'Invalid rollback release ID.' }

if ($RollbackReleaseId) {
    $remoteRollbackCmd = @"
set -euo pipefail
LOCK_FILE="/tmp/dzmm-test-deploy.lock"
exec 9>"`$LOCK_FILE"
flock -n 9 || { echo "ERROR: test environment is locked by another task"; exit 42; }
TARGET="$deployRoot/releases/$RollbackReleaseId"
[ -d "`$TARGET" ] || { echo "ERROR: rollback release not found: `$TARGET"; exit 43; }
echo "[ROLLBACK] Stopping services (no automatic Alembic downgrade per policy)..."
QQ_WAS_ACTIVE=0
if systemctl is-active --quiet dzmm-qq-worker.service; then
  systemctl stop dzmm-qq-worker.service
  QQ_WAS_ACTIVE=1
fi
systemctl stop dzmm-admin-web.service dzmm-browser-worker.service dzmm-ai-worker.service dzmm-core.service
"$deployRoot/venv/bin/pip" install --quiet "`$TARGET"
install -m 644 "`$TARGET/deploy/systemd/dzmm-"*.service /etc/systemd/system/
systemctl daemon-reload
ln -sfn "`$TARGET" "$deployRoot/current"
systemctl start dzmm-core.service
for _ in `$(seq 1 30); do curl -fsS http://127.0.0.1:18120/healthz >/dev/null && break; sleep 1; done
curl -fsS http://127.0.0.1:18120/healthz >/dev/null
systemctl reset-failed dzmm-admin-web.service dzmm-browser-worker.service dzmm-ai-worker.service || true
systemctl start dzmm-admin-web.service dzmm-browser-worker.service dzmm-ai-worker.service
if [ "`$QQ_WAS_ACTIVE" = "1" ] && [ -f "$deployRoot/current/deploy/systemd/dzmm-qq-worker.service" ]; then
  systemctl start dzmm-qq-worker.service
fi
echo "[ROLLBACK] Restored `$TARGET successfully."
"@
    if ($DryRun) {
        [PSCustomObject]@{ action = 'rollback'; ssh_alias = $sshAlias; rollback_release_id = $RollbackReleaseId; script = $remoteRollbackCmd } | ConvertTo-Json -Depth 4
        exit 0
    }
    $remoteRollbackCmd | & ssh $sshAlias 'if [ "$(id -u)" -eq 0 ]; then bash -s; else sudo bash -s; fi'
    exit $LASTEXITCODE
}

$releaseId = $release.release_id
$archivePath = $release.archive_path
$expectedSha = $release.sha256
$remoteArchive = "/tmp/$releaseId.tar.gz"
$runMigrateFlag = if ($SkipMigration) { '0' } else { '1' }

if ($releaseId -notmatch '^[a-zA-Z0-9_-]+$' -or $expectedSha -notmatch '^[a-f0-9]{64}$') {
    throw 'Invalid release manifest.'
}
if ((Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLower() -ne $expectedSha) {
    throw 'Release archive hash changed.'
}

$remoteDeployScript = @"
set -euo pipefail
LOCK_FILE="/tmp/dzmm-test-deploy.lock"
exec 9>"`$LOCK_FILE"
flock -n 9 || { echo "ERROR: test environment is locked by another deploy"; exit 42; }
echo "task_id=$TaskId release_id=$releaseId time=`$(date -Is)" > /tmp/dzmm-test-deploy.owner

echo "[1/7] Verifying archive SHA-256..."
ACTUAL_SHA=`$(sha256sum "$remoteArchive" | awk '{print `$1}')
[ "`$ACTUAL_SHA" = "$expectedSha" ] || { echo "ERROR: SHA-256 mismatch (`$ACTUAL_SHA != $expectedSha)"; exit 44; }

echo "[2/7] Recording pre-deploy backup & current Alembic revision..."
BACKUP_DIR="$deployRoot/backups/$releaseId"
mkdir -p "`$BACKUP_DIR" "$deployRoot/releases/$releaseId"
if [ -L "$deployRoot/current" ]; then
  readlink -f "$deployRoot/current" > "`$BACKUP_DIR/prev_release.txt"
fi
set -a; source /etc/dzmm/dzmm.env; set +a
command -v pg_dump >/dev/null 2>&1 || { echo "ERROR: pg_dump is required"; exit 46; }
[ -n "`${DZMM_DATABASE_URL:-}" ] || { echo "ERROR: database URL is missing"; exit 47; }
DB_URL="`${DZMM_DATABASE_URL/postgresql+psycopg:/postgresql:}"
pg_dump "`$DB_URL" -Fc -f "`$BACKUP_DIR/db.dump"
[ -s "`$BACKUP_DIR/db.dump" ] || { echo "ERROR: empty database backup"; exit 48; }
chmod 600 "`$BACKUP_DIR/db.dump"
if [ -d "$deployRoot/current" ]; then
  [ -L "$deployRoot/current" ] || { echo "ERROR: current must be a managed release symlink"; exit 49; }
  tar -czf "`$BACKUP_DIR/app.tar.gz" -C "$deployRoot/current" .
  chmod 600 "`$BACKUP_DIR/app.tar.gz"
fi

echo "[3/7] Unpacking release into $deployRoot/releases/$releaseId..."
tar -xzf "$remoteArchive" -C "$deployRoot/releases/$releaseId"
rm -f "$remoteArchive"
chown -R dzmm:dzmm "$deployRoot/releases/$releaseId"

echo "[4/7] Installing dependencies into $deployRoot/venv..."
[ -d "$deployRoot/venv" ] || python3 -m venv "$deployRoot/venv"
"$deployRoot/venv/bin/pip" install --quiet "$deployRoot/releases/$releaseId"

echo "[5/7] Stopping writer services BEFORE migration..."
QQ_WAS_ACTIVE=0
if systemctl is-active --quiet dzmm-qq-worker.service; then
  systemctl stop dzmm-qq-worker.service
  QQ_WAS_ACTIVE=1
fi
systemctl stop dzmm-admin-web.service dzmm-browser-worker.service dzmm-ai-worker.service dzmm-core.service

if [ "$runMigrateFlag" = "1" ]; then
  echo "[6/7] Running Alembic upgrade head..."
  cd "$deployRoot/releases/$releaseId"
  "$deployRoot/venv/bin/alembic" -c "$deployRoot/releases/$releaseId/alembic.ini" upgrade head
fi

echo "[7/7] Switching current symlink, starting services & checking /healthz..."
ln -sfn "$deployRoot/releases/$releaseId" "$deployRoot/current"
install -m 644 "$deployRoot/current/deploy/systemd/dzmm-"*.service /etc/systemd/system/
systemctl daemon-reload
systemctl start dzmm-core.service
READY=0
for _ in `$(seq 1 30); do
  if curl -fsS http://127.0.0.1:18120/healthz >/dev/null; then
    READY=1; break
  fi
  sleep 1
done
[ "`$READY" = "1" ] || { systemctl status dzmm-core.service --no-pager; exit 45; }
systemctl reset-failed dzmm-admin-web.service dzmm-browser-worker.service dzmm-ai-worker.service || true
systemctl start dzmm-admin-web.service dzmm-browser-worker.service dzmm-ai-worker.service
if [ "`$QQ_WAS_ACTIVE" = "1" ] && [ -f "$deployRoot/current/deploy/systemd/dzmm-qq-worker.service" ]; then
  systemctl start dzmm-qq-worker.service
fi
echo "[DEPLOY_OK] release_id=$releaseId head_sha=$($release.head_sha) backup_ref=`$BACKUP_DIR"
"@

if ($DryRun) {
    [PSCustomObject]@{
        action         = 'deploy_test'
        ssh_alias      = $sshAlias
        deploy_root    = $deployRoot
        release_id     = $releaseId
        head_sha       = $release.head_sha
        sha256         = $expectedSha
        skip_migration = [bool]$SkipMigration
    } | ConvertTo-Json -Depth 5
    exit 0
}

Update-TaskState -StatePath $paths.StateJson -Patch @{ status = 'deploying_test' } | Out-Null

# Upload verified archive and execute atomic locked remote deploy
& scp $archivePath "${sshAlias}:${remoteArchive}"
if ($LASTEXITCODE -ne 0) {
    Update-TaskState -StatePath $paths.StateJson -Patch @{ status = 'failed'; last_error = 'scp upload failed' } | Out-Null
    throw "scp upload to $sshAlias failed."
}

$deployLogPath = Join-Path $paths.ChecksDir ("deploy-" + $releaseId + ".log")
$deployOut = $remoteDeployScript | & ssh $sshAlias 'if [ "$(id -u)" -eq 0 ]; then bash -s; else sudo bash -s; fi' 2>&1
$deployCode = $LASTEXITCODE
Write-TextUtf8 -Path $deployLogPath -Text (($deployOut | Out-String))

if ($deployCode -ne 0) {
    Update-TaskState -StatePath $paths.StateJson -Patch @{
        status     = 'failed'
        last_error = "Test deploy failed (exit=$deployCode). See $deployLogPath"
    } | Out-Null
    throw "Remote test deploy failed (exit=$deployCode). Inspect $deployLogPath"
}

$release.deployed = $true
$release.deploy_info = [PSCustomObject]@{
    deployed_at = Get-NowIso
    ssh_alias   = $sshAlias
    deploy_log  = $deployLogPath
}
Write-JsonAtomic -Path $paths.ReleaseJson -Object $release

Update-TaskState -StatePath $paths.StateJson -Patch @{
    status             = 'accepting_test'
    last_success_stage = 'deploying_test'
    release_id         = $releaseId
} | Out-Null

[PSCustomObject]@{
    status      = 'accepting_test'
    release_id  = $releaseId
    head_sha    = $release.head_sha
    deploy_log  = $deployLogPath
} | ConvertTo-Json -Depth 5
