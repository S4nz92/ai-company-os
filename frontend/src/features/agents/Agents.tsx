import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { get, type Obj } from "../../api/client";
import { Badge, Empty, ErrorBox, Loading, StatusBadge, usd } from "../../components/ui";
import { AgentDrawer } from "./AgentDrawer";
import { TaskDrawer } from "../tasks/TaskDrawer";

export function AgentsPage() {
  const q = useQuery({ queryKey: ["agents"], queryFn: () => get<Obj[]>("/api/agents"), refetchInterval: 5000 });
  const [sel, setSel] = useState<string | null>(null);
  const [task, setTask] = useState<string | null>(null);
  const [dept, setDept] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const list = (q.data ?? []).filter((a) => !dept || a.department_key === dept);
  const depts = [...new Map((q.data ?? []).map((a) => [a.department_key, a.department_name])).entries()];
  return (
    <>
      <div className="page-head"><div><h1>Centro de agentes</h1><p>Ficha de cada agente: estado, tarea, modelo, rendimiento y costes reales.</p></div>
        <select style={{ width: 220 }} value={dept} onChange={(e) => setDept(e.target.value)} aria-label="Filtrar por departamento"><option value="">Todos los departamentos</option>{depts.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></div>
      {list.length === 0 ? <Empty title="Sin agentes" /> : (
        <div className="grid g3">
          {list.map((a) => (
            <div key={a.id} className="card flat list-item click" style={{ borderTop: `3px solid ${a.department_color}` }} onClick={() => setSel(a.id)} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setSel(a.id)}>
              <div className="row"><span style={{ fontSize: 30 }}>{a.avatar}</span><div><strong>{a.name}</strong><div className="small muted">{a.role_title}</div></div><span className="right"><StatusBadge s={a.status} /></span></div>
              <div className="small muted" style={{ margin: "8px 0", minHeight: 32 }}>{a.current_task ? `⌨ ${a.current_task.title}` : "Sin tarea en ejecución"}</div>
              <div className="row small"><Badge color="purple">{a.model ?? "sin modelo"}</Badge><Badge color="green">{a.tasks_completed} ✓</Badge>{a.tasks_open > 0 && <Badge color="blue">{a.tasks_open} abiertas</Badge>}<span className="right muted">{usd(a.cost_usd)}</span></div>
            </div>
          ))}
        </div>
      )}
      {sel && <AgentDrawer id={sel} onClose={() => setSel(null)} onOpenTask={setTask} />}
      {task && <TaskDrawer id={task} onClose={() => setTask(null)} />}
    </>
  );
}
