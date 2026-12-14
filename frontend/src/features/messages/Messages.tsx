import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post, type Obj } from "../../api/client";
import { Badge, Card, Empty, ErrorBox, Loading, Tabs, ago, useToast } from "../../components/ui";
import { MSG_TYPES } from "../../components/format";
import { useAuth, isManager } from "../auth/AuthContext";

export function MessagesPage() {
  const [tab, setTab] = useState("all");
  const { user } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState({ to_agent_key: "pm", subject: "", content: "" });
  const type = { all: undefined, incidents: "incident,blocker", owner: undefined }[tab];
  const q = useQuery({ queryKey: ["messages", tab], queryFn: () => get<Obj[]>("/api/messages", { type, to_user: tab === "owner" ? true : undefined, limit: 150 }), refetchInterval: 4000 });
  const agents = useQuery({ queryKey: ["agents"], queryFn: () => get<Obj[]>("/api/agents") });
  const alerts = useQuery({ queryKey: ["alerts", "all"], queryFn: () => get<Obj[]>("/api/alerts", { status: "open,ack" }), refetchInterval: 8000 });
  const send = useMutation({ mutationFn: () => post("/api/messages", { ...f, type: "info_request" }), onSuccess: () => { toast("Mensaje enviado", "success"); setF({ ...f, subject: "", content: "" }); qc.invalidateQueries({ queryKey: ["messages"] }); }, onError: (e: Error) => toast(e.message, "error") });
  const ack = useMutation({ mutationFn: (id: string) => post(`/api/alerts/${id}/ack`), onSuccess: () => qc.invalidateQueries({ queryKey: ["alerts"] }) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <>
      <div className="page-head"><div><h1>Comunicación</h1><p>Mensajes estructurados entre agentes, incidencias y notificaciones para ti.</p></div></div>
      <div className="grid g2" style={{ gridTemplateColumns: "2fr 1fr" }}>
        <div>
          <Tabs value={tab} onChange={setTab} tabs={[{ key: "all", label: "Todos" }, { key: "incidents", label: "Incidencias y bloqueos" }, { key: "owner", label: "Para el propietario" }]} />
          {(q.data ?? []).length === 0 ? <Empty title="No hay mensajes" hint="Los agentes se comunican al delegar, entregar y escalar." /> : (
            <div className="stack">{(q.data ?? []).map((m) => (
              <div key={m.id} className="list-item">
                <div className="row"><span style={{ fontSize: 20 }}>{m.sender_avatar ?? "⚙"}</span><strong>{m.sender_name}</strong><span className="faint">→</span><strong>{m.recipient_name ?? "—"}</strong>
                  <Badge color={["incident", "blocker"].includes(m.type) ? "red" : m.type === "delivery" ? "green" : "blue"}>{MSG_TYPES[m.type] ?? m.type}</Badge><span className="right small faint">{ago(m.created_at)}</span></div>
                <div style={{ marginTop: 4 }}><strong>{m.subject}</strong></div>{m.content && <div className="small muted" style={{ whiteSpace: "pre-wrap" }}>{m.content.slice(0, 400)}</div>}
              </div>))}</div>
          )}
        </div>
        <div className="stack">
          <Card title="Alertas del sistema">
            {(alerts.data ?? []).length === 0 ? <Empty title="Sin alertas" icon="🟢" /> : (alerts.data ?? []).map((a) => (
              <div key={a.id} className="list-item" style={{ marginBottom: 8 }}><Badge color={a.severity === "critical" ? "red" : "amber"}>{a.severity}</Badge> {a.message}
                <div className="row small faint">{ago(a.created_at)}{a.status === "open" && isManager(user) && <button className="btn sm right" onClick={() => ack.mutate(a.id)}>Reconocer</button>}{a.status === "ack" && <Badge>reconocida</Badge>}</div></div>))}
          </Card>
          {isManager(user) && (
            <Card title="Enviar mensaje a un agente">
              <form className="form" onSubmit={(e) => { e.preventDefault(); send.mutate(); }}>
                <label>Destinatario<select value={f.to_agent_key} onChange={(e) => setF({ ...f, to_agent_key: e.target.value })}>{(agents.data ?? []).map((a) => <option key={a.key} value={a.key}>{a.name} — {a.role_title}</option>)}</select></label>
                <label>Asunto<input value={f.subject} onChange={(e) => setF({ ...f, subject: e.target.value })} required /></label>
                <label>Mensaje<textarea value={f.content} onChange={(e) => setF({ ...f, content: e.target.value })} /></label>
                <button className="btn primary" disabled={send.isPending}>Enviar</button>
              </form>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
