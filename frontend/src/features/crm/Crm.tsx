import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, patch, post, type Obj } from "../../api/client";
import { Badge, Card, Drawer, Empty, ErrorBox, Loading, StatusBadge, Tabs, fmtDate, money, useToast, ago } from "../../components/ui";
import { useAuth, isManager } from "../auth/AuthContext";
import { Link } from "react-router-dom";

const STAGES = [["lead", "Lead"], ["qualified", "Cualificado"], ["proposal", "Propuesta"], ["negotiation", "Negociación"], ["won", "Ganada"], ["lost", "Perdida"]];

function ClientDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const q = useQuery({ queryKey: ["client", id], queryFn: () => get(`/api/crm/clients/${id}`) });
  const c = q.data;
  return (
    <Drawer title={c?.name ?? "Cliente"} onClose={onClose}>
      {q.isLoading && <Loading />}
      {c && (
        <div className="stack">
          <div className="row"><Badge color={c.status === "active" ? "green" : "blue"}>{c.status}</Badge><span className="muted">{c.industry}</span>{c.website && <span className="small faint">{c.website}</span>}</div>
          <p className="muted">{c.notes}</p>
          <h3>Contactos</h3>{c.contacts.map((x: Obj) => <div key={x.id} className="list-item small">{x.name} · {x.email} <span className="muted">{x.role}</span></div>)}
          <h3>Presupuestos</h3>{c.quotes.length === 0 ? <span className="muted small">Ninguno</span> : c.quotes.map((x: Obj) => <div key={x.id} className="list-item small row between"><span>{x.number} · {money(x.price_total, x.currency)}</span><Badge color={x.status === "accepted" ? "green" : x.status === "sent" ? "blue" : "gray"}>{x.status}</Badge></div>)}
          <h3>Proyectos</h3>{c.projects.length === 0 ? <span className="muted small">Ninguno</span> : c.projects.map((x: Obj) => <Link key={x.id} to={`/projects/${x.id}`} className="list-item small row between"><span>{x.code} · {x.name}</span><StatusBadge s={x.status} /></Link>)}
          <h3>Historial de comunicaciones</h3>
          <div className="timeline">{c.interactions.map((x: Obj) => <div key={x.id}><Badge>{x.kind}</Badge> {x.summary}<div className="small faint">{fmtDate(x.ts)} · {x.by_type}</div></div>)}</div>
        </div>
      )}
    </Drawer>
  );
}

export function CrmPage() {
  const [tab, setTab] = useState("pipeline");
  const [sel, setSel] = useState<string | null>(null);
  const { user } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => get<Obj[]>("/api/crm/clients"), refetchInterval: 6000 });
  const opps = useQuery({ queryKey: ["opps"], queryFn: () => get<Obj[]>("/api/crm/opportunities"), refetchInterval: 6000 });
  const quotes = useQuery({ queryKey: ["quotes"], queryFn: () => get<Obj[]>("/api/crm/quotes"), enabled: tab === "quotes" });
  const incidents = useQuery({ queryKey: ["incidents"], queryFn: () => get<Obj[]>("/api/crm/incidents"), enabled: tab === "incidents" });
  const outbox = useQuery({ queryKey: ["outbox"], queryFn: () => get<Obj[]>("/api/outbox"), enabled: tab === "outbox" });
  const stage = useMutation({
    mutationFn: ({ id, stage }: { id: string; stage: string }) => patch(`/api/crm/opportunities/${id}`, { stage }),
    onSuccess: (r) => { toast(r.workflow?.project_id ? "Oportunidad ganada: se ha creado el proyecto de entrega y el PM lo planificará" : "Etapa actualizada", "success"); qc.invalidateQueries(); },
    onError: (e: Error) => toast(e.message, "error"),
  });
  if (clients.isLoading) return <Loading />;
  if (clients.error) return <ErrorBox error={clients.error} />;
  return (
    <>
      <div className="page-head"><div><h1>CRM</h1><p>Clientes, embudo comercial, presupuestos e incidencias.</p></div></div>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "pipeline", label: "Embudo" }, { key: "clients", label: `Clientes (${clients.data?.length ?? 0})` }, { key: "quotes", label: "Presupuestos" }, { key: "incidents", label: "Incidencias" }, { key: "outbox", label: "Bandeja de salida" }]} />
      {tab === "pipeline" && ((opps.data ?? []).length === 0 ? <Empty title="No hay oportunidades" hint="Usa «Nuevo cliente» para iniciar el flujo de preventa." /> : (
        <div className="kanban">{STAGES.map(([k, label]) => {
          const items = (opps.data ?? []).filter((o) => o.stage === k);
          return <div className="col" key={k}><h3>{label} <span className="muted small">{items.length} · {money(items.reduce((s, o) => s + o.value, 0))}</span></h3>
            {items.map((o) => <div className="tcard" key={o.id}><div className="t" onClick={() => setSel(o.client_id)}>{o.title}</div><div className="small muted">{o.client_name} · {money(o.value)} · {o.probability}%</div>
              {isManager(user) && !["won", "lost"].includes(o.stage) && <div className="row" style={{ marginTop: 8 }}><button className="btn ok sm" onClick={() => confirm("¿Marcar como ganada? Se creará el proyecto de entrega.") && stage.mutate({ id: o.id, stage: "won" })}>Cliente acepta ✔</button><button className="btn sm" onClick={() => stage.mutate({ id: o.id, stage: "lost" })}>Perdida</button></div>}</div>)}</div>;
        })}</div>
      ))}
      {tab === "clients" && ((clients.data ?? []).length === 0 ? <Empty title="Sin clientes" /> : <div className="table-wrap"><table><thead><tr><th>Cliente</th><th>Sector</th><th>Estado</th><th>Oportunidades</th><th>Valor en embudo</th><th>Alta</th></tr></thead><tbody>{(clients.data ?? []).map((c) => <tr key={c.id} className="click" onClick={() => setSel(c.id)}><td><strong>{c.name}</strong></td><td>{c.industry}</td><td><Badge color={c.status === "active" ? "green" : "blue"}>{c.status}</Badge></td><td>{c.opportunities}</td><td>{money(c.pipeline_value)}</td><td>{ago(c.created_at)}</td></tr>)}</tbody></table></div>)}
      {tab === "quotes" && ((quotes.data ?? []).length === 0 ? <Empty title="Sin presupuestos" /> : <div className="table-wrap"><table><thead><tr><th>Nº</th><th>Cliente</th><th>Coste</th><th>Precio</th><th>Margen</th><th>Estado</th></tr></thead><tbody>{(quotes.data ?? []).map((x) => <tr key={x.id}><td>{x.number}</td><td>{x.client_name}</td><td>{money(x.cost_total, x.currency)}</td><td>{money(x.price_total, x.currency)}</td><td>{money(x.margin, x.currency)}</td><td><Badge>{x.status}</Badge></td></tr>)}</tbody></table></div>)}
      {tab === "incidents" && ((incidents.data ?? []).length === 0 ? <Empty title="Sin incidencias de clientes" /> : (incidents.data ?? []).map((i) => <div key={i.id} className="list-item" style={{ marginBottom: 8 }}><Badge color="amber">{i.severity}</Badge> <strong>{i.title}</strong> <Badge>{i.status}</Badge></div>))}
      {tab === "outbox" && (
        <Card title="Bandeja de salida (todo lo externo pasa por aquí y por el motor de políticas)">
          {(outbox.data ?? []).length === 0 ? <Empty title="Nada enviado ni encolado" /> : <div className="table-wrap"><table><thead><tr><th>Canal</th><th>Destino</th><th>Asunto</th><th>Estado</th><th>Detalle</th></tr></thead><tbody>{(outbox.data ?? []).map((o) => <tr key={o.id}><td>{o.channel}</td><td>{o.to_addr}</td><td>{o.subject}</td><td><Badge color={o.status === "sent" ? "green" : o.status === "failed" ? "red" : "amber"}>{o.status}</Badge></td><td className="small muted">{o.error}</td></tr>)}</tbody></table></div>}
        </Card>
      )}
      {sel && <ClientDrawer id={sel} onClose={() => setSel(null)} />}
    </>
  );
}
