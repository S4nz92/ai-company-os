import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post, type Obj } from "../../api/client";
import { Badge, Card, Empty, ErrorBox, Loading, Stat, Tabs, fmtDay, money, usd, useToast } from "../../components/ui";

export function FinancePage() {
  const [tab, setTab] = useState("resumen");
  const [f, setF] = useState({ kind: "income", amount: 0, category: "factura", description: "", project_id: "" });
  const qc = useQueryClient();
  const toast = useToast();
  const s = useQuery({ queryKey: ["finance"], queryFn: () => get("/api/finance/summary"), refetchInterval: 8000 });
  const entries = useQuery({ queryKey: ["entries"], queryFn: () => get<Obj[]>("/api/finance/entries"), refetchInterval: 8000 });
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => get<Obj[]>("/api/projects") });
  const add = useMutation({
    mutationFn: () => post("/api/finance/entries", { ...f, project_id: f.project_id || null }),
    onSuccess: () => { toast("Movimiento registrado", "success"); setF({ ...f, amount: 0, description: "" }); qc.invalidateQueries(); },
    onError: (e: Error) => toast(e.message, "error"),
  });
  if (s.isLoading) return <Loading />;
  if (s.error) return <ErrorBox error={s.error} />;
  const d = s.data as Obj;
  const maxAi = Math.max(0.0001, ...d.ai_by_agent.map((a: Obj) => a.cost));
  return (
    <>
      <div className="page-head"><div><h1>Finanzas</h1><p>Contabilidad registrada por personas + coste real de IA. Las estimaciones de los agentes se muestran aparte y nunca se mezclan con la contabilidad oficial. No hay integración bancaria: los agentes no pueden mover dinero.</p></div></div>
      <div className="grid g4" style={{ marginBottom: 14 }}>
        <Stat label="Ingresos" value={money(d.income)} /><Stat label="Gastos" value={money(d.expenses)} /><Stat label="Coste de IA" value={usd(d.ai_cost)} sub="Calculado desde las llamadas a modelos" /><Stat label="Resultado" value={money(d.profit)} sub={d.margin_pct != null ? `Margen ${d.margin_pct}%` : "Sin ingresos: margen no calculable"} />
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "resumen", label: "Rentabilidad por proyecto" }, { key: "ia", label: "Costes de IA" }, { key: "movimientos", label: "Movimientos" }]} />
      {tab === "resumen" && (d.projects.length === 0 ? <Empty title="Sin datos económicos" hint="Registra ingresos o gastos de un proyecto, o ejecuta trabajo para generar coste de IA." /> : (
        <div className="table-wrap"><table><thead><tr><th>Proyecto</th><th>Ingresos</th><th>Gastos</th><th>Coste IA</th><th>Estimado (agentes)</th><th>Resultado</th><th>Margen</th></tr></thead><tbody>{d.projects.map((p: Obj) => <tr key={p.project_id}><td>{p.project}</td><td>{money(p.income, p.currency)}</td><td>{money(p.expenses, p.currency)}</td><td>{usd(p.ai_cost)}</td><td className="muted">{money(p.estimates, p.currency)}</td><td><strong>{money(p.profit, p.currency)}</strong></td><td>{p.margin_pct != null ? `${p.margin_pct}%` : <Badge>n/d</Badge>}</td></tr>)}</tbody></table></div>
      ))}
      {tab === "ia" && (d.ai_by_agent.length === 0 ? <Empty title="Sin consumo de IA" /> : <Card title="Coste por agente">{d.ai_by_agent.map((a: Obj) => <div className="bar" key={a.agent}><span className="lbl">{a.agent}</span><span className="trk"><i style={{ width: `${(a.cost / maxAi) * 100}%`, background: "var(--accent)" }} /></span><span style={{ width: 150, textAlign: "right" }}>{usd(a.cost)} · {a.calls} llamadas</span></div>)}<p className="small muted">Con el modelo simulado el coste es 0 US$. Configura precios por millón de tokens en Configuración → Modelos.</p></Card>)}
      {tab === "movimientos" && (
        <div className="grid g2" style={{ gridTemplateColumns: "2fr 1fr" }}>
          <div>{(entries.data ?? []).length === 0 ? <Empty title="Sin movimientos" /> : <div className="table-wrap"><table><thead><tr><th>Fecha</th><th>Tipo</th><th>Importe</th><th>Descripción</th><th>Origen</th></tr></thead><tbody>{(entries.data ?? []).map((e) => <tr key={e.id}><td>{fmtDay(e.entry_date)}</td><td><Badge color={e.kind === "income" ? "green" : e.kind === "expense" ? "red" : "gray"}>{e.kind}</Badge></td><td>{money(e.amount, e.currency)}</td><td>{e.description}</td><td className="small muted">{e.source === "agent" ? "estimación de agente" : "oficial"}</td></tr>)}</tbody></table></div>}</div>
          <Card title="Registrar movimiento oficial">
            <form className="form" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
              <label>Tipo<select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}><option value="income">Ingreso</option><option value="expense">Gasto</option></select></label>
              <label>Importe (EUR)<input type="number" min={0.01} step="0.01" value={f.amount} onChange={(e) => setF({ ...f, amount: Number(e.target.value) })} required /></label>
              <label>Proyecto<select value={f.project_id} onChange={(e) => setF({ ...f, project_id: e.target.value })}><option value="">— ninguno —</option>{(projects.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}</select></label>
              <label>Descripción<input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} required /></label>
              <button className="btn primary" disabled={add.isPending}>Registrar</button>
            </form>
          </Card>
        </div>
      )}
    </>
  );
}
