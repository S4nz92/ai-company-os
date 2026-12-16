import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, patch, post, type Obj } from "../../api/client";
import { Badge, Card, Empty, ErrorBox, Loading, Modal, PriorityBadge, StatusBadge, Tabs, fmtDay, money, useToast, usd } from "../../components/ui";
import { KanbanBoard } from "../tasks/Tasks";
import { TaskDrawer } from "../tasks/TaskDrawer";
import { useAuth, isManager } from "../auth/AuthContext";

export function ProjectsPage() {
  const { user } = useAuth();
  const [creating, setCreating] = useState(false);
  const q = useQuery({ queryKey: ["projects"], queryFn: () => get<Obj[]>("/api/projects"), refetchInterval: 5000 });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <>
      <div className="page-head"><div><h1>Proyectos</h1><p>Progreso, presupuesto y riesgos de cada proyecto.</p></div>{isManager(user) && <button className="btn primary" onClick={() => setCreating(true)}>+ Nuevo proyecto</button>}</div>
      {(q.data ?? []).length === 0 ? <Empty title="Aún no hay proyectos" hint="Registra un cliente nuevo o define un objetivo para la dirección." /> : (
        <div className="grid g3">
          {(q.data ?? []).map((p) => (
            <Link to={`/projects/${p.id}`} key={p.id} style={{ color: "inherit" }}>
              <div className="card list-item click">
                <div className="row between"><strong>{p.code}</strong><StatusBadge s={p.status} /></div>
                <h3 style={{ margin: "6px 0", fontSize: 15 }}>{p.name}</h3>
                <div className="row small muted"><Badge color="purple">{p.kind}</Badge><PriorityBadge p={p.priority} />{p.client_name && <span>{p.client_name}</span>}</div>
                <div className="progress" style={{ margin: "12px 0 6px" }}><i style={{ width: `${p.progress.percent}%` }} /></div>
                <div className="row between small muted"><span>{p.progress.done}/{p.progress.total} tareas · {p.progress.percent}%</span><span>Entrega {fmtDay(p.target_date)}</span></div>
                <div className="small muted" style={{ marginTop: 4 }}>Responsable: {p.owner_name ?? "—"} · IA: {usd(p.spent.ai_cost_usd)}</div>
              </div>
            </Link>
          ))}
        </div>
      )}
      {creating && <NewProject onClose={() => setCreating(false)} />}
    </>
  );
}

function NewProject({ onClose }: { onClose: () => void }) {
  const [f, setF] = useState({ name: "", description: "", priority: "medium", budget: 0, target_days: 14 });
  const qc = useQueryClient();
  const toast = useToast();
  const m = useMutation({ mutationFn: () => post("/api/projects", f), onSuccess: () => { toast("Proyecto creado", "success"); qc.invalidateQueries({ queryKey: ["projects"] }); onClose(); }, onError: (e: Error) => toast(e.message, "error") });
  return (
    <Modal title="Nuevo proyecto" onClose={onClose}>
      <form className="form" onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
        <label>Nombre<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /></label>
        <label>Descripción<textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        <div className="two"><label>Prioridad<select value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })}><option value="low">Baja</option><option value="medium">Media</option><option value="high">Alta</option><option value="critical">Crítica</option></select></label>
          <label>Presupuesto (EUR)<input type="number" min={0} value={f.budget} onChange={(e) => setF({ ...f, budget: Number(e.target.value) })} /></label></div>
        <div className="row"><button className="btn primary" disabled={m.isPending}>Crear</button><button type="button" className="btn" onClick={onClose}>Cancelar</button></div>
      </form>
    </Modal>
  );
}

export function DependencyGraph({ tasks, deps, onOpen }: { tasks: Obj[]; deps: { task_id: string; depends_on: string }[]; onOpen: (id: string) => void }) {
  const level: Record<string, number> = {};
  const parents = (id: string) => deps.filter((d) => d.task_id === id).map((d) => d.depends_on);
  const lv = (id: string, seen: Set<string> = new Set()): number => { if (id in level) return level[id]; if (seen.has(id)) return 0; seen.add(id); const p = parents(id); level[id] = p.length ? 1 + Math.max(...p.map((x) => lv(x, seen))) : 0; return level[id]; };
  tasks.forEach((t) => lv(t.id));
  const cols: Obj[][] = [];
  tasks.forEach((t) => { (cols[level[t.id]] ??= []).push(t); });
  const W = 190, H = 54, GX = 60, GY = 16;
  const pos: Record<string, { x: number; y: number }> = {};
  cols.forEach((c, ci) => c.forEach((t, ri) => { pos[t.id] = { x: ci * (W + GX) + 10, y: ri * (H + GY) + 10 }; }));
  const width = cols.length * (W + GX) + 20, height = Math.max(...cols.map((c) => c.length), 1) * (H + GY) + 20;
  const col: Record<string, string> = { completed: "#34d399", in_execution: "#22d3ee", requires_approval: "#fbbf24", blocked: "#f87171", rejected: "#fb7185", in_review: "#a78bfa", assigned: "#6ea8ff", pending: "#64748b", cancelled: "#475569" };
  return (
    <div className="graph"><svg width={width} height={height} role="img" aria-label="Grafo de dependencias">
      <defs><marker id="arr" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#5d6a9a" /></marker></defs>
      {deps.map((d, i) => { const a = pos[d.depends_on], b = pos[d.task_id]; if (!a || !b) return null; return <path key={i} d={`M${a.x + W},${a.y + H / 2} C${a.x + W + 30},${a.y + H / 2} ${b.x - 30},${b.y + H / 2} ${b.x},${b.y + H / 2}`} stroke="#5d6a9a" fill="none" markerEnd="url(#arr)" />; })}
      {tasks.map((t) => (
        <g key={t.id} transform={`translate(${pos[t.id].x},${pos[t.id].y})`} style={{ cursor: "pointer" }} onClick={() => onOpen(t.id)}>
          <rect width={W} height={H} rx={10} style={{ fill: "var(--panel)" }} stroke={col[t.status] ?? "#475569"} strokeWidth={2} />
          <text x={10} y={22} style={{ fill: "var(--text)" }} fontSize={11} fontWeight={600}>{t.title.length > 27 ? t.title.slice(0, 26) + "…" : t.title}</text>
          <text x={10} y={40} style={{ fill: "var(--muted)" }} fontSize={10}>{t.assignee_avatar} {t.assignee_name} · {t.status}</text>
        </g>
      ))}
    </svg></div>
  );
}

export function ProjectDetailPage() {
  const { id } = useParams();
  const [tab, setTab] = useState("tareas");
  const [task, setTask] = useState<string | null>(null);
  const [doc, setDoc] = useState<string | null>(null);
  const { user } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["project", id], queryFn: () => get(`/api/projects/${id}`), refetchInterval: 4000 });
  const setStatus = useMutation({ mutationFn: (status: string) => patch(`/api/projects/${id}`, { status }), onSuccess: () => { qc.invalidateQueries(); toast("Proyecto actualizado", "success"); }, onError: (e: Error) => toast(e.message, "error") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const p = q.data as Obj;
  const visible = (p.tasks as Obj[]).filter((t) => t.status !== "cancelled");
  return (
    <>
      <div className="page-head"><div><div className="small muted"><Link to="/projects">← Proyectos</Link></div><h1>{p.code} · {p.name}</h1><p>{p.description}</p></div>
        <div className="row"><StatusBadge s={p.status} /><PriorityBadge p={p.priority} />{isManager(user) && p.status === "active" && <button className="btn sm warn" onClick={() => setStatus.mutate("on_hold")}>Pausar</button>}{isManager(user) && p.status === "on_hold" && <button className="btn sm" onClick={() => setStatus.mutate("active")}>Reanudar</button>}{isManager(user) && !["completed", "cancelled"].includes(p.status) && <button className="btn sm bad" onClick={() => confirm("¿Cancelar el proyecto y todas sus tareas abiertas?") && setStatus.mutate("cancelled")}>Cancelar</button>}</div></div>
      <div className="grid g4" style={{ marginBottom: 14 }}>
        <div className="card stat"><div className="label">Progreso</div><div className="value">{p.progress.percent}%</div><div className="progress"><i style={{ width: `${p.progress.percent}%` }} /></div><div className="sub">{p.progress.done} de {p.progress.total} tareas</div></div>
        <div className="card stat"><div className="label">Presupuesto interno</div><div className="value">{money(p.budget, p.currency)}</div><div className="sub">Gastos {money(p.spent.expenses)} · IA {usd(p.spent.ai_cost_usd)}</div></div>
        <div className="card stat"><div className="label">Ingresos registrados</div><div className="value">{money(p.spent.income)}</div><div className="sub">Contabilidad oficial</div></div>
        <div className="card stat"><div className="label">Fechas</div><div className="value" style={{ fontSize: 16 }}>{fmtDay(p.start_date)} → {fmtDay(p.target_date)}</div><div className="sub">Responsable: {p.owner_name ?? "—"}</div></div>
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "tareas", label: `Tareas (${visible.length})` }, { key: "grafo", label: "Dependencias" }, { key: "entregables", label: `Entregables (${p.documents.length})` }, { key: "calendario", label: "Calendario" }, { key: "riesgos", label: "Riesgos y objetivos" }]} />
      {tab === "tareas" && (visible.length === 0 ? <Empty title="Sin tareas todavía" hint="El responsable del proyecto las creará al planificarlo." /> : <KanbanBoard tasks={visible} onOpen={setTask} />)}
      {tab === "grafo" && (visible.length === 0 ? <Empty title="Sin tareas" /> : <DependencyGraph tasks={visible} deps={p.dependencies} onOpen={setTask} />)}
      {tab === "entregables" && (p.documents.length === 0 ? <Empty title="Aún no hay entregables" /> : <div className="table-wrap"><table><thead><tr><th>Documento</th><th>Tipo</th><th>Versión</th><th>Actualizado</th></tr></thead><tbody>{p.documents.map((d: Obj) => <tr key={d.id} className="click" onClick={() => setDoc(d.id)}><td>{d.title}</td><td><Badge>{d.doc_type}</Badge></td><td>v{d.current_version}</td><td>{fmtDay(d.updated_at)}</td></tr>)}</tbody></table></div>)}
      {tab === "calendario" && (visible.filter((t) => t.due_date).length === 0 ? <Empty title="Sin fechas objetivo" /> : <div className="timeline">{[...visible].filter((t) => t.due_date).sort((a, b) => a.due_date.localeCompare(b.due_date)).map((t) => <div key={t.id}><strong>{fmtDay(t.due_date)}</strong> · {t.title} <StatusBadge s={t.status} /></div>)}</div>)}
      {tab === "riesgos" && (
        <div className="grid g2"><Card title="Objetivos">{p.objectives.length ? <ul>{p.objectives.map((o: string) => <li key={o}>{o}</li>)}</ul> : <span className="muted">Sin objetivos</span>}</Card>
          <Card title="Riesgos">{p.risks.length ? p.risks.map((r: Obj, i: number) => <div key={i} className="list-item" style={{ marginBottom: 8 }}><Badge color={r.severity === "high" ? "red" : "amber"}>{r.severity}</Badge> <strong>{r.title}</strong><div className="small muted">Mitigación: {r.mitigation}</div></div>) : <span className="muted">Sin riesgos registrados</span>}</Card></div>
      )}
      {task && <TaskDrawer id={task} onClose={() => setTask(null)} />}
      {doc && <DocPreview id={doc} onClose={() => setDoc(null)} />}
    </>
  );
}

import { Drawer, Markdown } from "../../components/ui";
function DocPreview({ id, onClose }: { id: string; onClose: () => void }) {
  const q = useQuery({ queryKey: ["doc", id], queryFn: () => get(`/api/documents/${id}`) });
  return <Drawer title={q.data?.title ?? "Documento"} onClose={onClose}>{q.isLoading ? <Loading /> : q.data?.doc_type === "code" ? <pre>{q.data.content}</pre> : <Markdown text={q.data?.content ?? ""} />}</Drawer>;
}
