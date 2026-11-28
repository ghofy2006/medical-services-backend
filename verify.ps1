#requires -version 5.1
<#
.SYNOPSIS
    Full pre-commit / pre-demo verification for the medical services backend.

.DESCRIPTION
    Runs every check that used to be typed by hand, aggregates the outcome, and
    exits non-zero if anything fails:

      1. Byte-compile app, tests and migrations
      2. Alembic revision state
      3. Live API health endpoint
      4. Secret hygiene (.env / .venv ignored, .env not tracked)
      5. Whitespace errors in working tree and index
      6. Repository status
      7. Pytest against an isolated PostGIS test database

    Tests are run against medical_services_test derived from the application
    settings, never against the application database itself. tests/conftest.py
    refuses to run without TEST_DATABASE_URL, so this script exports it for the
    duration of the pytest run and restores whatever value existed before.

.PARAMETER ApiUrl
    Base URL of the running API. Defaults to http://localhost:8000

.PARAMETER SkipTests
    Skip step 7 (useful when no database is available).

.EXAMPLE
    .\verify.ps1

.EXAMPLE
    .\verify.ps1 -ApiUrl http://127.0.0.1:8000 -SkipTests
#>
[CmdletBinding()]
param(
    [string]$ApiUrl = 'http://localhost:8000',
    [switch]$SkipTests
)

# Deliberately 'Continue': under 'Stop', Windows PowerShell 5.1 turns any native
# command's stderr line (alembic INFO logs, docker NOTICEs) into a terminating
# NativeCommandError. Failures are detected from $LASTEXITCODE instead, and the
# cmdlets that must be fatal opt in with -ErrorAction Stop.
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $repoRoot

$python = Join-Path $repoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    throw "Virtual environment python not found: $python - run .\bootstrap.ps1 first."
}

# git is not always on PATH on Windows even when installed.
$git = 'C:\Program Files\Git\cmd\git.exe'
if (-not (Test-Path $git)) {
    $gitCmd = Get-Command git -ErrorAction SilentlyContinue
    if (-not $gitCmd) { throw 'git executable not found.' }
    $git = $gitCmd.Source
}

$results = New-Object System.Collections.ArrayList

function Add-Result {
    param([string]$Name, [bool]$Ok, [string]$Detail)
    $null = $results.Add([pscustomobject]@{ Step = $Name; Ok = $Ok; Detail = $Detail })
    if ($Ok) {
        Write-Host ('  PASS  {0,-14} {1}' -f $Name, $Detail) -ForegroundColor Green
    }
    else {
        Write-Host ('  FAIL  {0,-14} {1}' -f $Name, $Detail) -ForegroundColor Red
    }
}

function Write-Section {
    param([string]$Title)
    Write-Host "`n=== $Title ===" -ForegroundColor Cyan
}

# ---------------------------------------------------------------- 1. compile
Write-Section '1. Byte-compile'
$compileOutput = (& $python -m compileall -q app tests migrations 2>&1) | Out-String
$compileCode = $LASTEXITCODE
if ($compileCode -eq 0) {
    Add-Result 'compile' $true 'app + tests + migrations compiled'
}
else {
    Add-Result 'compile' $false "exit $compileCode"
    Write-Host $compileOutput -ForegroundColor DarkGray
}

# ------------------------------------------------------------- 2. migrations
Write-Section '2. Database migrations'
# Capture stdout only: merging stderr (2>&1) under PS 5.1 wraps alembic's INFO
# logging in ErrorRecord framing ("Au caractere ... Ligne ..."), which then wins
# the "last non-empty line" race. The revision we want is on stdout.
$alembicOutput = (& $python -m alembic current 2>$null) | Out-String
$alembicCode = $LASTEXITCODE
# PowerShell prefixes native stderr with "python.exe : ", so filter on the token.
$revision = ($alembicOutput -split "`n" | Where-Object { $_ -match '\S' -and $_ -notmatch 'INFO' } | Select-Object -First 1)
if ($alembicCode -eq 0 -and $revision) {
    Add-Result 'alembic' $true $revision.Trim()
}
else {
    Add-Result 'alembic' $false "exit $alembicCode"
    Write-Host $alembicOutput -ForegroundColor DarkGray
}

# ----------------------------------------------------------------- 3. health
Write-Section '3. API health'
try {
    $health = Invoke-RestMethod -Uri "$ApiUrl/health" -TimeoutSec 15 -ErrorAction Stop
    $ok = ($health.status -eq 'ok') -and ($health.database -eq 'connected')
    $detail = "status=$($health.status) database=$($health.database)"
    Add-Result 'health' $ok $detail
}
catch {
    Add-Result 'health' $false $_.Exception.Message
}

# --------------------------------------------------------------- 4. secrets
Write-Section '4. Secret hygiene'
$envIgnored = $false
$venvIgnored = $false
& $git check-ignore -q .env 2>$null
$envIgnored = ($LASTEXITCODE -eq 0)
& $git check-ignore -q .venv 2>$null
$venvIgnored = ($LASTEXITCODE -eq 0)

$envTracked = $false
& $git ls-files --error-unmatch .env 2>$null | Out-Null
$envTracked = ($LASTEXITCODE -eq 0)

$secretsOk = $envIgnored -and $venvIgnored -and (-not $envTracked)
if ($secretsOk) {
    Add-Result 'secrets' $true '.env and .venv ignored, .env untracked'
}
else {
    $why = 'env ignored={0} venv ignored={1} env tracked={2}' -f $envIgnored, $venvIgnored, $envTracked
    Add-Result 'secrets' $false $why
}

# ------------------------------------------------------------- 5. whitespace
Write-Section '5. Whitespace'
& $git diff --check 2>$null
$worktreeWs = ($LASTEXITCODE -eq 0)
& $git diff --cached --check 2>$null
$indexWs = ($LASTEXITCODE -eq 0)
if ($worktreeWs -and $indexWs) {
    Add-Result 'whitespace' $true 'working tree and index clean'
}
else {
    $why = 'worktree clean={0} index clean={1}' -f $worktreeWs, $indexWs
    Add-Result 'whitespace' $false $why
}

# ----------------------------------------------------------------- 6. status
Write-Section '6. Repository status'
$branch = (& $git rev-parse --abbrev-ref HEAD 2>$null)
$commitCount = (& $git rev-list --count HEAD 2>$null)
$statusLines = @(& $git status --short 2>$null)
Write-Host ("  branch: {0}   commits: {1}   uncommitted entries: {2}" -f $branch, $commitCount, $statusLines.Count)
foreach ($line in $statusLines) { Write-Host "    $line" -ForegroundColor DarkGray }

# ----------------------------------------------------------------- 7. tests
Write-Section '7. Tests'
if ($SkipTests) {
    Write-Host '  SKIP  tests disabled with -SkipTests' -ForegroundColor Yellow
}
else {
    $previousUrl = $env:TEST_DATABASE_URL
    $testCode = 1
    try {
        $derived = (& $python -c "from app.core.config import settings; from sqlalchemy.engine import make_url; print(make_url(settings.database_url).set(database='medical_services_test').render_as_string(hide_password=False))" 2>&1) | Out-String
        $derived = $derived.Trim()
        if ($LASTEXITCODE -ne 0 -or -not $derived) {
            throw 'Could not derive TEST_DATABASE_URL from application settings.'
        }

        # Safety: never let create_all/drop_all touch the application database.
        $dbName = (([System.Uri]$derived).AbsolutePath).Trim('/')
        if ($dbName -ne 'medical_services_test') {
            throw "Refusing to run tests against database '$dbName'; expected medical_services_test."
        }

        # Idempotently ensure the isolated database and its extensions exist.
        $docker = Get-Command docker -ErrorAction SilentlyContinue
        if ($docker) {
            & docker exec medical-services-db pg_isready -U medical -d postgres *> $null
            if ($LASTEXITCODE -eq 0) {
                $exists = & docker exec medical-services-db psql -U medical -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='medical_services_test'" 2>$null
                if ("$exists" -notmatch '1') {
                    & docker exec medical-services-db psql -U medical -d postgres -c 'CREATE DATABASE medical_services_test' *> $null
                }
                & docker exec medical-services-db psql -U medical -d medical_services_test -c 'CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS btree_gist;' *> $null
            }
            else {
                Write-Host '  NOTE  container medical-services-db not reachable; using existing database as-is' -ForegroundColor Yellow
            }
        }

        $env:TEST_DATABASE_URL = $derived
        $testOutput = (& $python -m pytest -q 2>&1) | Out-String
        $testCode = $LASTEXITCODE
        $summary = ($testOutput -split "`n" | Where-Object { $_ -match 'passed|failed|error' } | Select-Object -Last 1)
        if ($testCode -eq 0) {
            Add-Result 'tests' $true $summary.Trim()
        }
        else {
            Add-Result 'tests' $false "exit $testCode"
            Write-Host $testOutput -ForegroundColor DarkGray
        }
    }
    catch {
        Add-Result 'tests' $false $_.Exception.Message
    }
    finally {
        # Restore the caller's environment rather than leaving a test URL behind.
        if ($null -eq $previousUrl) {
            Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
        }
        else {
            $env:TEST_DATABASE_URL = $previousUrl
        }
    }
}

# ---------------------------------------------------------------- summary
# 'alembic' is informational when the database is simply unreachable offline,
# so it still counts as a real failure here: a broken migration state blocks work.
$failed = @($results | Where-Object { -not $_.Ok })
Write-Host "`n=== Summary ===" -ForegroundColor Cyan
foreach ($r in $results) {
    $label = 'PASS'
    $colour = 'Green'
    if (-not $r.Ok) { $label = 'FAIL'; $colour = 'Red' }
    Write-Host ('  [{0}] {1,-14} {2}' -f $label, $r.Step, $r.Detail) -ForegroundColor $colour
}

if ($failed.Count -gt 0) {
    Write-Host "`nRESULT: FAILED ($($failed.Count) of $($results.Count) checks)" -ForegroundColor Red
    exit 1
}

Write-Host "`nRESULT: OK ($($results.Count) checks passed)" -ForegroundColor Green
exit 0
