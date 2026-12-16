"""Cambiar la contraseña del propietario: se guarda cifrada, funciona el login nuevo, el viejo no y queda auditado."""
import pytest
from sqlalchemy import select

from app.core.security import verify_password
from app.database.models import AuditLog
from app.set_owner_password import set_owner_password

from .helpers import owner


def test_owner_password_change(db):
    set_owner_password(db, "una-clave-nueva-123")
    o = owner(db)
    assert verify_password("una-clave-nueva-123", o.password_hash)
    assert not verify_password("owner-dev-password", o.password_hash)
    assert db.scalar(select(AuditLog).where(AuditLog.action == "user.password_changed"))


def test_short_password_rejected(db):
    with pytest.raises(ValueError):
        set_owner_password(db, "corta")
