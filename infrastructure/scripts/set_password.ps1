# Cambia la contrasena del propietario de la app sin mostrarla ni guardarla en ningun archivo.
# Uso: powershell -ExecutionPolicy Bypass -File .\infrastructure\scripts\set_password.ps1
Set-Location (Join-Path $PSScriptRoot "..\..")
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { $env:Path += ";C:\Program Files\Docker\Docker\resources\bin" }
function Read-Secret($msg) { $s = Read-Host $msg -AsSecureString; [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)) }
$a = Read-Secret "Nueva contrasena (minimo 12 caracteres, sin acentos ni enie)"
$b = Read-Secret "Repitela"
if ($a -ne $b) { Write-Host "No coinciden. No se cambia nada."; exit 1 }
if ($a.Length -lt 12) { Write-Host "Minimo 12 caracteres. No se cambia nada."; exit 1 }
if ($a -notmatch '^[\x20-\x7E]+$') { Write-Host "Usa solo caracteres ASCII (sin acentos ni enie). No se cambia nada."; exit 1 }
$a | docker compose exec -T api python -m app.set_owner_password
