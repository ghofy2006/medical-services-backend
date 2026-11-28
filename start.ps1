$ErrorActionPreference = "Stop"
if (-not (Test-Path ".env")) { throw "Missing .env. Run .\bootstrap.ps1 first." }
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
