from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from ..core.security import decode_token
from ..database.models import User
from ..database.session import get_db

_bearer = HTTPBearer(auto_error=False)
RANK = {"viewer": 1, "manager": 2, "admin": 3, "owner": 4}
_HIDDEN = {"password_hash", "api_key_enc", "embedding"}


def to_dict(obj: Any, exclude: tuple[str, ...] = (), **extra: Any) -> dict:
    out: dict[str, Any] = {}
    for c in inspect(obj).mapper.column_attrs:
        if c.key in _HIDDEN or c.key in exclude:
            continue
        v = getattr(obj, c.key)
        out[c.key] = v.isoformat() if isinstance(v, (dt.datetime, dt.date)) else v
    out.update(extra)
    return out


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)) -> User:
    if not creds:
        raise HTTPException(401, "No autenticado", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = decode_token(creds.credentials)
    except Exception:  # noqa: BLE001
        raise HTTPException(401, "Token inválido o caducado", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, payload.get("sub"))
    if not user or not user.active:
        raise HTTPException(401, "Usuario inactivo o inexistente")
    return user


def require(min_role: str):
    def dep(user: User = Depends(current_user)) -> User:
        if RANK.get(user.role, 0) < RANK[min_role]:
            raise HTTPException(403, f"Se requiere rol {min_role} o superior")
        return user

    return dep


def client_ip(request: Request) -> str:
    # shortcut: se confía en X-Forwarded-For porque nginx lo sobrescribe y el puerto 8000 solo escucha en localhost; si se expone el api directo, quitarlo
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return fwd or (request.client.host if request.client else "unknown")
