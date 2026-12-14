import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { Inbox, Loader2, X } from "lucide-react";

export const STATUS_ES: Record<string, string> = {
  pending: "Pendiente", assigned: "Asignada", in_execution: "En ejecución", in_review: "En revisión", requires_approval: "Requiere aprobación", blocked: "Bloqueada",
  completed: "Completada", rejected: "Rechazada", cancelled: "Cancelada", idle: "Libre", working: "Trabajando", waiting_approval: "Espera aprobación", offline: "Desconectado",
  planning: "Planificación", active: "Activo", on_hold: "En pausa", approved: "Aprobada", changes_requested: "Cambios solicitados", expired: "Caducada", revoked: "Revocada", consumed: "Usada",
  ok: "OK", down: "Caído", optional: "Opcional", not_configured: "Sin configurar", not_implemented: "No implementado", implemented: "Implementado", configurable: "Configurable", configured: "Configurado",
};
const TONE: Record<string, string> = {
  pending: "gray", assigned: "blue", in_execution: "cyan", in_review: "purple", requires_approval: "amber", blocked: "red", completed: "green", rejected: "red", cancelled: "gray",
  idle: "gray", working: "green", waiting_approval: "amber", offline: "gray", planning: "blue", active: "green", on_hold: "amber", approved: "green", changes_requested: "amber",
  expired: "gray", revoked: "red", consumed: "gray", critical: "red", high: "amber", medium: "blue", low: "gray", ok: "green", down: "red", warning: "amber", info: "blue",
  implemented: "green", configured: "green", configurable: "amber", not_implemented: "gray", not_configured: "gray", optional: "gray",
};
export const tone = (s: string) => TONE[s] ?? "gray";

export function Badge({ children, color = "gray", title }: { children: ReactNode; color?: string; title?: string }) {
  return <span className={`badge b-${color}`} title={title}>{children}</span>;
}
export const StatusBadge = ({ s }: { s: string }) => <Badge color={tone(s)}>{STATUS_ES[s] ?? s}</Badge>;
export const PriorityBadge = ({ p }: { p: string }) => <Badge color={tone(p)}>{{ critical: "Crítica", high: "Alta", medium: "Media", low: "Baja" }[p] ?? p}</Badge>;
export const LevelBadge = ({ level }: { level: number }) => <Badge color={level >= 3 ? "red" : level === 2 ? "amber" : "green"}>Nivel {level}</Badge>;
export const Dot = ({ s }: { s: string }) => <span className={`dot ${s}`} title={STATUS_ES[s] ?? s} />;

export function Card({ title, icon, children, right, className = "" }: { title?: ReactNode; icon?: ReactNode; children: ReactNode; right?: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {title && <h2>{icon}{title}{right && <span className="right">{right}</span>}</h2>}
      {children}
    </section>
  );
}
export function Stat({ label, value, sub, icon }: { label: string; value: ReactNode; sub?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="card stat">
      <div className="label">{icon}{label}</div>
      <div className="value">{value}</div>
      {sub && <div className="sub">{sub}</div>}
    </div>
  );
}
export function Empty({ title, hint, icon }: { title: string; hint?: string; icon?: ReactNode }) {
  return (
    <div className="empty" role="status">
      <div className="big">{icon ?? <Inbox size={30} />}</div>
      <div><strong>{title}</strong></div>
      {hint && <div className="small">{hint}</div>}
    </div>
  );
}
export const Loading = ({ label = "Cargando…" }: { label?: string }) => <div className="loading" role="status"><span className="spinner" />{label}</div>;
export const ErrorBox = ({ error }: { error: unknown }) => <div className="err" role="alert">⚠ {error instanceof Error ? error.message : String(error)}</div>;
export const Spin = () => <Loader2 size={14} className="spinner" style={{ border: 0 }} />;

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);
  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-label={title}>
        <div className="row between" style={{ marginBottom: 14 }}><h2>{title}</h2><button className="btn ghost sm" onClick={onClose} aria-label="Cerrar"><X size={14} /></button></div>
        {children}
      </div>
    </div>
  );
}
export function Drawer({ title, onClose, children }: { title: ReactNode; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);
  return (
    <div className="drawer-wrap" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className="drawer" role="complementary">
        <div className="row between" style={{ marginBottom: 14 }}><h2 style={{ fontSize: 18 }}>{title}</h2><button className="btn ghost sm" onClick={onClose} aria-label="Cerrar"><X size={14} /></button></div>
        {children}
      </aside>
    </div>
  );
}
export function Tabs({ tabs, value, onChange }: { tabs: { key: string; label: ReactNode }[]; value: string; onChange: (k: string) => void }) {
  return <div className="tabs" role="tablist">{tabs.map((t) => <button key={t.key} role="tab" aria-selected={value === t.key} className={`tab ${value === t.key ? "active" : ""}`} onClick={() => onChange(t.key)}>{t.label}</button>)}</div>;
}

type Toast = { id: number; kind: "info" | "error" | "success"; text: string };
const ToastCtx = createContext<(text: string, kind?: Toast["kind"]) => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((text: string, kind: Toast["kind"] = "info") => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, kind, text }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 4500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" aria-live="polite">{items.map((t) => <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>)}</div>
    </ToastCtx.Provider>
  );
}

export const money = (n: number | null | undefined, cur = "EUR") => (n == null ? "—" : new Intl.NumberFormat("es-ES", { style: "currency", currency: cur, maximumFractionDigits: 2 }).format(n));
export const usd = (n: number | null | undefined) => (n == null ? "—" : `${n.toFixed(n < 1 ? 4 : 2)} US$`);
export const fmtDate = (s?: string | null) => (s ? new Date(s).toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" }) : "—");
export const fmtDay = (s?: string | null) => (s ? new Date(s).toLocaleDateString("es-ES") : "—");
export function ago(s?: string | null) {
  if (!s) return "—";
  const d = (Date.now() - new Date(s).getTime()) / 1000;
  if (d < 60) return `hace ${Math.max(1, Math.floor(d))} s`;
  if (d < 3600) return `hace ${Math.floor(d / 60)} min`;
  if (d < 86400) return `hace ${Math.floor(d / 3600)} h`;
  return `hace ${Math.floor(d / 86400)} d`;
}

export function Markdown({ text }: { text: string }) {
  const lines = text.split("\n");
  const out: ReactNode[] = [];
  let list: string[] = [];
  const flush = () => { if (list.length) { out.push(<ul key={out.length}>{list.map((l, i) => <li key={i}>{inline(l)}</li>)}</ul>); list = []; } };
  lines.forEach((ln, i) => {
    if (/^\s*[-*]\s+/.test(ln)) { list.push(ln.replace(/^\s*[-*]\s+/, "")); return; }
    flush();
    if (/^# /.test(ln)) out.push(<h1 key={i}>{inline(ln.slice(2))}</h1>);
    else if (/^##+ /.test(ln)) out.push(<h2 key={i}>{inline(ln.replace(/^#+ /, ""))}</h2>);
    else if (/^>\s?/.test(ln)) out.push(<blockquote key={i}>{inline(ln.replace(/^>\s?/, ""))}</blockquote>);
    else if (ln.trim()) out.push(<p key={i}>{inline(ln)}</p>);
  });
  flush();
  return <div className="md">{out}</div>;
}
function inline(s: string): ReactNode {
  const parts = s.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g);
  return parts.map((p, i) => (p.startsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong> : p.startsWith("`") ? <code key={i}>{p.slice(1, -1)}</code> : p.startsWith("*") && p.length > 2 ? <em key={i}>{p.slice(1, -1)}</em> : p));
}
export const Json = ({ v }: { v: unknown }) => <pre>{JSON.stringify(v, null, 2)}</pre>;
