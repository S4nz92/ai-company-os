import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { get, type Obj } from "../../api/client";
import { Badge, Empty, ErrorBox, Json, Loading, fmtDate, useToast } from "../../components/ui";
import { humanAction } from "../../components/format";

export function AuditPage() {
  const [action, setAction] = useState("");
  const [outcome, setOutcome] = useState("");
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const toast = useToast();
  const q = useQuery({ queryKey: ["audit", action, outcome, offset], queryFn: () => get("/api/audit", { action, outcome, offset, limit: 50 }), refetchInterval: 6000 });
  const verify = useMutation({ mutationFn: () => get("/api/audit/verify"), onSuccess: (r) => toast(r.valid ? `Cadena íntegra: ${r.checked} registros verificados` : `¡Cadena rota en el registro #${r.broken_at_seq}!`, r.valid ? "success" : "error") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  if (!q.data) return null;
  const items: Obj[] = q.data.items;
  return (
    <>
      <div className="page-head"><div><h1>Auditoría</h1><p>Registro inmutable encadenado por hashes: actividad, acciones, errores, cambios, aprobaciones y ejecuciones.</p></div>
        <div className="row"><select style={{ width: 190 }} value={action} onChange={(e) => { setAction(e.target.value); setOffset(0); }} aria-label="Filtrar por tipo"><option value="">Todo</option><option value="approval">Aprobaciones</option><option value="task">Tareas</option><option value="tool">Herramientas</option><option value="policy">Políticas</option><option value="quality">Calidad</option><option value="security">Seguridad</option><option value="auth">Accesos</option><option value="agent">Agentes</option><option value="finance">Finanzas</option></select>
          <select style={{ width: 150 }} value={outcome} onChange={(e) => { setOutcome(e.target.value); setOffset(0); }} aria-label="Resultado"><option value="">Cualquier resultado</option><option value="ok">OK</option><option value="denied">Denegado</option><option value="error">Error</option></select>
          <button className="btn" onClick={() => verify.mutate()} disabled={verify.isPending}>🔗 Verificar integridad</button></div></div>
      {items.length === 0 ? <Empty title="Sin registros" /> : (
        <div className="table-wrap"><table><thead><tr><th>#</th><th>Fecha</th><th>Actor</th><th>Acción</th><th>Entidad</th><th>Resultado</th><th>Correlación</th></tr></thead><tbody>
          {items.map((x) => (<>
            <tr key={x.id} className="click" onClick={() => setOpen(open === x.id ? null : x.id)}><td>{x.seq}</td><td>{fmtDate(x.ts)}</td><td>{x.actor_name ?? x.actor_type}</td><td><strong>{x.action}</strong><div className="small muted">{humanAction(x.action)}</div></td><td className="small">{x.entity_type}</td><td><Badge color={x.outcome === "ok" ? "green" : x.outcome === "denied" ? "red" : "amber"}>{x.outcome}</Badge></td><td className="mono small faint">{x.correlation_id}</td></tr>
            {open === x.id && <tr key={x.id + "d"}><td colSpan={7}><Json v={{ ...x.data, entity_id: x.entity_id, hash: x.hash }} /></td></tr>}
          </>))}
        </tbody></table></div>
      )}
      <div className="row" style={{ marginTop: 12 }}><button className="btn sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>← Más recientes</button><span className="small muted">{offset + 1}–{offset + items.length} de {q.data.total}</span><button className="btn sm" disabled={offset + 50 >= q.data.total} onClick={() => setOffset(offset + 50)}>Más antiguos →</button></div>
    </>
  );
}
