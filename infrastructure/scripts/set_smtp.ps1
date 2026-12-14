# Configura el correo (SMTP) en .env sin mostrar la contraseña. Uso: .\infrastructure\scripts\set_smtp.ps1 tu@gmail.com
# Gmail necesita una "contraseña de aplicación" (myaccount.google.com/apppasswords), no la contraseña normal.
param([Parameter(Mandatory)][string]$Email, [string]$HostName = "smtp.gmail.com", [int]$Port = 587)
Set-Location (Join-Path $PSScriptRoot "..\..")
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { $env:Path += ";C:\Program Files\Docker\Docker\resources\bin" }
$sec = Read-Host "Contraseña de aplicación de $Email (no se muestra)" -AsSecureString
$pwd_ = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)) -replace "\s", ""
if (-not $pwd_) { Write-Host "Vacía: no se cambia nada."; exit 1 }
$new = @{ AICOS_SMTP_HOST = $HostName; AICOS_SMTP_PORT = "$Port"; AICOS_SMTP_USER = $Email; AICOS_SMTP_PASSWORD = $pwd_; AICOS_SMTP_FROM = $Email }
$lines = Get-Content .env | Where-Object { $_ -notmatch '^\s*#?\s*AICOS_SMTP_(HOST|PORT|USER|PASSWORD|FROM)=' }
$lines + ($new.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) | Set-Content .env -Encoding utf8
docker compose up -d --force-recreate api worker
Write-Host "Correo configurado para $Email. Ya puedes pedirme la prueba."
