"""Memoria empresarial en tres niveles: operativa, de conocimiento e histórica.

PostgreSQL (tabla memory_items) es la fuente de verdad; el embedding sirve solo para recuperación."""
from __future__ import annotations

import datetime as dt
import hashlib

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database.base import utcnow
from ..database.models import MemoryItem
from ..security.audit import audit
from .embeddings import cosine, embed

TIERS = ("operational", "knowledge", "historical")
CLASS_RANK = {"public": 0, "internal": 1, "confidential": 2}


class MemoryError_(Exception):
    pass


def _hash(title: str, content: str) -> str:
    return hashlib.sha256(f"{title.strip().lower()}\n{content.strip()}".encode()).hexdigest()


def add_item(
    db: Session, tier: str, title: str, content: str, *, scope: str = "company", scope_ref: str | None = None, source_type: str = "agent",
    source_ref: str | None = None, author_id: str | None = None, locked: bool = False, access_level: str = "internal",
    review_days: int | None = None, actor_type: str = "agent",
) -> tuple[MemoryItem, bool]:
    """Devuelve (item, created). Si ya existe contenido idéntico activo en el mismo ámbito, no duplica."""
    if tier not in TIERS:
        raise MemoryError_(f"Nivel de memoria inválido: {tier}")
    h = _hash(title, content)
    dup = db.scalar(select(MemoryItem).where(MemoryItem.content_hash == h, MemoryItem.scope == scope, MemoryItem.scope_ref == scope_ref, MemoryItem.status == "active"))
    if dup:
        return dup, False
    item = MemoryItem(
        tier=tier, scope=scope, scope_ref=scope_ref, title=title[:300], content=content, content_hash=h, source_type=source_type,
        source_ref=source_ref, author_id=author_id, locked=locked, access_level=access_level, embedding=embed(f"{title}\n{content}"),
        review_after=utcnow() + dt.timedelta(days=review_days) if review_days else (utcnow() + dt.timedelta(days=180) if tier == "knowledge" else None),
        last_reviewed_at=utcnow(),
    )
    db.add(item)
    db.flush()
    audit(db, actor_type, author_id, "memory.added", "memory", item.id, {"tier": tier, "title": title, "source": source_type, "source_ref": source_ref})
    return item, True


def supersede(db: Session, item_id: str, new_content: str, *, new_title: str | None = None, actor_type: str, actor_id: str | None) -> MemoryItem:
    """Versionado: nunca se modifica en silencio; se crea una versión nueva y la anterior queda 'superseded'."""
    old = db.get(MemoryItem, item_id)
    if old is None:
        raise MemoryError_("Elemento de memoria no encontrado")
    if old.tier == "historical" or old.locked:
        if actor_type == "agent":
            raise MemoryError_("La memoria histórica y las decisiones aprobadas son inmutables para los agentes")
    new = MemoryItem(
        tier=old.tier, scope=old.scope, scope_ref=old.scope_ref, title=new_title or old.title, content=new_content, content_hash=_hash(new_title or old.title, new_content),
        source_type=old.source_type, source_ref=old.source_ref, author_id=actor_id, version=old.version + 1, supersedes_id=old.id, locked=old.locked,
        access_level=old.access_level, embedding=embed(f"{new_title or old.title}\n{new_content}"), last_reviewed_at=utcnow(), review_after=old.review_after,
    )
    old.status = "superseded"
    db.add(new)
    db.flush()
    audit(db, actor_type, actor_id, "memory.superseded", "memory", new.id, {"previous": old.id, "version": new.version})
    return new


def mark_reviewed(db: Session, item: MemoryItem, actor_id: str | None, days: int = 180) -> None:
    item.last_reviewed_at = utcnow()
    item.review_after = utcnow() + dt.timedelta(days=days)
    audit(db, "user", actor_id, "memory.reviewed", "memory", item.id, {})


def stale_items(db: Session) -> list[MemoryItem]:
    now = utcnow()
    return list(db.scalars(select(MemoryItem).where(MemoryItem.status == "active", MemoryItem.review_after.is_not(None), MemoryItem.review_after < now)))


def search(
    db: Session, query: str, *, tier: str | None = None, limit: int = 5, scope_refs: list[str | None] | None = None, max_class: str = "internal",
    include_stale: bool = False,
) -> list[dict]:
    """Búsqueda híbrida: similitud coseno sobre embeddings + coincidencia léxica. Respeta nivel de acceso y ámbito."""
    q = select(MemoryItem).where(MemoryItem.status == "active")
    if tier:
        q = q.where(MemoryItem.tier == tier)
    if scope_refs is not None:
        q = q.where(or_(MemoryItem.scope == "company", MemoryItem.scope_ref.in_([r for r in scope_refs if r])))
    qv = embed(query)
    words = [w.lower() for w in query.split() if len(w) > 3]
    now = utcnow()
    scored = []
    for it in db.scalars(q.limit(5000)):
        if CLASS_RANK.get(it.access_level, 1) > CLASS_RANK.get(max_class, 1):
            continue
        sim = cosine(qv, it.embedding or embed(it.content))
        lex = sum(1 for w in words if w in (it.title + " " + it.content).lower()) / (len(words) or 1)
        stale = bool(it.review_after and it.review_after < now)
        if stale and not include_stale:
            sim *= 0.8
        scored.append((0.7 * sim + 0.3 * lex, it, stale))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        {"id": it.id, "tier": it.tier, "title": it.title, "snippet": it.content[:500], "score": round(s, 3), "source": f"{it.source_type}:{it.source_ref or ''}",
         "version": it.version, "updated_at": it.updated_at.isoformat(), "stale": stale}
        for s, it, stale in scored[:limit] if s > 0.02
    ]
