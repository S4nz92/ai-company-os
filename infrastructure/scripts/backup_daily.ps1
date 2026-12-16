# Copia diaria de la base de datos; conserva 14 días. Lo lanza el Programador de tareas.
$env:Path += ';C:\Program Files\Docker\Docker\resources\bin'
Set-Location (Join-Path $PSScriptRoot '..\..')
New-Item -ItemType Directory -Force backups | Out-Null
$f = "backups/aicos-$(Get-Date -Format yyyyMMdd-HHmmss).sql"
docker compose exec -T postgres pg_dump -U aicos --clean --if-exists aicos | Out-File -Encoding utf8 $f
if ((Get-Item $f).Length -lt 10000) { Remove-Item $f; exit 1 }  # copia vacía o rota: no la guardes como buena
Get-ChildItem backups -Filter 'aicos-*.sql' | Where-Object LastWriteTime -lt (Get-Date).AddDays(-14) | Remove-Item
