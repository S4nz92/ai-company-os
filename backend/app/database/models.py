"""Modelo de datos completo. PostgreSQL es la fuente de verdad (SQLite solo para desarrollo/tests)."""
from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, UTCDateTime, new_id, utcnow


def _pk() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=new_id)


# ───────────────────────── Identidad y organización ─────────────────────────
class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = _pk()
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="viewer")  # owner|admin|manager|viewer
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[str] = _pk()
    key: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    color: Mapped[str] = mapped_column(String(16), default="#64748b")
    sort: Mapped[int] = mapped_column(Integer, default=0)
    agents: Mapped[list[Agent]] = relationship(back_populates="department")


class Provider(Base):
    __tablename__ = "providers"
    id: Mapped[str] = _pk()
    key: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(30))  # mock|ollama|openai_compat|anthropic
    base_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    api_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)  # cifrado Fernet; nunca se devuelve por API
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class ModelProfile(Base):
    __tablename__ = "model_profiles"
    id: Mapped[str] = _pk()
    key: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id"))
    model_name: Mapped[str] = mapped_column(String(120))
    locality: Mapped[str] = mapped_column(String(20), default="external")  # local|external|simulated
    context_window: Mapped[int] = mapped_column(Integer, default=8192)
    cost_in_per_mtok: Mapped[float] = mapped_column(Float, default=0.0)
    cost_out_per_mtok: Mapped[float] = mapped_column(Float, default=0.0)
    max_tokens: Mapped[int] = mapped_column(Integer, default=4096)
    temperature: Mapped[float] = mapped_column(Float, default=0.2)
    timeout_s: Mapped[int] = mapped_column(Integer, default=120)
    rate_limit_per_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    provider: Mapped[Provider] = relationship()


class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[str] = _pk()
    key: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    role_title: Mapped[str] = mapped_column(String(120))
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id"))
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id"), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    objectives: Mapped[list] = mapped_column(JSON, default=list)
    responsibilities: Mapped[list] = mapped_column(JSON, default=list)
    system_prompt: Mapped[str] = mapped_column(Text, default="")
    model_profile_id: Mapped[str | None] = mapped_column(ForeignKey("model_profiles.id"), nullable=True)
    fallback_profile_ids: Mapped[list] = mapped_column(JSON, default=list)
    tools: Mapped[list] = mapped_column(JSON, default=list)  # claves de herramientas autorizadas
    actions: Mapped[list] = mapped_column(JSON, default=list)  # acciones de política permitidas (permisos)
    limits: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="idle")  # idle|working|blocked|waiting_approval|offline
    current_task_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    last_active_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    is_head: Mapped[bool] = mapped_column(Boolean, default=True)
    avatar: Mapped[str] = mapped_column(String(8), default="🤖")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    department: Mapped[Department] = relationship(back_populates="agents")
    model_profile: Mapped[ModelProfile | None] = relationship(foreign_keys=[model_profile_id])


class LLMCall(Base):
    __tablename__ = "llm_calls"
    id: Mapped[str] = _pk()
    ts: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    agent_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    task_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    profile_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    provider_kind: Mapped[str] = mapped_column(String(30), default="")
    model_name: Mapped[str] = mapped_column(String(120), default="")
    purpose: Mapped[str] = mapped_column(String(30), default="act")
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="ok")  # ok|error
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(40), nullable=True)


# ───────────────────────── Proyectos y tareas ─────────────────────────
class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = _pk()
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    objectives: Mapped[list] = mapped_column(JSON, default=list)
    owner_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id"), nullable=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    priority: Mapped[str] = mapped_column(String(10), default="medium")
    start_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    target_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    budget: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    status: Mapped[str] = mapped_column(String(20), default="planning")  # planning|active|on_hold|completed|cancelled
    risks: Mapped[list] = mapped_column(JSON, default=list)
    client_id: Mapped[str | None] = mapped_column(ForeignKey("clients.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="internal")  # internal|presale|delivery
    workflow_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(String(80), default="system")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    closed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (Index("ix_tasks_status_next", "status", "next_attempt_at"),)
    id: Mapped[str] = _pk()
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    assignee_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id"), index=True, nullable=True)
    creator_type: Mapped[str] = mapped_column(String(10), default="system")  # user|agent|system
    creator_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    delegated_by_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id"), nullable=True)
    parent_task_id: Mapped[str | None] = mapped_column(ForeignKey("tasks.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(20), default="work")  # work|planning|correction|approval_gate
    step_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    requirements: Mapped[list] = mapped_column(JSON, default=list)
    acceptance_criteria: Mapped[list] = mapped_column(JSON, default=list)
    deliverable_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    priority: Mapped[str] = mapped_column(String(10), default="medium")
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    due_date: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    started_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    completed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    correction_round: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    locked_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    heartbeat_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    review_locked_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    review_heartbeat_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    validation: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    checkpoint: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    feedback: Mapped[list] = mapped_column(JSON, default=list)
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)

    project: Mapped[Project] = relationship()
    assignee: Mapped[Agent | None] = relationship(foreign_keys=[assignee_agent_id])


class TaskDependency(Base):
    __tablename__ = "task_dependencies"
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), primary_key=True)
    depends_on_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), primary_key=True)


class TaskEvent(Base):
    __tablename__ = "task_events"
    id: Mapped[str] = _pk()
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), index=True)
    ts: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    actor_type: Mapped[str] = mapped_column(String(10), default="system")
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    event: Mapped[str] = mapped_column(String(40))
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    correlation_id: Mapped[str | None] = mapped_column(String(40), nullable=True)


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = _pk()
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), index=True)
    ts: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    kind: Mapped[str] = mapped_column(String(30))  # tool_execution|document|validation|approval|test_result
    ref_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    ref_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    summary: Mapped[str] = mapped_column(String(500), default="")
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[str] = _pk()
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True, index=True)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("tasks.id"), nullable=True, index=True)
    sender_type: Mapped[str] = mapped_column(String(10), default="agent")  # agent|user|system
    sender_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    recipient_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id"), nullable=True, index=True)
    recipient_user: Mapped[bool] = mapped_column(Boolean, default=False)
    recipient_department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    type: Mapped[str] = mapped_column(String(30), default="notification")
    subject: Mapped[str] = mapped_column(String(300), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(10), default="medium")
    status: Mapped[str] = mapped_column(String(15), default="unread")  # unread|read|resolved
    refs: Mapped[list] = mapped_column(JSON, default=list)
    thread_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


# ───────────────────────── Aprobaciones y auditoría ─────────────────────────
class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (Index("ix_approvals_hash", "payload_hash", "status"),)
    id: Mapped[str] = _pk()
    action_key: Mapped[str] = mapped_column(String(60))
    level: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text)
    requested_by_type: Mapped[str] = mapped_column(String(10), default="agent")
    requested_by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("tasks.id"), nullable=True, index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    risks: Mapped[list] = mapped_column(JSON, default=list)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0.0)
    affected_data: Mapped[list] = mapped_column(JSON, default=list)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    payload_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    # pending|approved|rejected|changes_requested|expired|revoked|consumed
    expires_at: Mapped[dt.datetime] = mapped_column(UTCDateTime)
    approver_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    consumed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    correlation_id: Mapped[str | None] = mapped_column(String(40), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[str] = _pk()
    seq: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    ts: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    actor_type: Mapped[str] = mapped_column(String(10))
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    outcome: Mapped[str] = mapped_column(String(15), default="ok")  # ok|denied|error
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    correlation_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class AuditHead(Base):
    __tablename__ = "audit_head"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    last_hash: Mapped[str] = mapped_column(String(64), default="0" * 64)


# ───────────────────────── Documentos y memoria ─────────────────────────
class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = _pk()
    title: Mapped[str] = mapped_column(String(300), index=True)
    doc_type: Mapped[str] = mapped_column(String(40), default="document")
    classification: Mapped[str] = mapped_column(String(15), default="internal")  # public|internal|confidential
    folder: Mapped[str] = mapped_column(String(200), default="/")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True, index=True)
    client_id: Mapped[str | None] = mapped_column(ForeignKey("clients.id"), nullable=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    created_by_type: Mapped[str] = mapped_column(String(10), default="agent")
    created_by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version"),)
    id: Mapped[str] = _pk()
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    author_type: Mapped[str] = mapped_column(String(10), default="agent")
    author_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    change_note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class MemoryItem(Base):
    __tablename__ = "memory_items"
    id: Mapped[str] = _pk()
    tier: Mapped[str] = mapped_column(String(15), index=True)  # operational|knowledge|historical
    scope: Mapped[str] = mapped_column(String(15), default="company")  # company|department|project|agent
    scope_ref: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    source_type: Mapped[str] = mapped_column(String(20), default="agent")  # agent|user|document|system|web
    source_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    author_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    supersedes_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="active")  # active|superseded|obsolete
    locked: Mapped[bool] = mapped_column(Boolean, default=False)  # decisiones aprobadas: inmutables
    access_level: Mapped[str] = mapped_column(String(15), default="internal")
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    review_after: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_reviewed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


# ───────────────────────── CRM ─────────────────────────
class Client(Base):
    __tablename__ = "clients"
    id: Mapped[str] = _pk()
    name: Mapped[str] = mapped_column(String(200), index=True)
    industry: Mapped[str] = mapped_column(String(120), default="")
    website: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(15), default="lead")  # lead|active|inactive
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class Contact(Base):
    __tablename__ = "contacts"
    id: Mapped[str] = _pk()
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    role: Mapped[str] = mapped_column(String(120), default="")


class Opportunity(Base):
    __tablename__ = "opportunities"
    id: Mapped[str] = _pk()
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    stage: Mapped[str] = mapped_column(String(15), default="lead")  # lead|qualified|proposal|negotiation|won|lost
    value: Mapped[float] = mapped_column(Float, default=0.0)
    probability: Mapped[int] = mapped_column(Integer, default=10)
    owner_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id"), nullable=True)
    presale_project_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    delivery_project_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class Interaction(Base):
    __tablename__ = "interactions"
    id: Mapped[str] = _pk()
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), index=True)
    kind: Mapped[str] = mapped_column(String(15), default="note")  # email|call|meeting|note
    summary: Mapped[str] = mapped_column(Text)
    by_type: Mapped[str] = mapped_column(String(10), default="agent")
    by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    ts: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class Quote(Base):
    __tablename__ = "quotes"
    id: Mapped[str] = _pk()
    number: Mapped[str] = mapped_column(String(20), unique=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), index=True)
    opportunity_id: Mapped[str | None] = mapped_column(ForeignKey("opportunities.id"), nullable=True)
    items: Mapped[list] = mapped_column(JSON, default=list)
    cost_total: Mapped[float] = mapped_column(Float, default=0.0)
    price_total: Mapped[float] = mapped_column(Float, default=0.0)
    margin: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    status: Mapped[str] = mapped_column(String(15), default="draft")  # draft|sent|accepted|rejected
    document_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[str] = _pk()
    client_id: Mapped[str | None] = mapped_column(ForeignKey("clients.id"), nullable=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(10), default="medium")
    status: Mapped[str] = mapped_column(String(15), default="open")  # open|in_progress|resolved
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


# ───────────────────────── Finanzas ─────────────────────────
class FinanceEntry(Base):
    __tablename__ = "finance_entries"
    id: Mapped[str] = _pk()
    kind: Mapped[str] = mapped_column(String(10), index=True)  # income|expense|estimate
    category: Mapped[str] = mapped_column(String(60), default="general")
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True, index=True)
    client_id: Mapped[str | None] = mapped_column(ForeignKey("clients.id"), nullable=True)
    description: Mapped[str] = mapped_column(String(400), default="")
    entry_date: Mapped[dt.date] = mapped_column(Date, default=lambda: utcnow().date())
    source: Mapped[str] = mapped_column(String(15), default="manual")  # manual(oficial)|agent(estimación)|system
    approval_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_by: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


# ───────────────────────── Herramientas e infraestructura ─────────────────────────
class ToolDef(Base):
    __tablename__ = "tool_defs"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    action: Mapped[str] = mapped_column(String(60))
    connector: Mapped[str] = mapped_column(String(40), default="internal")
    input_schema: Mapped[dict] = mapped_column(JSON, default=dict)
    output_schema: Mapped[dict] = mapped_column(JSON, default=dict)
    limits: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class ToolExecution(Base):
    __tablename__ = "tool_executions"
    id: Mapped[str] = _pk()
    tool_key: Mapped[str] = mapped_column(String(60), index=True)
    agent_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    task_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    status: Mapped[str] = mapped_column(String(20))  # ok|error|denied|approval_required
    input: Mapped[dict] = mapped_column(JSON, default=dict)
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    ts: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    correlation_id: Mapped[str | None] = mapped_column(String(40), nullable=True)


class ResourceLock(Base):
    __tablename__ = "resource_locks"
    resource_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    holder: Mapped[str] = mapped_column(String(80))
    acquired_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[dt.datetime] = mapped_column(UTCDateTime)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[str] = _pk()
    kind: Mapped[str] = mapped_column(String(40), index=True)
    severity: Mapped[str] = mapped_column(String(10), default="warning")
    message: Mapped[str] = mapped_column(String(500))
    entity_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    dedupe_key: Mapped[str] = mapped_column(String(160), index=True)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open|ack|resolved
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    resolved_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)


class Outbound(Base):
    """Bandeja de salida: nada sale al exterior sin pasar por aquí (y por el motor de políticas)."""

    __tablename__ = "outbound_messages"
    id: Mapped[str] = _pk()
    channel: Mapped[str] = mapped_column(String(15), default="email")
    to_addr: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str] = mapped_column(String(300), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|sent|failed|not_configured
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    agent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON, default=dict)
    updated_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
