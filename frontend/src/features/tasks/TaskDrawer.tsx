import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post, type Obj } from "../../api/client";
import { Badge, Drawer, Empty, ErrorBox, Loading, PriorityBadge, StatusBadge, Tabs, ago, fmtDate, usd, useToast } from "../../components/ui";
import { useAuth, isManager } from "../auth/AuthContext";
import { Link } from "react-router-dom";

const CRIT: Record<string, string> = { document_exists: "Existe el entregable", sections: "Secciones requeridas", min_words: "Extensión mínima", no_placeholders: "Sin marcadores de relleno", python_selftest: "Pruebas automáticas (sandbox)", tasks_created: "Tareas creadas", tool_executed: "Herramienta ejecutada con autorización" };

export function TaskDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const [tab, setTab] = useState("resumen");
  const [note, setNote] = useState("");
  const { user } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["task", id], queryFn: () => get(`/api/tasks/${id}`), refetchInterval: 3000 });
  const act = useMutation({
    mutationFn: (b: Obj) => post(`/api/tasks/${id}/actions`, b),
    onSuccess: () => { toast("Hecho", "success"); setNote(""); qc.invalidateQueries(); },
    onError: (e: Error) => toast(e.message, "error"),
  });
  const t = q.data;
  return (
    <Drawer title={t ? t.title : "Tarea"} onClose={onClose}>
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {t && (
        <div className="stack">
          <div className="row"><StatusBadge s={t.status} /><PriorityBadge p={t.priority} /><Badge color="purple">{t.kind}</Badge>{t.project_code && <Link to={`/projects/${t.project_id}`} onClick={onClose}><Badge color="blue">{t.project_code}</Badge></Link>}
            {t.assignee_name && <Badge>{t.assignee_avatar} {t.assignee_name}</Badge>}</div>
          {t.last_error && <div className="err">{t.last_error}</div>}
          <Tabs value={tab} onChange={setTab} tabs={[{ key: "resumen", label: "Resumen" }, { key: "calidad", label: `Validación${t.validation?.passed === false ? " ✗" : t.validation?.passed ? " ✓" : ""}` }, { key: "evidencias", label: `Evidencias (${t.evidence.length})` }, { key: "historial", label: "Historial" }, { key: "herramientas", label: `Herramientas (${t.tool_executions.length})` }]} />
          {tab === "resumen" && (
            <div className="stack">
              <div className="kv"><div>Descripción</div><div>{t.description || "—"}</div><div>Entregable</div><div>{t.deliverable_type ?? "—"}</div><div>Fecha objetivo</div><div>{fmtDate(t.due_date)}</div><div>Creada</div><div>{fmtDate(t.created_at)}</div><div>Finalizada</div><div>{fmtDate(t.completed_at)}</div><div>Intentos</div><div>{t.attempts}/{t.max_attempts}{t.correction_round > 0 ? ` · corrección ${t.correction_round}` : ""}</div><div>Coste IA</div><div>{usd(t.llm.cost_usd)} · {t.llm.calls} llamadas · {t.llm.tokens} tokens</div></div>
              {t.requirements?.length > 0 && <div><h3>Requisitos</h3><ul>{t.requirements.map((r: string) => <li key={r}>{r}</li>)}</ul></div>}
              {t.result?.summary && <div><h3>Resultado del agente</h3><p className="muted">{t.result.summary}</p></div>}
              <div><h3>Dependencias</h3>{t.dependencies.length === 0 ? <span className="muted small">Ninguna</span> : t.dependencies.map((d: Obj) => <div key={d.id} className="row small"><StatusBadge s={d.status} />{d.title}</div>)}</div>
              {t.dependents.length > 0 && <div><h3>Desbloquea</h3>{t.dependents.map((d: Obj) => <div key={d.id} className="row small"><StatusBadge s={d.status} />{d.title}</div>)}</div>}
              {t.approvals.length > 0 && <div><h3>Aprobaciones</h3>{t.approvals.map((a: Obj) => <div key={a.id} className="row small"><Badge color={a.status === "approved" || a.status === "consumed" ? "green" : a.status === "pending" ? "amber" : "red"}>{a.status}</Badge>{a.description}</div>)}</div>}
              {t.feedback?.length > 0 && <div><h3>Comentarios y correcciones</h3>{t.feedback.map((f: Obj, i: number) => <div key={i} className="list-item small"><strong>{f.from}</strong>: {f.text}</div>)}</div>}
              {isManager(user) && (
                <div className="card flat stack">
                  <h3>Acciones</h3>
                  <textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Comentario o motivo…" aria-label="Comentario" />
                  <div className="row">
                    <button className="btn sm" disabled={!note || act.isPending} onClick={() => act.mutate({ action: "comment", note })}>Comentar al agente</button>
                    {["blocked", "rejected"].includes(t.status) && <button className="btn warn sm" onClick={() => act.mutate({ action: "retry", note })}>Reintentar</button>}
                    {!["completed", "cancelled"].includes(t.status) && <button className="btn bad sm" onClick={() => act.mutate({ action: "cancel", note })}>Cancelar tarea</button>}
                  </div>
                </div>
              )}
            </div>
          )}
          {tab === "calidad" && (
            <div className="stack">
              <h3>Criterios de aceptación</h3>
              {(t.validation?.checks ?? []).length === 0 ? (
                <><Empty title="Aún sin validar" hint="Calidad valida el entregable cuando el agente lo envía a revisión." />{t.acceptance_criteria.map((c: Obj, i: number) => <div key={i} className="list-item small">○ {CRIT[c.type] ?? c.type}</div>)}</>
              ) : (
                <>
                  <div className="row"><Badge color={t.validation.passed ? "green" : "red"}>{t.validation.passed ? "Validación superada" : "Validación fallida"}</Badge><span className="small muted">Revisor: {t.validation.reviewer} · {fmtDate(t.validation.at)}</span></div>
                  {t.validation.checks.map((c: Obj, i: number) => <div key={i} className="list-item"><div className="row">{c.passed ? "✅" : "❌"}<strong>{CRIT[c.type] ?? c.type}</strong><Badge>{c.kind}</Badge></div><div className="small muted">{c.detail}</div></div>)}
                </>
              )}
            </div>
          )}
          {tab === "evidencias" && (t.evidence.length === 0 ? <Empty title="Sin evidencias" hint="Una tarea no puede completarse sin evidencias verificables." /> : <div className="stack">{t.evidence.map((e: Obj) => <div key={e.id} className="list-item"><div className="row"><Badge color="cyan">{e.kind}</Badge><span>{e.summary}</span><span className="right small muted">{ago(e.ts)}</span></div></div>)}</div>)}
          {tab === "historial" && <div className="timeline">{t.events.map((e: Obj) => <div key={e.id}><div><strong>{e.event}</strong> <span className="muted small">{e.actor_type}</span></div>{e.data?.reason && <div className="small muted">{e.data.reason}</div>}{e.data?.plan && <div className="small muted">{e.data.plan}</div>}<div className="faint small">{fmtDate(e.ts)}</div></div>)}</div>}
          {tab === "herramientas" && (t.tool_executions.length === 0 ? <Empty title="Sin herramientas utilizadas" /> : <div className="table-wrap"><table><thead><tr><th>Herramienta</th><th>Estado</th><th>ms</th><th>Detalle</th></tr></thead><tbody>{t.tool_executions.map((e: Obj) => <tr key={e.id}><td>{e.tool_key}</td><td><Badge color={e.status === "ok" ? "green" : e.status === "approval_required" ? "amber" : "red"}>{e.status}</Badge></td><td>{e.duration_ms}</td><td className="small muted">{e.error ?? ""}</td></tr>)}</tbody></table></div>)}
        </div>
      )}
    </Drawer>
  );
}
