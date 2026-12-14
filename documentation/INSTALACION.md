# Instalación

## Requisitos (Windows 11)
Docker Desktop (backend WSL2 activado), Git, Python 3 (solo para generar `.env`). Opcional: Ollama.

## Pasos
1. `git clone <repo> ai-company-os && cd ai-company-os`
2. `.\infrastructure\scripts\aicos.ps1 install` (Linux/macOS: `./infrastructure/scripts/aicos.sh install`). Genera `.env` con secretos aleatorios (se muestra la contraseña inicial del propietario una sola vez), construye imágenes, aplica migraciones (`alembic upgrade head`) y arranca `postgres, redis, api, worker, web`.
3. Abre http://localhost:8080 e inicia sesión con `AICOS_OWNER_EMAIL` y la contraseña mostrada.
4. (Opcional) IA real: *Configuración → Modelos*: introduce la API key del proveedor (se cifra), activa un modelo, y asígnalo a los agentes. Modelos locales: `docker compose --profile local-llm up -d`, `docker compose exec ollama ollama pull llama3.1:8b`, URL `http://ollama:11434` en el proveedor Ollama y activar el perfil.
5. (Opcional) Correo: define `AICOS_SMTP_*` en `.env` y `docker compose up -d`. Sin SMTP nada se envía (queda en la bandeja de salida).

## Comandos
`install · start · stop · restart · update · logs [servicio] · status · backup · restore <fichero>` (scripts `aicos.sh` / `aicos.ps1`).

## Producción en red
Expón solo `web` tras un proxy inverso con **HTTPS** (Caddy/Traefik/nginx+certbot); `api` escucha en 127.0.0.1. Fija `AICOS_CORS_ORIGINS` a tu dominio. Cambia la contraseña del propietario.
