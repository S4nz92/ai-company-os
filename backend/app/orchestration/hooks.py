"""Reacciones a eventos del ciclo de vida de tareas."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..database.models import Project, Task


def on_task_completed(db: Session, task: Task) -> None:
    from ..projects.service import check_completion

    project = db.get(Project, task.project_id)
    if project:
        check_completion(db, project)
    # si era una corrección, la tarea original queda resuelta por ella
    if task.kind == "correction" and task.parent_task_id:
        orig = db.get(Task, task.parent_task_id)
        if orig and orig.status == "rejected":
            from ..tasks.service import record_event

            record_event(db, orig, "resolved_by_correction", "system", None, {"correction_id": task.id})
            if project:
                db.flush()
                check_completion(db, project)
