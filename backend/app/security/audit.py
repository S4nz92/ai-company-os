"""Registro de auditoría con cadena de hashes (detección de manipulación)."""
from __future__ import annotations

import hashlib
import json

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..core.crypto import redact
from ..core.logging import get_correlation_id
from ..database.models import AuditHead, AuditLog
from ..database.base import new_id, utcnow


def _canon(d: dict) -> str:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=False)


def _entry_hash(prev: str, e: dict) -> str:
    return hashlib.sha256((prev + _canon(e)).encode()).hexdigest()


def _ensure_head(db: Session) -> None:
    if db.get(AuditHead, 1) is None:
        db.add(AuditHead(id=1, seq=0, last_hash="0" * 64))
        db.flush()


def audit(
    db: Session,
    actor_type: str,
    actor_id: str | None,
    action: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    data: dict | None = None,
    outcome: str = "ok",
) -> AuditLog:
    """Añade una entrada dentro de la transacción actual. El UPDATE inicial serializa escritores."""
    _ensure_head(db)
    row = db.execute(
        update(AuditHead).where(AuditHead.id == 1).values(seq=AuditHead.seq + 1).returning(AuditHead.seq, AuditHead.last_hash)
    ).one()
    seq, prev = row.seq, row.last_hash
    ts = utcnow()
    clean = redact(data or {})
    entry = {
        "seq": seq, "ts": ts.isoformat(), "actor_type": actor_type, "actor_id": actor_id, "action": action,
        "entity_type": entity_type, "entity_id": entity_id, "outcome": outcome, "data": clean,
    }
    h = _entry_hash(prev, entry)
    log = AuditLog(
        id=new_id(), seq=seq, ts=ts, actor_type=actor_type, actor_id=actor_id, action=action, entity_type=entity_type,
        entity_id=entity_id, outcome=outcome, data=clean, correlation_id=get_correlation_id(), prev_hash=prev, hash=h,
    )
    db.add(log)
    db.execute(update(AuditHead).where(AuditHead.id == 1).values(last_hash=h))
    db.flush()
    return log


def verify_chain(db: Session) -> dict:
    prev = "0" * 64
    n = 0
    for r in db.scalars(select(AuditLog).order_by(AuditLog.seq)):
        entry = {
            "seq": r.seq, "ts": r.ts.isoformat(), "actor_type": r.actor_type, "actor_id": r.actor_id, "action": r.action,
            "entity_type": r.entity_type, "entity_id": r.entity_id, "outcome": r.outcome, "data": r.data,
        }
        if r.prev_hash != prev or _entry_hash(prev, entry) != r.hash:
            return {"valid": False, "broken_at_seq": r.seq, "checked": n}
        prev = r.hash
        n += 1
    return {"valid": True, "checked": n}
