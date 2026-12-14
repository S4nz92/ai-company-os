# Windows 11 (PowerShell) — Uso: .\infrastructure\scripts\aicos.ps1 install|start|stop|restart|update|logs|backup|restore <fichero>|status
param([Parameter(Position=0)][string]$Cmd, [Parameter(Position=1)][string]$Arg)
Set-Location (Join-Path $PSScriptRoot "..\..")
switch ($Cmd) {
  "install" { python infrastructure/scripts/make_env.py; docker compose build; docker compose up -d; Write-Host "Abre http://localhost:8080" }
  "start"   { docker compose up -d }
  "stop"    { docker compose down }
  "restart" { docker compose restart }
  "update"  { git pull --ff-only; docker compose build; docker compose up -d }
  "logs"    { docker compose logs -f --tail=200 $Arg }
  "status"  { docker compose ps }
  "backup"  { New-Item -ItemType Directory -Force backups | Out-Null; $f = "backups/aicos-$(Get-Date -Format yyyyMMdd-HHmmss).sql"; docker compose exec -T postgres pg_dump -U aicos --clean --if-exists aicos | Out-File -Encoding utf8 $f; Write-Host "Backup: $f" }
  "restore" { if (-not (Test-Path $Arg)) { Write-Host "Indica el fichero .sql"; exit 1 }; $a = Read-Host "Esto SUSTITUYE los datos actuales. Escribe RESTAURAR"; if ($a -ne "RESTAURAR") { exit 1 }
              docker compose stop api worker; Get-Content $Arg | docker compose exec -T postgres psql -U aicos -d aicos -v ON_ERROR_STOP=1 | Out-Null; docker compose start api worker; Write-Host "Restaurado." }
  default   { Write-Host "Uso: aicos.ps1 install|start|stop|restart|update|logs|backup|restore <fichero>|status" }
}
