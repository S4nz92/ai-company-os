"""Cambia la contraseña del propietario. Lee la nueva por stdin (no queda en el historial ni en argumentos):
`echo ... | docker compose exec -T api python -m app.set_owner_password` (lo lanza infrastructure/scripts/set_password.ps1)."""
import sys

from sqlalchemy import select

from .database.models import User
from .database.session import SessionLocal
from .core.security import hash_password
from .security.audit import audit

MIN_LEN = 12


def set_owner_password(db, pw: str) -> None:
    if len(pw) < MIN_LEN:
        raise ValueError(f"La contraseña debe tener al menos {MIN_LEN} caracteres")
    owner = db.scalar(select(User).where(User.role == "owner"))
    owner.password_hash = hash_password(pw)
    audit(db, "user", owner.id, "user.password_changed", "user", owner.id, {})
    db.commit()


if __name__ == "__main__":
    with SessionLocal() as db:
        set_owner_password(db, sys.stdin.readline().rstrip("\r\n"))
    print("Contraseña cambiada.")
