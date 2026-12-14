#!/usr/bin/env bash
# Uso: ./infrastructure/scripts/aicos.sh {install|start|stop|restart|update|logs|backup|restore <fichero>|status}
set -euo pipefail
cd "$(dirname "$0")/../.."
C="docker compose"
case "${1:-}" in
  install) python3 infrastructure/scripts/make_env.py && $C build && $C up -d && echo "Abre http://localhost:${WEB_PORT:-8080}" ;;
  start) $C up -d ;;
  stop) $C down ;;
  restart) $C restart ;;
  update) git pull --ff-only && $C build && $C up -d ;;
  logs) $C logs -f --tail=200 ${2:-} ;;
  status) $C ps ;;
  backup) mkdir -p backups; f="backups/aicos-$(date +%Y%m%d-%H%M%S).sql.gz"; $C exec -T postgres pg_dump -U aicos --clean --if-exists aicos | gzip > "$f"; echo "Backup: $f" ;;
  restore) [ -f "${2:-}" ] || { echo "Indica el fichero .sql.gz"; exit 1; }
    read -r -p "Esto SUSTITUYE los datos actuales. Escribe RESTAURAR para continuar: " a; [ "$a" = "RESTAURAR" ] || exit 1
    $C stop api worker; gunzip -c "$2" | $C exec -T postgres psql -U aicos -d aicos -v ON_ERROR_STOP=1 >/dev/null; $C start api worker; echo "Restaurado." ;;
  *) echo "Uso: $0 {install|start|stop|restart|update|logs|backup|restore <fichero>|status}"; exit 1 ;;
esac
