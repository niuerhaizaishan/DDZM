[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$TaskId,
    [switch]$Stop,
    [string]$LocalConfigPath = 'D:\Deepseek\DDZM-automation\project.local.json'
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')
$cfg = Read-ProjectConfig -LocalConfigPath $LocalConfigPath
if ($cfg.test_environment.env_id -ne 'test') { throw 'Expected configured test environment' }
$paths = Get-TaskPaths -TaskId $TaskId -Config $cfg
$manifestPath = Join-Path $paths.RunDir 'postgres.local.json'
$sshAlias = $cfg.test_environment.ssh_alias
if ($sshAlias -notmatch '^[a-zA-Z0-9][a-zA-Z0-9_.@-]*$') { throw 'Invalid test SSH alias' }

function Remove-TestDatabase($Manifest) {
    if ($Manifest.database -notmatch '^ddzm_test_[a-f0-9]{16}$') { throw 'Invalid isolated database name' }
    $database = $Manifest.database
    $sql = "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$database';`nDROP DATABASE IF EXISTS $database;`nDROP ROLE IF EXISTS $database;"
    $sql | & ssh -o BatchMode=yes -o ConnectTimeout=10 $Manifest.ssh_alias 'sudo -n -u postgres psql -v ON_ERROR_STOP=1' 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Isolated database cleanup failed' }
    $tunnel = Get-CimInstance Win32_Process -Filter "ProcessId=$($Manifest.tunnel_pid)" -ErrorAction SilentlyContinue
    if ($tunnel -and $tunnel.Name -eq 'ssh.exe' -and $tunnel.CommandLine.Contains("$($Manifest.port):127.0.0.1:")) {
        Stop-Process -Id $Manifest.tunnel_pid
    }
}

if ($Stop) {
    if (Test-Path -LiteralPath $manifestPath) {
        $recorded = Read-JsonFile $manifestPath
        Remove-TestDatabase $recorded
        if ($env:MISTREALM_TEST_DATABASE_URL -eq $recorded.url) { $env:MISTREALM_TEST_DATABASE_URL = $null }
        Remove-Item -LiteralPath $manifestPath
    }
    Write-Output 'Isolated PostgreSQL stopped and removed.'
    exit 0
}
if (Test-Path -LiteralPath $manifestPath) { throw 'An isolated database is already recorded. Reuse it or stop it first.' }

$database = 'ddzm_test_' + [guid]::NewGuid().ToString('N').Substring(0, 16)
$password = [guid]::NewGuid().ToString('N')
$remotePort = ('SHOW port;' | & ssh -o BatchMode=yes -o ConnectTimeout=10 $sshAlias 'sudo -n -u postgres psql -At' | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $remotePort -notmatch '^\d+$') { throw 'Cannot determine test PostgreSQL port' }
$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
$listener.Start()
$port = $listener.LocalEndpoint.Port
$listener.Stop()
$manifest = [PSCustomObject]@{ database=$database; ssh_alias=$sshAlias; port=$port; tunnel_pid=0;
    url="postgresql+psycopg://${database}:${password}@127.0.0.1:${port}/$database" }
Write-JsonAtomic $manifestPath $manifest
$previousDatabaseUrl = $env:MISTREALM_TEST_DATABASE_URL
$previousDatabaseName = $env:DDZM_ISOLATED_DATABASE
try {
    $sql = "CREATE ROLE $database LOGIN PASSWORD '$password';`nALTER ROLE $database SET statement_timeout = '30s';`nALTER ROLE $database SET lock_timeout = '10s';`nALTER ROLE $database SET idle_in_transaction_session_timeout = '60s';`nCREATE DATABASE $database OWNER $database;"
    $sql | & ssh -o BatchMode=yes -o ConnectTimeout=10 $sshAlias 'sudo -n -u postgres psql -v ON_ERROR_STOP=1' 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Cannot create isolated PostgreSQL database' }
    $tunnel = Start-Process ssh -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $paths.RunDir 'postgres-tunnel.log') -RedirectStandardError (Join-Path $paths.RunDir 'postgres-tunnel-error.log') -ArgumentList @('-N', '-o', 'BatchMode=yes', '-o', 'ExitOnForwardFailure=yes', '-o', 'ServerAliveInterval=30', '-L', "127.0.0.1:${port}:127.0.0.1:$remotePort", $sshAlias)
    $manifest.tunnel_pid = $tunnel.Id
    Write-JsonAtomic $manifestPath $manifest
    $env:MISTREALM_TEST_DATABASE_URL = $manifest.url
    $env:DDZM_ISOLATED_DATABASE = $database
    for ($attempt = 0; $attempt -lt 15; $attempt++) {
        $ErrorActionPreference = 'Continue'
        'import os; from sqlalchemy import create_engine, text; engine=create_engine(os.environ["MISTREALM_TEST_DATABASE_URL"], connect_args={"connect_timeout": 5}); connection=engine.connect(); assert connection.execute(text("select current_database()")).scalar() == os.environ["DDZM_ISOLATED_DATABASE"]; connection.close(); engine.dispose()' | & python -X utf8 - 2>$null
        $probeExit = $LASTEXITCODE
        $ErrorActionPreference = 'Stop'
        if ($probeExit -eq 0) { Write-Output 'Isolated PostgreSQL ready. Task verification loads its credentials from the private task directory.'; exit 0 }
        Start-Sleep -Seconds 1
    }
    throw 'Isolated PostgreSQL tunnel did not become ready'
} catch {
    Remove-TestDatabase $manifest
    Remove-Item -LiteralPath $manifestPath
    throw
} finally {
    $env:MISTREALM_TEST_DATABASE_URL = $previousDatabaseUrl
    $env:DDZM_ISOLATED_DATABASE = $previousDatabaseName
}
