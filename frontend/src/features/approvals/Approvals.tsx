import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post, type Obj } from "../../api/client";
import { Badge, Card, Empty, ErrorBox, LevelBadge, Loading, Json, Tabs, ago, fmtDate, money, useToast } from "../../components/ui";
import { useAuth } from "../auth/AuthContext";

export function ApprovalCard({ a, canResolve }: { a: Obj; canResolve: boolean }) {
  const [note, setNote] = useState("");
  const [open, setOpen] = useState(false);
  const qc = useQueryClient();
  const toast = useToast();
  const m = useMutation({
    mutationFn: (decision: string) => post(`/api/approvals/${a.id}/resolve`, { decision, note }),
    onSuccess: (_r, decision) => { toast(decision === "approve" ? "Aprobada: el agente reanudará la acción" : "Resuelta", "success"); qc.invalidateQueries(); },
    onError: (e: Error) => toast(e.message, "error"),
  });
  const pending = a.status === "pending";
  return (
    <article className="card" style={{ borderLeft: `4px solid ${a.level >= 3 ? "var(--bad)" : "var(--warn)"}` }} aria-label={`Aprobación ${a.action_key}`}>
      <div className="row between">
        <div className="row"><LevelBadge level={a.level} /><Badge color="purple">{a.action_key}</Badge><Badge color={a.status === "approved" ? "green" : a.status === "pending" ? "amber" : a.status === "consumed" ? "gray" : "red"}>{a.status}</Badge></div>
        <span className="small muted">{ago(a.created_at)} · caduca {fmtDate(a.expires_at)}</span>
      </div>
      <h3 style={{ margin: "10px 0 6px", fontSize: 15 }}>{a.description}</h3>
      <div className="kv small">
        <div>Solicitante</div><div>{a.requester_name ?? "—"} <span className="muted">{a.requester_role}</span></div>
        <div>Tarea</div><div>{a.task_title ?? "—"}</div>
        <div>Proyecto</div><div>{a.project_code ? `${a.project_code} · ${a.project_name}` : "—"}</div>
        <div>Coste estimado</div><div>{a.estimated_cost ? money(a.estimated_cost) : "Sin coste directo"}</div>
        <div>Datos afectados</div><div>{(a.affected_data ?? []).join(", ") || "—"}</div>
        <div>Riesgos</div><div>{(a.risks ?? []).length ? (a.risks as string[]).map((r) => <Badge key={r} color="red">{r}</Badge>) : "—"}</div>
      </div>
      <div style={{ margin: "8px 0" }}><button className="btn ghost sm" onClick={() => setOpen(!open)}>{open ? "Ocultar" : "Ver"} contenido exacto que se autoriza</button>{open && <div style={{ marginTop: 6 }}><Json v={a.payload} /></div>}</div>
      <p className="small muted" style={{ margin: "4px 0" }}>Esta aprobación solo autoriza esta acción exacta, se usa una sola vez y caduca.</p>
      {a.resolution_note && <div className="small">Nota: {a.resolution_note}</div>}
      {pending && canResolve && (
        <div className="stack" style={{ marginTop: 10 }}>
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Nota (obligatoria para rechazar o pedir cambios)" aria-label="Nota de resolución" />
          <div className="row">
            <button className="btn ok" disabled={m.isPending} onClick={() => m.mutate("approve")}>✔ Aprobar</button>
            <button className="btn bad" disabled={m.isPending || !note} onClick={() => m.mutate("reject")}>✖ Rechazar</button>
            <button className="btn warn" disabled={m.isPending || !note} onClick={() => m.mutate("changes")}>↺ Solicitar modificaciones</button>
          </div>
        </div>
      )}
      {pending && !canResolve && <div className="small muted">Requiere el rol del propietario/administrador.</div>}
      {a.status === "approved" && canResolve && <div className="row" style={{ marginTop: 8 }}><button className="btn bad sm" onClick={() => m.mutate("revoke")}>Revocar</button><span className="small muted">Aún no consumida: puede revocarse.</span></div>}
    </article>
  );
}

export function ApprovalsPage() {
  const [tab, setTab] = useState("pending");
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["approvals", tab], queryFn: () => get<Obj[]>("/api/approvals", { status: tab === "pending" ? "pending" : "approved,rejected,changes_requested,expired,revoked,consumed" }), refetchInterval: 4000 });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const canResolve = ["owner", "admin"].includes(user?.role);
  return (
    <>
      <div className="page-head"><div><h1>Aprobaciones</h1><p>Toda acción sensible se detiene aquí. Las de nivel 3 (pagos, contratos, borrados…) solo las autoriza el propietario.</p></div></div>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "pending", label: "Pendientes" }, { key: "history", label: "Historial" }]} />
      {(q.data ?? []).length === 0 ? <Empty title={tab === "pending" ? "No hay aprobaciones pendientes" : "Sin historial"} hint={tab === "pending" ? "Cuando un agente intente una acción de nivel 2 o 3 aparecerá aquí con su contexto y riesgos." : undefined} icon="✅" /> : (
        <div className="grid g2">{(q.data ?? []).map((a) => <ApprovalCard key={a.id} a={a} canResolve={canResolve && (a.level < 3 || user?.role === "owner")} />)}</div>
      )}
      <Card title="Cómo funciona" className="flat"><div className="small muted">Nivel 1: autonomía (sin aprobación) · Nivel 2: revisión humana previa (envío de propuestas, publicaciones…) · Nivel 3: autorización obligatoria (pagos, contratos, compromisos, borrado importante, permisos…).</div></Card>
    </>
  );
}
