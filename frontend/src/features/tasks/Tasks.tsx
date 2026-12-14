import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { get, type Obj } from "../../api/client";
import { Badge, Empty, ErrorBox, Loading, PriorityBadge, STATUS_ES, StatusBadge, Tabs, fmtDay, tone } from "../../components/ui";
import { STATUS_ORDER } from "../../components/format";
import { TaskDrawer } from "./TaskDrawer";

export function KanbanBoard({ tasks, onOpen }: { tasks: Obj[]; onOpen: (id: string) => void }) {
  return (
    <div className="kanban" aria-label="Tablero Kanban">
      {STATUS_ORDER.map((s) => {
        const items = tasks.filter((t) => t.status === s);
        return (
          <div className="col" key={s} data-testid={`col-${s}`}>
            <h3><Badge color={tone(s)}>{STATUS_ES[s]}</Badge><span className="muted small">{items.length}</span></h3>
            {items.map((t) => (
              <div className="tcard" key={t.id} onClick={() => onOpen(t.id)} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && onOpen(t.id)}>
                <div className="t">{t.title}</div>
                <div className="row small"><span>{t.assignee_avatar} {t.assignee_name ?? "Sin asignar"}</span><span className="right"><PriorityBadge p={t.priority} /></span></div>
                <div className="row small muted" style={{ marginTop: 4 }}>{t.project_code}{t.due_date && <span>· 📅 {fmtDay(t.due_date)}</span>}{t.validation_passed === true && <span>· ✅</span>}{t.validation_passed === false && <span>· ❌</span>}</div>
              </div>
            ))}
            {items.length === 0 && <div className="faint small" style={{ padding: 8 }}>—</div>}
          </div>
        );
      })}
    </div>
  );
}

export function TasksPage() {
  const [view, setView] = useState("kanban");
  const [status, setStatus] = useState("");
  const [assignee, setAssignee] = useState("");
  const [text, setText] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const agents = useQuery({ queryKey: ["agents"], queryFn: () => get<Obj[]>("/api/agents") });
  const q = useQuery({ queryKey: ["tasks", status, assignee, text], queryFn: () => get<Obj[]>("/api/tasks", { status, assignee_key: assignee, q: text }), refetchInterval: 4000 });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const tasks = (q.data ?? []).filter((t) => t.status !== "cancelled" || status === "cancelled");
  return (
    <>
      <div className="page-head"><div><h1>Tareas</h1><p>El estado lo gobierna el backend: una tarea solo se completa con evidencias y validación de Calidad.</p></div>
        <div className="row"><input style={{ width: 200 }} placeholder="Buscar…" value={text} onChange={(e) => setText(e.target.value)} aria-label="Buscar tareas" />
          <select style={{ width: 170 }} value={assignee} onChange={(e) => setAssignee(e.target.value)} aria-label="Filtrar por agente"><option value="">Todos los agentes</option>{(agents.data ?? []).map((a) => <option key={a.key} value={a.key}>{a.name}</option>)}</select>
          <select style={{ width: 160 }} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filtrar por estado"><option value="">Todos los estados</option>{Object.keys(STATUS_ES).filter((s) => ["pending", "assigned", "in_execution", "in_review", "requires_approval", "blocked", "completed", "rejected", "cancelled"].includes(s)).map((s) => <option key={s} value={s}>{STATUS_ES[s]}</option>)}</select></div></div>
      <Tabs value={view} onChange={setView} tabs={[{ key: "kanban", label: "Kanban" }, { key: "list", label: "Listado" }]} />
      {tasks.length === 0 ? <Empty title="No hay tareas" hint="Crea un cliente o un objetivo y los agentes generarán las tareas." /> : view === "kanban" ? <KanbanBoard tasks={tasks} onOpen={setSel} /> : (
        <div className="table-wrap"><table><thead><tr><th>Tarea</th><th>Proyecto</th><th>Responsable</th><th>Estado</th><th>Prioridad</th><th>Objetivo</th><th>Intentos</th></tr></thead><tbody>
          {tasks.map((t) => <tr key={t.id} className="click" onClick={() => setSel(t.id)}><td>{t.title}</td><td>{t.project_code}</td><td>{t.assignee_avatar} {t.assignee_name}</td><td><StatusBadge s={t.status} /></td><td><PriorityBadge p={t.priority} /></td><td>{fmtDay(t.due_date)}</td><td>{t.attempts}</td></tr>)}
        </tbody></table></div>
      )}
      {sel && <TaskDrawer id={sel} onClose={() => setSel(null)} />}
    </>
  );
}
