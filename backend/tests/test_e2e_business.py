"""Prueba integral empresarial: cliente nuevo → investigación → propuesta → aprobación → proyecto → ejecución → QA → corrección → entrega → rentabilidad."""
from sqlalchemy import select

from app.database.models import Approval, AuditLog, Document, LLMCall, Message, Outbound, Task


def _run(worker, timeout=60):
    assert worker.run_until_idle(timeout=timeout), "el worker no quedó inactivo a tiempo"


def test_full_client_flow(client, worker, db):
    # 1-2. Registrar cliente y lanzar preventa
    r = client.post("/api/workflows/client-onboarding", json={
        "company": "Panadería La Espiga", "contact_name": "Marta Gil", "contact_email": "marta@laespiga.example", "industry": "Alimentación",
        "need": "Web con pedidos online y programa de fidelización", "simulate_defect": True})
    assert r.status_code == 201, r.text
    ids = r.json()
    _run(worker)

    # Las tareas de preventa avanzan hasta el envío de la propuesta, que requiere aprobación
    tasks = {t["step_key"]: t for t in client.get("/api/tasks", params={"project_id": ids["project_id"]}).json()}
    for step in ("research", "needs", "costs", "proposal"):
        assert tasks[step]["status"] == "completed", (step, tasks[step]["status"])
    assert tasks["send"]["status"] == "requires_approval"
    assert db.scalar(select(Outbound.id)) is None, "no debe haberse enviado nada sin aprobación"

    # 6. Solicitud de aprobación: específica y con contexto
    aps = client.get("/api/approvals", params={"status": "pending"}).json()
    assert len(aps) == 1
    ap = aps[0]
    assert ap["action_key"] == "send_proposal" and ap["level"] == 2
    assert "marta@laespiga.example" in ap["description"]
    assert ap["requester_name"]

    # El propietario aprueba → la tarea se reanuda y se envía (se registra en bandeja de salida)
    r = client.post(f"/api/approvals/{ap['id']}/resolve", json={"decision": "approve", "note": "OK"})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    _run(worker)
    t_send = client.get(f"/api/tasks/{tasks['send']['id']}").json()
    assert t_send["status"] == "completed", t_send["status"]
    assert t_send["validation"]["passed"] is True
    assert db.scalar(select(Approval).where(Approval.id == ap["id"])).status == "consumed"
    ob = db.scalars(select(Outbound)).all()
    assert len(ob) == 1 and ob[0].to_addr == "marta@laespiga.example" and ob[0].status == "not_configured"  # sin SMTP: honesto
    assert client.get(f"/api/projects/{ids['project_id']}").json()["status"] == "completed"

    # 7. Cliente acepta → proyecto de entrega + planificación por el PM
    r = client.patch(f"/api/crm/opportunities/{ids['opportunity_id']}", json={"stage": "won"})
    assert r.status_code == 200, r.text
    delivery = r.json()["workflow"]["project_id"]
    # Contabilidad oficial: el propietario registra la factura emitida
    assert client.post("/api/finance/entries", json={"kind": "income", "amount": 6000, "description": "Factura 2026-001", "project_id": delivery}).status_code == 201
    _run(worker, 120)

    # 8-13. Distribución, ejecución, auditoría y corrección
    dtasks = client.get("/api/tasks", params={"project_id": delivery}).json()
    by_ref = {t["step_key"]: t for t in dtasks if t["kind"] != "correction"}
    assert {"design", "dev", "mkt", "sup", "adm", "rep", "fin"} <= set(by_ref), set(by_ref)
    assert by_ref["dev"]["status"] == "rejected", "el defecto inyectado debe haber sido detectado por Calidad"
    corrections = [t for t in dtasks if t["kind"] == "correction"]
    assert len(corrections) == 1 and corrections[0]["status"] == "completed" and corrections[0]["assignee_key"] == "dev_lead"
    dev_detail = client.get(f"/api/tasks/{by_ref['dev']['id']}").json()
    assert dev_detail["validation"]["passed"] is False
    assert any("fallidas" in f.lower() for f in dev_detail["validation"]["failures"])
    for k in ("design", "mkt", "sup", "adm", "rep", "fin"):
        assert by_ref[k]["status"] == "completed", (k, by_ref[k]["status"])
        assert by_ref[k]["validation_passed"] is True

    # Independencia de Calidad: nadie validó su propio trabajo
    for t in db.scalars(select(Task).where(Task.status == "completed")):
        if t.validation:
            assert t.validation["reviewer"] != (t.assignee.key if t.assignee else None)

    # 14-15. Entrega y rentabilidad con cifras reales
    p = client.get(f"/api/projects/{delivery}").json()
    assert p["status"] == "completed" and p["progress"]["percent"] == 100
    fin = client.get(f"/api/finance/projects/{delivery}").json()
    assert fin["income"] == 6000 and fin["has_official_income"] and fin["profit"] <= 6000
    assert any(d["doc_type"] == "profitability_report" for d in p["documents"])
    assert any(d["doc_type"] == "delivery_report" for d in p["documents"])
    notif = client.get("/api/messages", params={"to_user": True}).json()
    assert any("Proyecto completado" in m["subject"] for m in notif)

    # Trazabilidad: auditoría íntegra y llamadas LLM registradas
    assert client.get("/api/audit/verify").json()["valid"] is True
    assert db.scalar(select(LLMCall.id)) is not None
    assert client.get("/api/monitoring/overview").json()["tasks"]["by_status"].get("completed", 0) >= 12
