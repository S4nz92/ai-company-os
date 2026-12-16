"""Avisos al propietario por Telegram (opcional, solo envío). Nunca rompe el flujo: si falla, se registra y se sigue."""
from __future__ import annotations

import logging
import threading

import httpx

from .config import get_settings

log = logging.getLogger("aicos.notify")


def _send(token: str, chat_id: str, text: str, buttons: list | None = None) -> None:
    body = {"chat_id": chat_id, "text": text[:3500]}
    if buttons:
        body["reply_markup"] = {"inline_keyboard": [buttons]}
    try:
        httpx.post(f"https://api.telegram.org/bot{token}/sendMessage", json=body, timeout=8).raise_for_status()
    except Exception as e:  # noqa: BLE001
        log.warning("Aviso por Telegram no enviado: %s", type(e).__name__)  # sin el texto del error: la URL lleva el token


def notify_owner(text: str, wait: bool = False, buttons: list | None = None) -> bool:
    """Devuelve True si Telegram está configurado y el aviso salió (en segundo plano salvo wait=True, útil en tests)."""
    s = get_settings()
    if not (s.telegram_bot_token and s.telegram_chat_id):
        return False
    t = threading.Thread(target=_send, args=(s.telegram_bot_token, s.telegram_chat_id, text, buttons), daemon=True)
    t.start()
    if wait:
        t.join()
    return True
