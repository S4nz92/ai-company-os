import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { get } from "../../api/client";
import { Badge, Drawer, ErrorBox, Loading, StatusBadge, Tabs, Empty, ago, usd, LevelBadge } from "../../components/ui";
import { humanAction } from "../../components/format";
import { useAuth, isAdmin } from "../auth/AuthContext";

export function AgentDrawer({ id, onClose, onOpenTask }: { id: string; onClose: () => void; onOpenTask?: (id: string) => void }) {
  const { user } = useAuth();
  const [tab, setTab] = useState("resumen");
  const q = useQuery({ queryKey: ["agent", id], queryFn: () => get(`/api/agents/${id}`), refetchInterval: 4000 });
  const policy = useQuery({ queryKey: ["policy"], queryFn: () => get<{ action: string; level: number }[]>("/api/policy") });
  const a = q.data;
  const lvl = (action: string) => policy.data?.find((p) => p.action === action)?.level ?? 1;
  return (
    <Drawer title={a ? <span>{a.avatar} {a.name}</span> : "Agente"} onClose={onClose}>
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {a && (
        <div className="stack">
          <div className="row"><Badge color="blue">{a.role_title}</Badge><Badge>{a.department_name}</Badge><StatusBadge s={a.status} /><Badge color="purple">{a.model ?? "sin modelo"}{a.model_locality ? ` · ${a.model_locality}` : ""}</Badge></div>
          <p className="muted" style={{ margin: 0 }}>{a.description}</p>
          {a.current_task && <div className="list-item click" onClick={() => onOpenTask?.(a.current_task.id)}><div className="small muted">Tarea actual</div><strong>{a.current_task.title}</strong> <StatusBadge s={a.current_task.status} /></div>}
          <div className="grid g4">
            <div className="list-item"><div className="small muted">Completadas</div><strong style={{ fontSize: 20 }}>{a.tasks_completed}</strong></div>
            <div className="list-item"><div className="small muted">Validación a la primera</div><strong style={{ fontSize: 20 }}>{a.first_pass_rate == null ? "—" : `${a.first_pass_rate}%`}</strong></div>
            <div className="list-item"><div className="small muted">Coste IA</div><strong style={{ fontSize: 20 }}>{usd(a.cost_usd)}</strong></div>
            <div className="list-item"><div className="small muted">Llamadas / latencia</div><strong style={{ fontSize: 20 }}>{a.llm_calls} · {a.avg_latency_ms} ms</strong></div>
          </div>
          <Tabs value={tab} onChange={setTab} tabs={[{ key: "resumen", label: "Resumen" }, { key: "tareas", label: "Tareas" }, { key: "actividad", label: "Actividad" }, { key: "permisos", label: "Herramientas y permisos" }, { key: "modelo", label: "Modelo y costes" }, ...(isAdmin(user) ? [{ key: "prompt", label: "Instrucciones" }] : [])]} />
          {tab === "resumen" && (
            <div className="stack">
              <div><h3>Objetivos</h3><ul>{a.objectives.map((o: string) => <li key={o}>{o}</li>)}</ul></div>
              <div><h3>Responsabilidades</h3><ul>{a.responsibilities.map((o: string) => <li key={o}>{o}</li>)}</ul></div>
              <div className="kv"><div>Reporta a</div><div>{a.parent_name ?? "— (propietario)"}</div><div>Límites</div><div className="mono small">{JSON.stringify(a.limits)}</div><div>Delegación</div><div>{a.limits?.can_delegate ? `Autorizada → ${(a.limits.delegate_to ?? []).join(", ")}` : "No autorizada"}</div></div>
            </div>
          )}
          {tab === "tareas" && (a.recent_tasks.length === 0 ? <Empty title="Sin tareas todavía" /> : <div className="stack">{a.recent_tasks.map((t: Record<string, any>) => <div key={t.id} className="list-item click" onClick={() => onOpenTask?.(t.id)}><div className="row between"><strong>{t.title}</strong><StatusBadge s={t.status} /></div><div className="small muted">{ago(t.updated_at)} · intentos {t.attempts}</div></div>)}</div>)}
          {tab === "actividad" && (a.activity.length === 0 ? <Empty title="Sin actividad registrada" /> : <div className="timeline">{a.activity.map((x: Record<string, any>) => <div key={x.id}><div>{humanAction(x.action)} {x.outcome !== "ok" && <Badge color="red">{x.outcome}</Badge>}</div><div className="small muted">{ago(x.ts)}</div></div>)}</div>)}
          {tab === "permisos" && (
            <div className="stack">
              <h3>Herramientas autorizadas</h3>
              <div className="row">{a.tool_catalog.map((t: Record<string, any>) => <span key={t.key} title={t.action}><Badge color="blue">{t.key}</Badge></span>)}</div>
              <h3>Acciones permitidas por la política (backend)</h3>
              <div className="row">{a.actions.map((x: string) => <span key={x} className="row" style={{ gap: 4 }}><Badge>{x}</Badge><LevelBadge level={lvl(x)} /></span>)}</div>
              <h3>Últimas ejecuciones de herramientas</h3>
              {a.recent_tool_executions.length === 0 ? <Empty title="Sin ejecuciones" /> : <div className="table-wrap"><table><tbody>{a.recent_tool_executions.map((e: Record<string, any>) => <tr key={e.id}><td>{e.tool_key}</td><td><Badge color={e.status === "ok" ? "green" : e.status === "approval_required" ? "amber" : "red"}>{e.status}</Badge></td><td className="muted small">{ago(e.ts)}</td></tr>)}</tbody></table></div>}
            </div>
          )}
          {tab === "modelo" && (a.recent_llm_calls.length === 0 ? <Empty title="Sin llamadas a modelos" /> : <div className="table-wrap"><table><thead><tr><th>Modelo</th><th>Propósito</th><th>Tokens</th><th>ms</th><th>Coste</th><th>Estado</th></tr></thead><tbody>{a.recent_llm_calls.map((c: Record<string, any>) => <tr key={c.id}><td>{c.model_name}</td><td>{c.purpose}</td><td>{c.tokens_in}/{c.tokens_out}</td><td>{c.latency_ms}</td><td>{usd(c.cost_usd)}</td><td><Badge color={c.status === "ok" ? "green" : "red"}>{c.status}</Badge></td></tr>)}</tbody></table></div>)}
          {tab === "prompt" && <pre>{a.system_prompt}</pre>}
        </div>
      )}
    </Drawer>
  );
}
