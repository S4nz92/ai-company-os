import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, patch, post, put, type Obj } from "../../api/client";
import { Badge, Card, Dot, Empty, ErrorBox, LevelBadge, Loading, STATUS_ES, Tabs, money, tone, usd, useToast } from "../../components/ui";
import { useAuth } from "../auth/AuthContext";

function useInvalidate() {
  const qc = useQueryClient();
  const toast = useToast();
  return { qc, ok: (m = "Guardado") => { toast(m, "success"); qc.invalidateQueries(); }, err: (e: Error) => toast(e.message, "error") };
}

function ModelsTab() {
  const { user } = useAuth();
  const { ok, err } = useInvalidate();
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [testing, setTesting] = useState<Record<string, string>>({});
  const providers = useQuery({ queryKey: ["providers"], queryFn: () => get<Obj[]>("/api/models/providers") });
  const profiles = useQuery({ queryKey: ["profiles"], queryFn: () => get<Obj[]>("/api/models/profiles") });
  const usage = useQuery({ queryKey: ["usage"], queryFn: () => get("/api/models/usage"), refetchInterval: 8000 });
  const [budget, setBudget] = useState<string>("");
  const upProv = useMutation({ mutationFn: ({ id, body }: { id: string; body: Obj }) => patch(`/api/models/providers/${id}`, body), onSuccess: () => ok(), onError: err });
  const upProf = useMutation({ mutationFn: ({ id, body }: { id: string; body: Obj }) => patch(`/api/models/profiles/${id}`, body), onSuccess: () => ok(), onError: err });
  const setBudgetM = useMutation({ mutationFn: () => put("/api/settings/budget", { monthly_budget_usd: Number(budget) }), onSuccess: () => ok("Presupuesto actualizado"), onError: err });
  async function test(id: string) {
    setTesting((t) => ({ ...t, [id]: "probando…" }));
    try { const r = await post(`/api/models/providers/${id}/test`); setTesting((t) => ({ ...t, [id]: r.ok ? `✔ ${r.latency_ms} ms` : `✖ ${r.error}` })); } catch (e) { setTesting((t) => ({ ...t, [id]: `✖ ${(e as Error).message}` })); }
  }
  if (providers.isLoading || profiles.isLoading) return <Loading />;
  if (providers.error) return <ErrorBox error={providers.error} />;
  return (
    <div className="stack">
      <Card title="Proveedores">
        <p className="small muted">Las API keys se cifran en la base de datos (Fernet) y nunca se devuelven por la API. El proveedor «Simulado» no usa IA real: genera trabajo plantillado para operar sin credenciales.</p>
        <div className="table-wrap"><table><thead><tr><th>Proveedor</th><th>Tipo</th><th>URL base</th><th>API key</th><th>Activo</th><th>Prueba</th></tr></thead><tbody>
          {(providers.data ?? []).map((p) => (
            <tr key={p.id}><td><strong>{p.name}</strong></td><td><Badge>{p.kind}</Badge></td><td className="small mono">{p.base_url ?? "—"}</td>
              <td>{p.kind === "mock" || p.kind === "ollama" ? <span className="muted small">no requerida</span> : <div className="row"><Badge color={p.has_api_key ? "green" : "amber"}>{p.has_api_key ? "configurada" : "falta"}</Badge><input type="password" autoComplete="off" style={{ width: 150 }} placeholder="nueva clave…" value={keys[p.id] ?? ""} onChange={(e) => setKeys({ ...keys, [p.id]: e.target.value })} aria-label={`API key de ${p.name}`} /><button className="btn sm" disabled={!keys[p.id]} onClick={() => { upProv.mutate({ id: p.id, body: { api_key: keys[p.id] } }); setKeys({ ...keys, [p.id]: "" }); }}>Guardar</button></div>}</td>
              <td><input type="checkbox" style={{ width: "auto" }} checked={p.enabled} onChange={(e) => upProv.mutate({ id: p.id, body: { enabled: e.target.checked } })} aria-label={`Activar ${p.name}`} /></td>
              <td><button className="btn sm" onClick={() => test(p.id)}>Probar</button> <span className="small muted">{testing[p.id]}</span></td></tr>))}
        </tbody></table></div>
      </Card>
      <Card title="Modelos">
        <div className="table-wrap"><table><thead><tr><th>Modelo</th><th>Proveedor</th><th>Tipo</th><th>€/US$ por M tokens (entrada / salida)</th><th>Activo</th></tr></thead><tbody>
          {(profiles.data ?? []).map((m) => (
            <tr key={m.id}><td><strong>{m.name}</strong><div className="small muted mono">{m.model_name}</div></td><td>{m.provider_key}</td><td><Badge color={m.locality === "local" ? "green" : m.locality === "simulated" ? "gray" : "purple"}>{m.locality}</Badge></td>
              <td><div className="row"><input type="number" step="0.01" min={0} style={{ width: 90 }} defaultValue={m.cost_in_per_mtok} onBlur={(e) => Number(e.target.value) !== m.cost_in_per_mtok && upProf.mutate({ id: m.id, body: { cost_in_per_mtok: Number(e.target.value) } })} aria-label={`Precio entrada ${m.name}`} /><input type="number" step="0.01" min={0} style={{ width: 90 }} defaultValue={m.cost_out_per_mtok} onBlur={(e) => Number(e.target.value) !== m.cost_out_per_mtok && upProf.mutate({ id: m.id, body: { cost_out_per_mtok: Number(e.target.value) } })} aria-label={`Precio salida ${m.name}`} /></div></td>
              <td><input type="checkbox" style={{ width: "auto" }} checked={m.enabled} onChange={(e) => upProf.mutate({ id: m.id, body: { enabled: e.target.checked } })} aria-label={`Activar ${m.name}`} /></td></tr>))}
        </tbody></table></div>
        <p className="small muted">Prioriza modelos locales cuando basten. Asigna modelo principal y alternativos a cada agente en la pestaña «Agentes».</p>
      </Card>
      <div className="grid g2">
        <Card title="Consumo y límites">
          {usage.data && <><div className="kv"><div>Gasto del mes</div><div>{usd(usage.data.month_spend_usd)} de {usd(usage.data.monthly_budget_usd)}</div><div>Errores de modelo</div><div>{usage.data.errors}</div></div>
            {user?.role === "owner" && <div className="row" style={{ marginTop: 10 }}><input type="number" min={0} style={{ width: 140 }} placeholder="Presupuesto mensual US$" value={budget} onChange={(e) => setBudget(e.target.value)} aria-label="Presupuesto mensual" /><button className="btn sm" disabled={budget === ""} onClick={() => setBudgetM.mutate()}>Fijar presupuesto</button></div>}</>}
        </Card>
        <Card title="Uso por modelo">
          {(usage.data?.by_model ?? []).length === 0 ? <Empty title="Sin llamadas todavía" /> : <table><thead><tr><th>Modelo</th><th>Llamadas</th><th>ms medios</th><th>Coste</th></tr></thead><tbody>{(usage.data?.by_model ?? []).map((m: Obj) => <tr key={m.model}><td>{m.model}</td><td>{m.calls}</td><td>{m.avg_latency_ms}</td><td>{usd(m.cost_usd)}</td></tr>)}</tbody></table>}
        </Card>
      </div>
    </div>
  );
}

function AgentsTab() {
  const { ok, err } = useInvalidate();
  const agents = useQuery({ queryKey: ["agents"], queryFn: () => get<Obj[]>("/api/agents") });
  const profiles = useQuery({ queryKey: ["profiles"], queryFn: () => get<Obj[]>("/api/models/profiles") });
  const up = useMutation({ mutationFn: ({ id, body }: { id: string; body: Obj }) => patch(`/api/agents/${id}`, body), onSuccess: () => ok(), onError: err });
  if (agents.isLoading) return <Loading />;
  return (
    <div className="table-wrap"><table><thead><tr><th>Agente</th><th>Modelo principal</th><th>Alternativo</th><th>Máx. pasos</th><th>Máx. coste/tarea US$</th><th>Activo</th></tr></thead><tbody>
      {(agents.data ?? []).map((a) => (
        <tr key={a.id}><td>{a.avatar} <strong>{a.name}</strong><div className="small muted">{a.role_title}</div></td>
          <td><select value={a.model_profile_id ?? ""} onChange={(e) => up.mutate({ id: a.id, body: { model_profile_id: e.target.value } })} aria-label={`Modelo de ${a.name}`}>{(profiles.data ?? []).map((p) => <option key={p.id} value={p.id} disabled={!p.enabled}>{p.name}{!p.enabled ? " (inactivo)" : ""}</option>)}</select></td>
          <td><select value={(a.fallback_profile_ids ?? [])[0] ?? ""} onChange={(e) => up.mutate({ id: a.id, body: { fallback_profile_ids: e.target.value ? [e.target.value] : [] } })} aria-label={`Alternativo de ${a.name}`}><option value="">— ninguno —</option>{(profiles.data ?? []).filter((p) => p.id !== a.model_profile_id).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></td>
          <td><input type="number" min={1} max={60} style={{ width: 80 }} defaultValue={a.limits?.max_steps} onBlur={(e) => Number(e.target.value) !== a.limits?.max_steps && up.mutate({ id: a.id, body: { limits: { max_steps: Number(e.target.value) } } })} aria-label={`Pasos de ${a.name}`} /></td>
          <td><input type="number" min={0} step="0.1" style={{ width: 90 }} defaultValue={a.limits?.max_cost_usd_per_task} onBlur={(e) => Number(e.target.value) !== a.limits?.max_cost_usd_per_task && up.mutate({ id: a.id, body: { limits: { max_cost_usd_per_task: Number(e.target.value) } } })} aria-label={`Coste de ${a.name}`} /></td>
          <td><input type="checkbox" style={{ width: "auto" }} checked={a.enabled} onChange={(e) => up.mutate({ id: a.id, body: { enabled: e.target.checked } })} aria-label={`Activar ${a.name}`} /></td></tr>))}
    </tbody></table></div>
  );
}

function ToolsTab() {
  const { ok, err } = useInvalidate();
  const tools = useQuery({ queryKey: ["tools"], queryFn: () => get<Obj[]>("/api/tools") });
  const conns = useQuery({ queryKey: ["connectors"], queryFn: () => get<Obj[]>("/api/connectors") });
  const up = useMutation({ mutationFn: ({ key, enabled }: { key: string; enabled: boolean }) => patch(`/api/tools/${key}`, { enabled }), onSuccess: () => ok(), onError: err });
  if (tools.isLoading) return <Loading />;
  return (
    <div className="stack">
      <Card title="Herramientas registradas"><div className="table-wrap"><table><thead><tr><th>Herramienta</th><th>Acción de política</th><th>Nivel</th><th>Conector</th><th>Agentes autorizados</th><th>Ejec.</th><th>Activa</th></tr></thead><tbody>
        {(tools.data ?? []).map((t) => <tr key={t.key}><td><strong>{t.name}</strong><div className="small muted">{t.description}</div></td><td className="mono small">{t.action}</td><td><LevelBadge level={t.level} /></td><td><Badge>{t.connector}</Badge></td><td className="small">{t.agents.join(", ") || "—"}</td><td>{t.executions}</td><td><input type="checkbox" style={{ width: "auto" }} checked={t.enabled} onChange={(e) => up.mutate({ key: t.key, enabled: e.target.checked })} aria-label={`Activar ${t.name}`} /></td></tr>)}
      </tbody></table></div></Card>
      <Card title="Conectores e integraciones">{(conns.data ?? []).map((c) => <div key={c.key} className="row" style={{ padding: "6px 0" }}><Badge color={tone(c.status)}>{STATUS_ES[c.status] ?? c.status}</Badge><strong>{c.name}</strong><span className="small muted">{c.note}</span></div>)}</Card>
    </div>
  );
}

function PolicyTab() {
  const q = useQuery({ queryKey: ["policy"], queryFn: () => get<Obj[]>("/api/policy") });
  if (q.isLoading) return <Loading />;
  return (
    <div className="grid g3">{[1, 2, 3].map((lvl) => (
      <Card key={lvl} title={<span>Nivel {lvl} — {["", "Autonomía", "Revisión humana previa", "Autorización obligatoria"][lvl]}</span>}>
        {(q.data ?? []).filter((p) => p.level === lvl).map((p) => <div key={p.action} className="list-item" style={{ marginBottom: 6 }}><div className="mono small">{p.action}</div><div className="small muted">{p.description}</div>{p.risks.length > 0 && <div>{p.risks.map((r: string) => <Badge key={r} color="red">{r}</Badge>)}</div>}</div>)}
      </Card>))}</div>
  );
}

function UsersTab() {
  const { user } = useAuth();
  const { ok, err } = useInvalidate();
  const users = useQuery({ queryKey: ["users"], queryFn: () => get<Obj[]>("/api/users") });
  const [f, setF] = useState({ email: "", name: "", password: "", role: "viewer" });
  const add = useMutation({ mutationFn: () => post("/api/users", f), onSuccess: () => { ok("Usuario creado"); setF({ email: "", name: "", password: "", role: "viewer" }); }, onError: err });
  const up = useMutation({ mutationFn: ({ id, body }: { id: string; body: Obj }) => patch(`/api/users/${id}`, body), onSuccess: () => ok(), onError: err });
  if (users.isLoading) return <Loading />;
  return (
    <div className="grid g2" style={{ gridTemplateColumns: "2fr 1fr" }}>
      <div className="table-wrap"><table><thead><tr><th>Usuario</th><th>Rol</th><th>Activo</th></tr></thead><tbody>
        {(users.data ?? []).map((u) => <tr key={u.id}><td><strong>{u.name}</strong><div className="small muted">{u.email}</div></td>
          <td>{u.role === "owner" || user?.role !== "owner" ? <Badge color="purple">{u.role}</Badge> : <select value={u.role} onChange={(e) => up.mutate({ id: u.id, body: { role: e.target.value } })} aria-label={`Rol de ${u.name}`}><option value="admin">admin</option><option value="manager">manager</option><option value="viewer">viewer</option></select>}</td>
          <td>{u.role !== "owner" && <input type="checkbox" style={{ width: "auto" }} checked={u.active} onChange={(e) => up.mutate({ id: u.id, body: { active: e.target.checked } })} aria-label={`Activar ${u.name}`} />}</td></tr>)}
      </tbody></table></div>
      <Card title="Nuevo usuario"><form className="form" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <label>Nombre<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /></label>
        <label>Email<input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required /></label>
        <label>Contraseña (mín. 10)<input type="password" minLength={10} autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required /></label>
        <label>Rol<select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="viewer">Visor</option><option value="manager">Gestor</option>{user?.role === "owner" && <option value="admin">Administrador</option>}</select></label>
        <button className="btn primary" disabled={add.isPending}>Crear</button></form></Card>
    </div>
  );
}

function SecurityTab() {
  const q = useQuery({ queryKey: ["overview"], queryFn: () => get("/api/monitoring/overview"), refetchInterval: 8000 });
  const verify = useQuery({ queryKey: ["audit-verify"], queryFn: () => get("/api/audit/verify") });
  return (
    <div className="grid g2">
      <Card title="Servicios">{(q.data?.services ?? []).map((s: Obj) => <div key={s.name} className="row" style={{ padding: "5px 0" }}><Dot s={s.status} /><strong>{s.name}</strong><Badge color={tone(s.status)}>{STATUS_ES[s.status] ?? s.status}</Badge><span className="small muted">{s.detail}</span></div>)}</Card>
      <Card title="Integridad de la auditoría">{verify.data ? <div className="row"><Badge color={verify.data.valid ? "green" : "red"}>{verify.data.valid ? "Cadena íntegra" : "Cadena rota"}</Badge><span className="muted small">{verify.data.checked} registros verificados</span></div> : <Loading />}</Card>
      <Card title="Controles activos"><ul className="small"><li>Autenticación JWT + bcrypt, límite de intentos de acceso</li><li>RBAC: owner / admin / manager / viewer</li><li>Motor de políticas y aprobaciones en el backend (default-deny)</li><li>Secretos cifrados con Fernet; redacción en logs y auditoría</li><li>Contenido externo marcado como no confiable + detector de inyección</li><li>Sandbox de código con límites de recursos y sin red (si el kernel lo permite)</li><li>Protección SSRF en lectura web</li></ul></Card>
      <Card title="Pendiente (ver documentación)"><ul className="small muted"><li>HTTPS (terminación TLS en proxy inverso al exponer a red)</li><li>Sandbox basado en contenedor/microVM</li><li>2FA y SSO</li><li>Langfuse (trazas de LLM)</li></ul></Card>
    </div>
  );
}

export function SettingsPage() {
  const [tab, setTab] = useState("models");
  return (
    <>
      <div className="page-head"><div><h1>Configuración</h1><p>Modelos, agentes, herramientas, políticas, usuarios y seguridad.</p></div></div>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "models", label: "Modelos y proveedores" }, { key: "agents", label: "Agentes" }, { key: "tools", label: "Herramientas y conectores" }, { key: "policy", label: "Políticas de autorización" }, { key: "users", label: "Usuarios" }, { key: "security", label: "Seguridad y sistema" }]} />
      {tab === "models" && <ModelsTab />}{tab === "agents" && <AgentsTab />}{tab === "tools" && <ToolsTab />}{tab === "policy" && <PolicyTab />}{tab === "users" && <UsersTab />}{tab === "security" && <SecurityTab />}
    </>
  );
}
