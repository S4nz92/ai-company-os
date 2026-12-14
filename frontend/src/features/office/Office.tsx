import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { get, type Obj } from "../../api/client";
import { Badge, Card, ErrorBox, Loading, ago } from "../../components/ui";
import { DEPT_ORDER, MSG_TYPES, humanAction } from "../../components/format";
import { AgentDrawer } from "../agents/AgentDrawer";
import { TaskDrawer } from "../tasks/TaskDrawer";

const SPAN: Record<string, string> = { direction: "span-4", operations: "span-4", quality: "span-4", research: "span-3", strategy: "span-3", development: "span-3", design: "span-3", marketing: "span-3", sales: "span-3", finance: "span-3", administration: "span-3", support: "span-3" };

function Seat({ a, onOpen }: { a: Obj; onOpen: () => void }) {
  const recentMsg = a.last_message && Date.now() - new Date(a.last_message.ts).getTime() < 25000;
  let bubble: { text: string; cls: string } | null = null;
  if (a.status === "working" && a.task) bubble = { text: `⌨ ${a.task.title}`, cls: "" };
  else if (a.status === "waiting_approval" || a.pending_approvals > 0) bubble = { text: `⏳ Espera tu aprobación${a.task ? `: ${a.task.title}` : ""}`, cls: "warn" };
  else if (a.status === "blocked") bubble = { text: "⛔ Bloqueado: revisa la tarea", cls: "bad" };
  else if (recentMsg) bubble = { text: `✉ ${a.last_message.subject}`, cls: "msg" };
  const on = a.status === "working";
  return (
    <div className="seat" onClick={onOpen} role="button" tabIndex={0} aria-label={`${a.name}, ${a.role_title}, ${a.status}`} onKeyDown={(e) => e.key === "Enter" && onOpen()}>
      {bubble && <div className={`bubble ${bubble.cls}`}>{bubble.text}</div>}
      <div className={`avatar ${a.status}`}>{a.avatar}</div>
      <div className="desk"><div className={`monitor ${on ? "on" : ""}`} /></div>
      {a.queued > 0 && <span className="q"><Badge color="blue" title="Tareas en cola">{a.queued} en cola</Badge></span>}
      <div className="nm">{a.name}</div>
      <div className="rl">{a.role_title}</div>
    </div>
  );
}

export function OfficePage() {
  const [agentId, setAgentId] = useState<string | null>(null);
  const [taskId, setTaskId] = useState<string | null>(null);
  const live = useQuery({ queryKey: ["office"], queryFn: () => get("/api/office/live"), refetchInterval: 2500 });
  const depts = useQuery({ queryKey: ["departments"], queryFn: () => get<Obj[]>("/api/departments") });
  const ov = useQuery({ queryKey: ["overview"], queryFn: () => get("/api/monitoring/overview"), refetchInterval: 5000 });
  const msgs = useQuery({ queryKey: ["messages", "office"], queryFn: () => get<Obj[]>("/api/messages", { limit: 8 }), refetchInterval: 4000 });
  if (live.isLoading || depts.isLoading) return <Loading label="Abriendo la oficina…" />;
  if (live.error) return <ErrorBox error={live.error} />;
  const agents: Obj[] = live.data?.agents ?? [];
  const by = (k: string) => agents.filter((a) => a.department_key === k);
  const count = (s: string) => agents.filter((a) => a.status === s).length;
  const D = (k: string) => depts.data?.find((d) => d.key === k);
  const pend = ov.data?.approvals_pending ?? 0;
  return (
    <>
      <div className="page-head">
        <div><h1>Oficina</h1><p>La empresa en tiempo real: cada puesto muestra qué agente trabaja, en qué y cuándo necesita tu decisión.</p></div>
        <div className="row">
          <Badge color="green">{count("working")} trabajando</Badge><Badge color="gray">{count("idle")} libres</Badge>
          <Badge color="amber">{count("waiting_approval")} esperan aprobación</Badge><Badge color="red">{count("blocked")} bloqueados</Badge>
          {pend > 0 && <Link to="/approvals" className="btn warn sm">🔔 {pend} aprobación(es) pendiente(s)</Link>}
        </div>
      </div>
      <div className="office-layout">
        <div className="floor" aria-label="Plano de la oficina">
          {DEPT_ORDER.map((k) => {
            const d = D(k);
            const list = by(k);
            if (!d) return null;
            const busy = list.filter((a) => a.status === "working").length;
            return (
              <div key={k} className={`room ${SPAN[k]}`} style={{ ["--roomc" as string]: d.color }}>
                <div className="rname">{d.name}{busy > 0 && <Badge color="green">{busy} activo</Badge>}</div>
                <div className="desks">{list.map((a) => <Seat key={a.id} a={a} onOpen={() => setAgentId(a.id)} />)}</div>
              </div>
            );
          })}
          <div className="room span-9" style={{ ["--roomc" as string]: "#8b7bff", gridColumn: "span 9" }}>
            <div className="rname">Sala de reuniones · mensajes entre agentes</div>
            {(msgs.data ?? []).length === 0 ? <div className="muted small">Todavía no hay comunicación. Inicia un cliente o un objetivo para ver colaborar a los agentes.</div> : (
              <div className="stack">{(msgs.data ?? []).slice(0, 5).map((m) => (
                <div key={m.id} className="list-item row small">
                  <span style={{ fontSize: 18 }}>{m.sender_avatar ?? "⚙"}</span><strong>{m.sender_name}</strong><span className="faint">→</span><strong>{m.recipient_name ?? "todos"}</strong>
                  <Badge color={m.type === "incident" || m.type === "blocker" ? "red" : "blue"}>{MSG_TYPES[m.type] ?? m.type}</Badge><span className="muted">{m.subject}</span><span className="right faint">{ago(m.created_at)}</span>
                </div>))}</div>
            )}
          </div>
        </div>
        <aside className="stack">
          <Card title="Actividad en vivo">
            {(ov.data?.activity ?? []).length === 0 ? <div className="muted small">Sin actividad todavía.</div> : (
              <div className="feed">{(ov.data?.activity ?? []).map((x: Obj) => (
                <div className="item" key={x.seq}><strong>{x.actor}</strong> {humanAction(x.action)} {x.outcome !== "ok" && <Badge color="red">{x.outcome}</Badge>}<div className="faint">{ago(x.ts)}</div></div>))}</div>
            )}
          </Card>
          <Card title="Leyenda" className="flat">
            <div className="legend"><span><span className="dot working" /> trabajando</span><span><span className="dot idle" /> libre</span><span><span className="dot waiting_approval" /> espera aprobación</span><span><span className="dot blocked" /> bloqueado</span></div>
          </Card>
        </aside>
      </div>
      {agentId && <AgentDrawer id={agentId} onClose={() => setAgentId(null)} onOpenTask={setTaskId} />}
      {taskId && <TaskDrawer id={taskId} onClose={() => setTaskId(null)} />}
    </>
  );
}
