[CmdletBinding()]
param(
    [switch]$StartPostgres,
    [switch]$RunTests
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot 'backend'
$FrontendDir = Join-Path $RepoRoot 'frontend'
$VenvPython = Join-Path $BackendDir '.venv\Scripts\python.exe'
$EnvFile = Join-Path $BackendDir '.env'

$PgBinCandidates = @(
    'C:\Program Files\PostgreSQL\17\bin',
    (Join-Path $env:LOCALAPPDATA 'Tools\pg17\bin')
)
$PgCtlBin = Join-Path $env:LOCALAPPDATA 'Tools\pg17\bin\pg_ctl.exe'
$PgDataDir = Join-Path $env:LOCALAPPDATA 'Tools\pgdata'
$PgLogFile = Join-Path $env:LOCALAPPDATA 'Tools\pg.log'

function Find-ToolPath {
    param([string]$ExeName)
    foreach ($dir in $PgBinCandidates) {
        if ($dir -and (Test-Path -LiteralPath (Join-Path $dir $ExeName))) {
            return (Join-Path $dir $ExeName)
        }
    }
    $cmd = Get-Command $ExeName -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { return $cmd.Source }
    return $null
}

Write-Host '=== D-worth Local Environment Verification ==='
Write-Host "Repo root: $RepoRoot"

# 1. Python venv
if (-not (Test-Path -LiteralPath $VenvPython)) {
    throw "Backend virtualenv python not found at $VenvPython"
}
$pyVer = & $VenvPython --version 2>&1
Write-Host "[OK] Python: $pyVer"

# 2. Node.js & npm
$nodeCmd = Get-Command node -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $nodeCmd) {
    throw 'Node.js not found on PATH.'
}
$nodeVer = & node --version 2>&1
$npmVer = & npm.cmd --version 2>&1
Write-Host "[OK] Node.js: $nodeVer | npm: $npmVer"

# 3. backend/.env check (keys only, never print values)
if (-not (Test-Path -LiteralPath $EnvFile)) {
    Write-Warning "Missing $EnvFile. Copy .env.example to backend/.env and configure local URLs."
} else {
    $keys = Get-Content -LiteralPath $EnvFile | ForEach-Object {
        if ($_ -match '^\s*([A-Z0-9_]+)=') { $matches[1] }
    }
    if ($keys -contains 'DWORTH_DATABASE_URL') {
        Write-Host "[OK] backend/.env exists with DWORTH_DATABASE_URL (values redacted)"
    } else {
        Write-Warning "backend/.env exists but DWORTH_DATABASE_URL was not detected"
    }
}

# 4. PostgreSQL 17 client tools & cluster on 127.0.0.1:5433
$pgIsReady = Find-ToolPath 'pg_isready.exe'
$psql = Find-ToolPath 'psql.exe'
$pgDump = Find-ToolPath 'pg_dump.exe'
$pgRestore = Find-ToolPath 'pg_restore.exe'

Write-Host "[INFO] pg_isready: $pgIsReady"
Write-Host "[INFO] psql:       $psql"
Write-Host "[INFO] pg_dump:    $pgDump"
Write-Host "[INFO] pg_restore: $pgRestore"

if ($pgIsReady) {
    & $pgIsReady -h 127.0.0.1 -p 5433 | Out-Null
    if ($LASTEXITCODE -ne 0 -and $StartPostgres) {
        if ((Test-Path -LiteralPath $PgCtlBin) -and (Test-Path -LiteralPath (Join-Path $PgDataDir 'PG_VERSION'))) {
            Write-Host "Starting local PostgreSQL 17 cluster ($PgDataDir) on port 5433..."
            Start-Process -FilePath $PgCtlBin -ArgumentList @('-D', $PgDataDir, '-o', '-p 5433', '-l', $PgLogFile, 'start') -NoNewWindow -Wait
            & $pgIsReady -h 127.0.0.1 -p 5433 | Out-Null
        } else {
            throw "Local pgdata directory or pg_ctl.exe not found ($PgDataDir)."
        }
    }
    if ($LASTEXITCODE -ne 0) {
        throw "PostgreSQL is not accepting connections on 127.0.0.1:5433. Re-run with -StartPostgres or start your cluster."
    }
    Write-Host '[OK] PostgreSQL 17 accepting connections on 127.0.0.1:5433'
}

if ($psql) {
    $dbs = & $psql -w -h 127.0.0.1 -p 5433 -U dworth_owner -d postgres -t -A -c "SELECT datname FROM pg_database WHERE datname IN ('dworth','dworth_test','dworth_e2e') ORDER BY datname;"
    Write-Host "[OK] Databases present: $($dbs -join ', ')"
    $roles = & $psql -w -h 127.0.0.1 -p 5433 -U dworth_owner -d postgres -t -A -c "SELECT rolname FROM pg_roles WHERE rolname IN ('dworth_owner','dworth_app','dworth_backup','dworth_restore') ORDER BY rolname;"
    Write-Host "[OK] Roles present: $($roles -join ', ')"
    $head = & $psql -w -h 127.0.0.1 -p 5433 -U dworth_owner -d dworth -t -A -c "SELECT version_num FROM alembic_version;"
    Write-Host "[OK] dworth Alembic version: $head"
}

if ($RunTests) {
    Write-Host '=== Running Test Suites ==='
    Push-Location $BackendDir
    try {
        & $VenvPython -m pytest -q
        if ($LASTEXITCODE -ne 0) { throw "Backend pytest failed ($LASTEXITCODE)" }
    } finally {
        Pop-Location
    }

    Push-Location $FrontendDir
    try {
        & npm.cmd run typecheck
        if ($LASTEXITCODE -ne 0) { throw "Frontend typecheck failed ($LASTEXITCODE)" }
        & npm.cmd run lint
        if ($LASTEXITCODE -ne 0) { throw "Frontend lint failed ($LASTEXITCODE)" }
        & npm.cmd test
        if ($LASTEXITCODE -ne 0) { throw "Frontend vitest failed ($LASTEXITCODE)" }
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend build failed ($LASTEXITCODE)" }
    } finally {
        Pop-Location
    }
    Write-Host '[OK] All verification suites passed.'
}
