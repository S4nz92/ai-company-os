import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Activity, Bot, Briefcase, Cpu, PiggyBank, ShieldAlert, ListChecks, AlertTriangle } from "lucide-react";
import { get, type Obj } from "../../api/client";
import { Badge, Card, Dot, Empty, ErrorBox, Loading, STATUS_ES, Stat, StatusBadge, ago, money, tone, usd } from "../../components/ui";
import { STATUS_ORDER, humanAction } from "../../components/format";

const COLORS: Record<string, string> = { pending: "#64748b", assigned: "#6ea8ff", in_execution: "#22d3ee", in_review: "#a78bfa", requires_approval: "#fbbf24", blocked: "#f87171", rejected: "#fb7185", completed: "#34d399" };

export function DashboardPage() {
  const q = useQuery({ queryKey: ["overview"], queryFn: () => get("/api/monitoring/overview"), refetchInterval: 5000 });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data as Obj;
  const tasks = d.tasks.by_status as Record<string, number>;
  const maxT = Math.max(1, ...Object.values(tasks));
  const budgetPct = d.ai.monthly_budget_usd > 0 ? Math.min(100, (100 * d.ai.month_spend_usd) / d.ai.monthly_budget_usd) : 0;
  const working = d.agents.by_status.working ?? 0;
  return (
    <>
      <div className="page-head"><div><h1>Dashboard</h1><p>Estado general calculado en vivo desde la base de datos.</p></div></div>
      <div className="grid g4" style={{ marginBottom: 14 }}>
        <Stat icon={<Bot size={14} />} label="Agentes activos" value={`${working} / ${d.agents.total}`} sub={`${d.agents.by_status.waiting_approval ?? 0} esperan aprobación · ${d.agents.by_status.blocked ?? 0} bloqueados`} />
        <Stat icon={<Briefcase size={14} />} label="Proyectos activos" value={d.projects.active} sub={`${d.tasks.completed_24h} tareas completadas en 24 h`} />
        <Stat icon={<ListChecks size={14} />} label="Tareas" value={d.tasks.total} sub={`${(tasks.in_execution ?? 0) + (tasks.assigned ?? 0)} en curso/cola · ${tasks.blocked ?? 0} bloqueadas`} />
        <Link to="/approvals" style={{ color: "inherit" }}><Stat icon={<ShieldAlert size={14} />} label="Aprobaciones pendientes" value={d.approvals_pending} sub={d.approvals_pending ? "Requieren tu decisión" : "Nada pendiente"} /></Link>
      </div>
      <div className="grid g4" style={{ marginBottom: 14 }}>
        <Stat icon={<Cpu size={14} />} label="Consumo de IA (24 h)" value={usd(d.ai.cost_24h_usd)} sub={`${d.ai.calls_24h} llamadas · ${d.ai.tokens_24h} tokens · ${d.ai.avg_latency_ms} ms`} />
        <div className="card stat"><div className="label"><PiggyBank size={14} />Presupuesto IA del mes</div><div className="value">{usd(d.ai.month_spend_usd)}</div><div className="progress"><i style={{ width: `${budgetPct}%`, background: budgetPct > 80 ? "var(--bad)" : undefined }} /></div><div className="sub">de {usd(d.ai.monthly_budget_usd)} ({budgetPct.toFixed(1)}%)</div></div>
        <Stat label="Ingresos oficiales" value={money(d.finance.income)} sub={`Gastos ${money(d.finance.expenses)}`} />
        <Stat label="Resultado (ingresos − gastos − IA)" value={money(d.finance.profit)} sub={d.finance.income ? "Solo contabilidad registrada" : "Sin ingresos registrados"} />
      </div>
      <div className="grid g2">
        <Card title="Tareas por estado" icon={<Activity size={16} />}>
          {d.tasks.total === 0 ? <Empty title="Sin tareas" hint="Inicia un cliente u objetivo para generar trabajo." /> : STATUS_ORDER.map((s) => (
            <div className="bar" key={s}><span className="lbl">{STATUS_ES[s]}</span><span className="trk"><i style={{ width: `${((tasks[s] ?? 0) / maxT) * 100}%`, background: COLORS[s] }} /></span><span style={{ width: 28, textAlign: "right" }}>{tasks[s] ?? 0}</span></div>
          ))}
        </Card>
        <Card title="Proyectos activos" icon={<Briefcase size={16} />}>
          {d.projects.items.length === 0 ? <Empty title="No hay proyectos activos" /> : d.projects.items.map((p: Obj) => (
            <Link to={`/projects/${p.id}`} key={p.id} style={{ color: "inherit" }}><div className="list-item" style={{ marginBottom: 8 }}><div className="row between"><strong>{p.code} · {p.name}</strong><StatusBadge s={p.status} /></div><div className="progress" style={{ marginTop: 8 }}><i style={{ width: `${p.progress}%` }} /></div></div></Link>
          ))}
        </Card>
        <Card title="Alertas" icon={<AlertTriangle size={16} />}>
          {d.alerts.length === 0 ? <Empty title="Sin alertas abiertas" icon="🟢" /> : d.alerts.map((a: Obj) => <div key={a.id} className="list-item" style={{ marginBottom: 8 }}><Badge color={a.severity === "critical" ? "red" : "amber"}>{a.severity}</Badge> {a.message}<div className="small faint">{ago(a.created_at)}</div></div>)}
          {d.blocked_tasks.length > 0 && <><h3 style={{ margin: "12px 0 6px" }}>Bloqueos y rechazos</h3>{d.blocked_tasks.map((t: Obj) => <div className="small" key={t.id}><StatusBadge s={t.status} /> {t.title}</div>)}</>}
        </Card>
        <Card title="Servicios">
          {d.services.map((s: Obj) => <div key={s.name} className="row" style={{ padding: "5px 0" }}><Dot s={s.status} /><strong>{s.name}</strong><Badge color={tone(s.status)}>{STATUS_ES[s.status] ?? s.status}</Badge><span className="small muted">{s.detail}</span></div>)}
        </Card>
        <Card title="Eventos de seguridad recientes">
          {d.security_events.length === 0 ? <Empty title="Sin eventos de seguridad" icon="🛡️" /> : d.security_events.map((e: Obj, i: number) => <div key={i} className="list-item small" style={{ marginBottom: 6 }}><Badge color="red">{humanAction(e.action)}</Badge> <span className="faint">{ago(e.ts)}</span></div>)}
        </Card>
        <Card title="Actividad reciente">
          {d.activity.length === 0 ? <Empty title="Sin actividad" /> : <div className="stack">{d.activity.slice(0, 8).map((x: Obj) => <div key={x.seq} className="small"><strong>{x.actor}</strong> {humanAction(x.action)} <span className="faint">{ago(x.ts)}</span></div>)}</div>}
        </Card>
      </div>
    </>
  );
}
