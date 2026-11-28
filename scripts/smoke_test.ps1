param([string]$Base = "http://localhost:8000/api/v1")

$stamp = Get-Date -Format "yyyyMMddHHmmss"
$pw = "SmokePass-$stamp!"
$email = "smoke$stamp@test.com"
$json = "application/json"

Write-Host "1. Register patient"
$null = Invoke-RestMethod -Method Post "$Base/auth/register" -ContentType $json -Body (@{full_name="Smoke Test";email=$email;password=$pw;privacy_consent=$true} | ConvertTo-Json)

Write-Host "2. Login"
$token = (Invoke-RestMethod -Method Post "$Base/auth/login" -ContentType $json -Body (@{email=$email;password=$pw} | ConvertTo-Json)).access_token
$headers = @{Authorization = "Bearer $token"}

Write-Host "3. Current user"
Invoke-RestMethod "$Base/auth/me" -Headers $headers | Select-Object email, role

Write-Host "4. Specialties list"
Invoke-RestMethod "$Base/specialties" | Out-Null
Write-Host "   OK"

Write-Host "Smoke test passed."
