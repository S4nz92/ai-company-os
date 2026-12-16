"""Aprobar o rechazar desde Telegram (botones). Solo el chat del propietario; el nivel 3 (pagos) queda siempre en la app.
Usa getUpdates (sin URL pública): el worker lo consulta en un hilo. Las reglas son las de la app: resolve() audita y
la aprobación sigue siendo exacta y de un solo uso."""
from __future__ import annotations

import logging
import threading

import httpx
from sqlalchemy import select

from ..approvals.service import ApprovalError, resolve
from ..database.models import Approval, User
from ..database.session import SessionLocal
from .config import get_settings

log = logging.getLogger("aicos.telegram")
MAX_LEVEL = 2  # el nivel 3 (pagos, acciones críticas) no se resuelve desde un chat: si se filtra el token, no se pueden aprobar pagos


def buttons_for(approval_id: str, level: int) -> list | None:
    if level > MAX_LEVEL:
        return None
    return [{"text": "✅ Aprobar", "callback_data": f"ap:{approval_id}"}, {"text": "❌ Rechazar", "callback_data": f"rj:{approval_id}"}]


def handle_callback(cb: dict) -> str:
    """Procesa un botón pulsado y devuelve el texto de respuesta para el propietario."""
    s = get_settings()
    chat = str((cb.get("message") or {}).get("chat", {}).get("id", ""))
    if chat != str(s.telegram_chat_id) or str((cb.get("from") or {}).get("id", "")) != str(s.telegram_chat_id):
        log.warning("Pulsación de Telegram ignorada: chat no autorizado")
        return ""
    kind, _, ap_id = (cb.get("data") or "").partition(":")
    if kind not in ("ap", "rj"):
        return "Acción desconocida"
    with SessionLocal() as db:
        ap = db.get(Approval, ap_id)
        if not ap:
            return "Aprobación no encontrada"
        if ap.level > MAX_LEVEL:
            return "Esta aprobación es de nivel 3: resuélvela en la app"
        owner = db.scalar(select(User).where(User.role == "owner"))
        try:
            resolve(db, owner, ap_id, "approve" if kind == "ap" else "reject", "Vía Telegram")
            db.commit()
        except ApprovalError as e:
            db.rollback()
            return f"No se pudo: {e}"
    return "✅ Aprobada" if kind == "ap" else "❌ Rechazada"


def _api(token: str, method: str, **payload) -> dict:
    return httpx.post(f"https://api.telegram.org/bot{token}/{method}", json=payload, timeout=40).json()


def poll_forever(stop: threading.Event) -> None:
    s = get_settings()
    if not (s.telegram_bot_token and s.telegram_chat_id):
        return
    tok, offset = s.telegram_bot_token, 0
    while not stop.is_set():
        try:
            for u in _api(tok, "getUpdates", offset=offset, timeout=25, allowed_updates=["callback_query"]).get("result", []):
                offset = u["update_id"] + 1
                cb = u.get("callback_query")
                if cb:
                    answer = handle_callback(cb)
                    _api(tok, "answerCallbackQuery", callback_query_id=cb["id"], text=answer or "No autorizado")
                    if answer.startswith(("✅", "❌")):
                        m = cb["message"]
                        _api(tok, "editMessageText", chat_id=m["chat"]["id"], message_id=m["message_id"], text=f"{m.get('text', '')}\n\n{answer}")
        except Exception as e:  # noqa: BLE001
            log.warning("Telegram getUpdates falló: %s", type(e).__name__)  # sin detalle: la URL lleva el token
            stop.wait(10)


def start_polling(stop: threading.Event) -> None:
    threading.Thread(target=poll_forever, args=(stop,), daemon=True).start()
