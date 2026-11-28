$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
& ".\.venv\Scripts\python.exe" -m app.notification_worker
if ($LASTEXITCODE -ne 0) { throw "Notification dispatch failed." }
