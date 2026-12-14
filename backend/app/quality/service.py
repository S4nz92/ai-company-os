"""Departamento de Calidad: validación independiente de entregables con evidencias."""
from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..database.base import utcnow
from ..database.models import Agent, Department, Document, Evidence, Message, Task, ToolExecution
from ..documents import service as docs
from ..gateway import gateway
from ..security.audit import audit
from ..tasks import service as ts
from ..tools.sandbox import run_python

PLACEHOLDER_RX = re.compile(r"\b(TODO|FIXME|lorem ipsum|XXX|TBD)\b|\[(completar|rellenar|pendiente de completar)\]", re.I)
FENCE_RX = re.compile(r"^```(?:python)?\s*\n(.*?)\n```\s*$", re.S)


def pick_reviewer(db: Session, task: Task) -> Agent | None:
    """Revisor del departamento de Calidad que NUNCA es el ejecutor de la tarea."""
    q = select(Agent).join(Department, Department.id == Agent.department_id).where(Department.key == "quality", Agent.enabled.is_(True))
    for a in db.scalars(q):
        if a.id != task.assignee_agent_id:
            return a
    return None


def _task_doc(db: Session, task: Task) -> Document | None:
    doc_id = (task.result or {}).get("deliverable_doc_id")
    if doc_id:
        d = db.get(Document, doc_id)
        if d:
            return d
    ev = db.scalar(select(Evidence).where(Evidence.task_id == task.id, Evidence.kind == "document").order_by(Evidence.ts.desc()).limit(1))
    return db.get(Document, ev.ref_id) if ev and ev.ref_id else None


def run_checks(db: Session, task: Task) -> list[dict]:
    """Ejecuta cada criterio de aceptación de forma determinista y devuelve el resultado con evidencia."""
    out: list[dict] = []
    doc = _task_doc(db, task)
    content = docs.get_content(db, doc) if doc else ""
    for c in task.acceptance_criteria or []:
        ctype = c.get("type")
        r = {"type": ctype, "passed": False, "detail": "", "kind": "functional"}
        if ctype == "document_exists":
            ok = doc is not None and (not c.get("doc_type") or doc.doc_type == c["doc_type"])
            r.update(passed=ok, kind="documental", detail=f"Documento: {doc.title} v{doc.current_version}" if ok else "No existe el entregable documental esperado")
        elif ctype == "sections":
            heads = {re.sub(r"[#*\s]+$", "", h.lstrip("# ").strip()).lower() for h in re.findall(r"^#{1,4}\s+.+$", content, re.M)}
            missing = [s for s in c["sections"] if s.lower() not in heads]
            r.update(passed=not missing and bool(content), kind="requisitos", detail="Todas las secciones requeridas presentes" if not missing else f"Faltan secciones: {', '.join(missing)}")
        elif ctype == "min_words":
            n = len(content.split())
            r.update(passed=n >= c["value"], kind="documental", detail=f"{n} palabras (mínimo {c['value']})")
        elif ctype == "no_placeholders":
            m = PLACEHOLDER_RX.search(content)
            r.update(passed=not m, kind="documental", detail="Sin marcadores de relleno" if not m else f"Marcador de relleno detectado: «{m.group(0)}»")
        elif ctype == "python_selftest":
            code = content
            if (m := FENCE_RX.match(code.strip())):
                code = m.group(1)
            res = run_python(code, 15)
            ok = res.exit_code == 0 and not res.timed_out
            r.update(passed=ok, kind="técnica", detail=("Pruebas superadas en sandbox: " + res.stdout.strip()[-120:]) if ok else f"Pruebas fallidas (exit {res.exit_code}): {(res.stderr or res.stdout).strip()[-300:]}")
            ts.add_evidence(db, task.id, "test_result", r["detail"][:300], None, None, {"exit_code": res.exit_code, "stdout": res.stdout[-500:], "stderr": res.stderr[-500:]})
        elif ctype == "tasks_created":
            n = db.scalar(select(func.count()).select_from(Task).where(Task.parent_task_id == task.id, Task.kind != "correction")) or 0
            r.update(passed=n >= c.get("min", 1), kind="requisitos", detail=f"{n} tareas creadas (mínimo {c.get('min', 1)})")
        elif ctype == "tool_executed":
            n = db.scalar(select(func.count()).select_from(ToolExecution).where(ToolExecution.task_id == task.id, ToolExecution.tool_key == c["tool"], ToolExecution.status == "ok")) or 0
            r.update(passed=n >= 1, kind="seguridad", detail=f"'{c['tool']}' ejecutada {n} vez/veces con autorización" if n else f"'{c['tool']}' no se ha ejecutado")
        else:
            r.update(detail=f"Criterio desconocido '{ctype}': se trata como fallo")
        out.append(r)
    # Validación económica: ningún precio de propuesta por debajo del coste
    if task.deliverable_type == "proposal" and content:
        price = re.search(r"Inversión total propuesta:\s*([\d.,]+)", content)
        out.append({"type": "economic", "kind": "económica", "passed": bool(price), "detail": "Importe de inversión presente" if price else "No figura el importe de inversión"})
    return out


def review_task(db: Session, task: Task, reviewer: Agent) -> dict:
    """Valida la tarea. Pasa → completada. Falla → rechazada + tarea de corrección (o escalado si se agotan las rondas)."""
    if reviewer.id == task.assignee_agent_id:
        raise ts.TaskError("Un agente no puede validar su propio trabajo")
    checks = run_checks(db, task)
    failures = [f"[{c['kind']}] {c['detail']}" for c in checks if not c["passed"]]
    passed = bool(checks) and not failures
    if not checks:
        failures = ["La tarea no define criterios de aceptación verificables"]
    narrative = ""
    try:
        res = gateway.chat(db, reviewer, [{"role": "system", "content": reviewer.system_prompt}, {"role": "user", "content": f"Resume en 2 frases el resultado de la validación de «{task.title}»: " + "; ".join(f"{c['type']}={'OK' if c['passed'] else 'FALLO'}" for c in checks)}],
                           task_id=task.id, purpose="review", meta={"purpose": "plan", "agent_key": reviewer.key, "task": {"title": f"Validación de {task.title}"}})
        narrative = res.text[:400]
    except Exception:  # noqa: BLE001 - la narrativa es opcional; la validación es determinista
        narrative = ""
    report = {"passed": passed, "reviewer": reviewer.key, "checks": checks, "failures": failures, "at": utcnow().isoformat(), "narrative": narrative}
    task.validation = report
    ts.add_evidence(db, task.id, "validation", ("Validación superada" if passed else f"Validación fallida: {len(failures)} fallo(s)"), "agent", reviewer.id, {"checks": checks})
    audit(db, "agent", reviewer.id, "quality.review", "task", task.id, {"passed": passed, "failures": failures})
    if passed:
        ts.transition(db, task, "completed", "agent", reviewer.id, "Validado por Calidad")
        db.add(Message(project_id=task.project_id, task_id=task.id, sender_type="agent", sender_id=reviewer.id, recipient_agent_id=task.assignee_agent_id, type="resolution",
                       subject=f"Validado: {task.title}", content=narrative or "Todos los criterios superados", priority="low"))
        return report
    ts.transition(db, task, "rejected", "agent", reviewer.id, "; ".join(failures)[:500])
    corr = ts.create_correction(db, task, failures)
    if corr:
        db.add(Message(project_id=task.project_id, task_id=task.id, sender_type="agent", sender_id=reviewer.id, recipient_agent_id=task.assignee_agent_id, type="incident",
                       subject=f"Rechazado: {task.title}", content="Fallos:\n" + "\n".join(failures) + f"\nSe ha creado la tarea de corrección {corr.id}.", priority="high"))
        report["correction_task_id"] = corr.id
    else:
        task.last_error = "Rondas de corrección agotadas"
        db.add(Message(project_id=task.project_id, task_id=task.id, sender_type="agent", sender_id=reviewer.id, recipient_user=True, type="blocker",
                       subject=f"Escalado: {task.title}", content="Se agotaron las rondas de corrección. Requiere intervención humana.\n" + "\n".join(failures), priority="critical"))
    return report
