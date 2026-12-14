# Configura los avisos por Telegram en .env sin mostrar el token.
# Uso: powershell -ExecutionPolicy Bypass -File .\infrastructure\scripts\set_telegram.ps1
# Antes: crea un bot con @BotFather (/newbot), copia su token y ENVIALE un mensaje cualquiera al bot desde tu Telegram.
Set-Location (Join-Path $PSScriptRoot "..\..")
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { $env:Path += ";C:\Program Files\Docker\Docker\resources\bin" }
$sec = Read-Host "Token del bot (no se muestra)" -AsSecureString
$token = ([Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))).Trim()
if (-not $token) { Write-Host "Vacio: no se cambia nada."; exit 1 }
try { $up = Invoke-RestMethod "https://api.telegram.org/bot$token/getUpdates" } catch { Write-Host "Telegram rechazo el token (comprueba que esta completo)."; exit 1 }
$chat = $up.result | Where-Object { $_.message.chat.type -eq "private" } | Select-Object -Last 1
if (-not $chat) { Write-Host "No veo mensajes. Abre tu bot en Telegram, pulsa Iniciar y escribele algo; luego repite."; exit 1 }
$id = "$($chat.message.chat.id)"
$new = @{ AICOS_TELEGRAM_BOT_TOKEN = $token; AICOS_TELEGRAM_CHAT_ID = $id }
$lines = Get-Content .env | Where-Object { $_ -notmatch '^\s*#?\s*AICOS_TELEGRAM_(BOT_TOKEN|CHAT_ID)=' }
$lines + ($new.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) | Set-Content .env -Encoding utf8
docker compose up -d --force-recreate api worker
Write-Host "Telegram configurado. Ya puedes pedirme la prueba."
