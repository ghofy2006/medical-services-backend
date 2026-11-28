$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

Write-Host "`n=== Medical Services Backend / Windows setup ===" -ForegroundColor Cyan

# Check Python
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { throw "Python launcher not found. Install Python 3.12+ from https://www.python.org/downloads/windows/ and enable Add Python to PATH." }
$pythonVersion = & py -3.12 --version 2>$null
if (-not $pythonVersion) { throw "Python 3.12 was not found. Install Python 3.12+ then rerun this script." }
Write-Host "Python: $pythonVersion" -ForegroundColor Green

# Check Docker
$docker = Get-Command docker -ErrorAction SilentlyContinue
if (-not $docker) { throw "Docker CLI not found. Install Docker Desktop, start it, then rerun this script. PostgreSQL is provided by Docker." }
docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker Desktop is installed but not running. Start Docker Desktop and rerun." }

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    $secret = [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))
    $content = Get-Content ".env" -Raw
    $content = $content.Replace("REPLACE_WITH_A_LONG_RANDOM_SECRET", $secret)
    $mfaSecret = [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))
    $content = $content.Replace("REPLACE_WITH_A_DIFFERENT_LONG_RANDOM_SECRET", $mfaSecret)
    $dbPassword = [BitConverter]::ToString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).Replace("-", "").ToLowerInvariant()
    $content = $content.Replace("REPLACE_WITH_DATABASE_PASSWORD", $dbPassword)
    Set-Content ".env" $content -Encoding UTF8
}

if (-not (Test-Path ".venv")) { py -3.12 -m venv .venv }
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt

Write-Host "`nStarting PostgreSQL + PostGIS..." -ForegroundColor Cyan
docker compose up -d db
if ($LASTEXITCODE -ne 0) { throw "Could not start the database. Check Docker Desktop." }

Write-Host "Waiting for PostgreSQL..." -ForegroundColor Yellow
$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    docker exec medical-services-db pg_isready -U medical -d medical_services *> $null
    if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $ready) { throw "PostgreSQL did not become ready in 80 seconds." }

Write-Host "Applying database migrations..." -ForegroundColor Cyan
& ".\.venv\Scripts\alembic.exe" upgrade head
if ($LASTEXITCODE -ne 0) { throw "Alembic migration failed. Review the error above." }

Write-Host "Preparing isolated PostGIS test database..." -ForegroundColor Cyan
$testDbExists = docker exec medical-services-db psql -U medical -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='medical_services_test'"
if ($LASTEXITCODE -ne 0) { throw "Could not inspect PostgreSQL databases." }
if (-not ($testDbExists -match "1")) {
    docker exec medical-services-db psql -U medical -d postgres -c "CREATE DATABASE medical_services_test"
    if ($LASTEXITCODE -ne 0) { throw "Could not create the isolated test database." }
}
docker exec medical-services-db psql -U medical -d medical_services_test -c "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS btree_gist;"
if ($LASTEXITCODE -ne 0) { throw "Could not enable PostGIS extensions in the test database." }

Write-Host "Running automated tests against medical_services_test..." -ForegroundColor Cyan
$env:TEST_DATABASE_URL = & ".\.venv\Scripts\python.exe" -c "from app.core.config import settings; from sqlalchemy.engine import make_url; print(make_url(settings.database_url).set(database='medical_services_test').render_as_string(hide_password=False))"
if ($LASTEXITCODE -ne 0 -or -not $env:TEST_DATABASE_URL) {
    throw "Could not derive TEST_DATABASE_URL from application settings."
}
& ".\.venv\Scripts\python.exe" -m pytest -q
$testExit = $LASTEXITCODE
Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
if ($testExit -ne 0) { throw "Tests failed. Do not proceed to demo until fixed." }

Write-Host "`nSUCCESS: backend and PostGIS database are ready." -ForegroundColor Green
Write-Host "Swagger: http://127.0.0.1:8000/docs"
Write-Host "Health:  http://127.0.0.1:8000/health"
Write-Host "`nStarting API server (Ctrl+C to stop)..." -ForegroundColor Cyan
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
