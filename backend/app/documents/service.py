"""Repositorio documental versionado con control de acceso y bloqueo de recursos."""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import time
from typing import Iterator

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database.base import utcnow
from ..database.models import Agent, Department, Document, DocumentVersion, ResourceLock, User
from ..memory import service as memory
from ..security.audit import audit

CLASS_RANK = {"public": 0, "internal": 1, "confidential": 2}


class DocumentError(Exception):
    def __init__(self, msg: str, status: int = 400):
        super().__init__(msg)
        self.status = status


class ResourceBusy(Exception):
    pass


@contextlib.contextmanager
def resource_lock(db: Session, key: str, holder: str, ttl_s: int = 60, wait_s: float = 5.0) -> Iterator[None]:
    """Bloqueo exclusivo de un recurso. Dos agentes no pueden modificar el mismo recurso a la vez."""
    deadline = time.monotonic() + wait_s
    while True:
        db.execute(ResourceLock.__table__.delete().where(ResourceLock.resource_key == key, ResourceLock.expires_at < utcnow()))
        db.add(ResourceLock(resource_key=key, holder=holder, expires_at=utcnow() + dt.timedelta(seconds=ttl_s)))
        try:
            db.commit()
            break
        except IntegrityError:
            db.rollback()
            if time.monotonic() > deadline:
                raise ResourceBusy(f"Recurso ocupado: {key}")
            time.sleep(0.1)
    try:
        yield
    finally:
        db.execute(ResourceLock.__table__.delete().where(ResourceLock.resource_key == key, ResourceLock.holder == holder))
        db.commit()


def _h(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


def can_read(db: Session, doc: Document, actor: Agent | User) -> bool:
    if doc.deleted:
        return False
    if doc.classification != "confidential":
        return True
    if isinstance(actor, User):
        return actor.role in ("owner", "admin") or (actor.department_id is not None and actor.department_id == doc.department_id)
    head_depts = {d.id for d in db.scalars(select(Department).where(Department.key.in_(("direction", "operations", "quality", "administration"))))}
    return actor.department_id == doc.department_id or actor.department_id in head_depts


def create(
    db: Session, title: str, content: str, *, doc_type: str = "document", classification: str = "internal", tags: list[str] | None = None,
    project_id: str | None = None, client_id: str | None = None, department_id: str | None = None, task_id: str | None = None,
    author_type: str = "agent", author_id: str | None = None, folder: str | None = None, change_note: str = "Versión inicial",
) -> tuple[Document, bool]:
    """Crea el documento o, si ya existe uno con el mismo título en el proyecto, añade versión (sin duplicar)."""
    if classification not in CLASS_RANK:
        raise DocumentError("Clasificación inválida")
    existing = db.scalar(select(Document).where(Document.title == title, Document.project_id == project_id, Document.deleted.is_(False)))
    if existing:
        doc, created = add_version(db, existing, content, author_type=author_type, author_id=author_id, change_note="Nueva versión"), False
        return doc, created
    doc = Document(
        title=title[:300], doc_type=doc_type, classification=classification, tags=tags or [], project_id=project_id, client_id=client_id,
        department_id=department_id, task_id=task_id, created_by_type=author_type, created_by_id=author_id,
        folder=folder or (f"/proyectos/{project_id[:8]}" if project_id else "/general"),
    )
    db.add(doc)
    db.flush()
    db.add(DocumentVersion(document_id=doc.id, version=1, content=content, content_hash=_h(content), author_type=author_type, author_id=author_id, change_note=change_note))
    db.flush()
    audit(db, author_type, author_id, "document.created", "document", doc.id, {"title": title, "type": doc_type, "classification": classification})
    _index(db, doc, content)
    return doc, True


def add_version(db: Session, doc: Document, content: str, *, author_type: str, author_id: str | None, change_note: str = "") -> Document:
    cur = db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == doc.id, DocumentVersion.version == doc.current_version))
    if cur and cur.content_hash == _h(content):
        return doc  # sin cambios: no se crea versión duplicada
    with resource_lock(db, f"document:{doc.id}", author_id or "system"):
        db.refresh(doc)
        doc.current_version += 1
        db.add(DocumentVersion(document_id=doc.id, version=doc.current_version, content=content, content_hash=_h(content), author_type=author_type, author_id=author_id, change_note=change_note))
        audit(db, author_type, author_id, "document.versioned", "document", doc.id, {"version": doc.current_version, "note": change_note})
        db.flush()
    _index(db, doc, content)
    return doc


def _index(db: Session, doc: Document, content: str) -> None:
    for old in db.scalars(select(memory.MemoryItem).where(memory.MemoryItem.source_type == "document", memory.MemoryItem.source_ref == doc.id, memory.MemoryItem.status == "active")):
        old.status = "superseded"
    memory.add_item(db, "knowledge", doc.title, content[:6000], scope="project" if doc.project_id else "company", scope_ref=doc.project_id,
                    source_type="document", source_ref=doc.id, access_level=doc.classification, review_days=365, actor_type="system")


def get_content(db: Session, doc: Document, version: int | None = None) -> str:
    v = version or doc.current_version
    dv = db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == doc.id, DocumentVersion.version == v))
    if dv is None:
        raise DocumentError("Versión no encontrada", 404)
    return dv.content


def search(db: Session, query: str | None, *, project_id: str | None = None, doc_type: str | None = None, limit: int = 30) -> list[Document]:
    q = select(Document).where(Document.deleted.is_(False))
    if project_id:
        q = q.where(Document.project_id == project_id)
    if doc_type:
        q = q.where(Document.doc_type == doc_type)
    if query:
        like = f"%{query}%"
        q = q.where(or_(Document.title.ilike(like), Document.id.in_(
            select(DocumentVersion.document_id).where(DocumentVersion.content.ilike(like)))))
    return list(db.scalars(q.order_by(Document.updated_at.desc()).limit(limit)))


def soft_delete(db: Session, doc: Document, actor_type: str, actor_id: str | None, approval_id: str | None = None) -> None:
    doc.deleted = True
    audit(db, actor_type, actor_id, "document.deleted", "document", doc.id, {"title": doc.title, "approval_id": approval_id})
