"""Configuración centralizada. Todas las variables usan el prefijo AICOS_."""
from __future__ import annotations

import secrets
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AICOS_", extra="ignore")

    env: str = "development"  # development | production | test
    database_url: str = "sqlite:///./data/aicos.db"
    redis_url: str | None = None

    jwt_secret: str = ""
    jwt_expire_minutes: int = 480
    secrets_key: str = ""  # clave Fernet (base64 urlsafe, 32 bytes)

    owner_email: str = "owner@example.com"
    owner_password: str = ""
    owner_name: str = "Propietario"

    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    embedded_worker: bool = True
    worker_concurrency: int = 4
    worker_poll_seconds: float = 1.0
    task_stale_seconds: int = 120
    task_max_attempts: int = 3
    retry_base_seconds: float = 2.0
    approval_ttl_hours: int = 24
    max_correction_rounds: int = 3

    ai_monthly_budget_usd: float = 50.0
    workspace_dir: str = "./data/workspace"

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@example.com"
    n8n_webhook_url: str | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None

    web_fetch_allowed_hosts: str = ""  # vacío = cualquier host público (SSRF bloqueado igualmente)
    seed_on_start: bool = True
    auto_create_tables: bool = True  # en producción usar `alembic upgrade head`
    sandbox_timeout_seconds: int = 10

    log_level: str = "INFO"
    login_max_attempts: int = Field(default=8, description="Intentos de login fallidos por minuto")

    @property
    def is_prod(self) -> bool:
        return self.env == "production"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if not s.jwt_secret:
        if s.is_prod:
            raise RuntimeError("AICOS_JWT_SECRET es obligatorio en producción (ver scripts/make_env.py)")
        s.jwt_secret = secrets.token_urlsafe(48)  # efímero: los tokens caducan al reiniciar
    if not s.secrets_key:
        if s.is_prod:
            raise RuntimeError("AICOS_SECRETS_KEY es obligatorio en producción (ver scripts/make_env.py)")
        from cryptography.fernet import Fernet

        s.secrets_key = Fernet.generate_key().decode()
    if not s.owner_password:
        if s.is_prod:
            raise RuntimeError("AICOS_OWNER_PASSWORD es obligatorio en producción")
        s.owner_password = "owner-dev-password"
    return s


def reset_settings_cache() -> None:
    get_settings.cache_clear()
