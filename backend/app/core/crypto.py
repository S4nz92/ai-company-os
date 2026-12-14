"""Cifrado de secretos en reposo (Fernet) y redacción de estructuras."""
from __future__ import annotations

from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from .config import get_settings

_SENSITIVE_KEYS = ("password", "secret", "token", "api_key", "apikey", "authorization", "api-key", "private_key")


def _fernet() -> Fernet:
    return Fernet(get_settings().secrets_key.encode())


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as e:  # clave rotada o dato corrupto
        raise ValueError("No se pudo descifrar el secreto (¿clave AICOS_SECRETS_KEY distinta?)") from e


def redact(obj: Any, depth: int = 0) -> Any:
    """Copia una estructura sustituyendo valores de claves sensibles. Nunca modifica el original."""
    if depth > 8:
        return "[...]"
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if any(s in str(k).lower() for s in _SENSITIVE_KEYS):
                out[k] = "[REDACTED]"
            else:
                out[k] = redact(v, depth + 1)
        return out
    if isinstance(obj, list):
        return [redact(v, depth + 1) for v in obj[:200]]
    if isinstance(obj, str):
        from .logging import redact_text

        return redact_text(obj)
    return obj
