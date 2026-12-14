import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { get, type Obj } from "../../api/client";
import { Dot, ErrorBox, Loading } from "../../components/ui";
import { AgentDrawer } from "../agents/AgentDrawer";
import { TaskDrawer } from "../tasks/TaskDrawer";

function Node({ n, onOpen }: { n: Obj; onOpen: (id: string) => void }) {
  return (
    <li>
      <div className="onode" style={{ ["--oc" as string]: n.department_color }} onClick={() => onOpen(n.id)} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && onOpen(n.id)}>
        <div className="a">{n.avatar}</div><div className="n">{n.name} <Dot s={n.status} /></div><div className="r">{n.role_title}</div><div className="r faint">{n.department_name}</div>
      </div>
      {n.children.length > 0 && <ul>{n.children.map((c: Obj) => <Node key={c.id} n={c} onOpen={onOpen} />)}</ul>}
    </li>
  );
}

export function OrgChartPage() {
  const q = useQuery({ queryKey: ["org"], queryFn: () => get("/api/org/chart"), refetchInterval: 8000 });
  const [sel, setSel] = useState<string | null>(null);
  const [task, setTask] = useState<string | null>(null);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  if (!q.data) return null;
  return (
    <>
      <div className="page-head"><div><h1>Organigrama</h1><p>Dirección, operaciones y departamentos. Calidad depende directamente de Dirección para garantizar su independencia.</p></div></div>
      <div className="card"><div className="org"><ul>{q.data.roots.map((r: Obj) => <Node key={r.id} n={r} onOpen={setSel} />)}</ul></div></div>
      {sel && <AgentDrawer id={sel} onClose={() => setSel(null)} onOpenTask={setTask} />}
      {task && <TaskDrawer id={task} onClose={() => setTask(null)} />}
    </>
  );
}
