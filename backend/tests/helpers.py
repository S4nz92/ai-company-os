from sqlalchemy import select

from app.database.models import Agent, Project, Task, User
from app.projects import service as proj
from app.tasks import service as ts
from app.tools.registry import ToolContext, execute


def agent(db, key):
    return db.scalar(select(Agent).where(Agent.key == key))


def owner(db):
    return db.scalar(select(User).where(User.role == "owner"))


def make_task(db, assignee_key="finance_lead", title="Tarea de prueba", project=None, **kw):
    project = project or proj.create_project(db, "Proyecto de prueba")
    t = ts.create_task(db, project, title, assignee=agent(db, assignee_key), **kw)
    db.commit()
    return t


def call(db, agent_key, tool, args, task=None):
    ctx = ToolContext(db, agent(db, agent_key), task)
    out = execute(ctx, tool, args)
    db.commit()
    return out
