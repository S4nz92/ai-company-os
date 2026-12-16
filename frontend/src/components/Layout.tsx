import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Activity, BellRing, Menu, Building2, Briefcase, CheckSquare, FileText, Gauge, LogOut, MessageSquare, Network, PiggyBank, Plus, ScrollText, Settings, ShieldCheck, Target, Users, Contact } from "lucide-react";
import { get } from "../api/client";
import { useAuth, isAdmin } from "../features/auth/AuthContext";
import { NewClientModal, NewObjectiveModal } from "./Launch";
import { Dot } from "./ui";

export function Layout() {
  const { user, logout } = useAuth();
  const [modal, setModal] = useState<null | "client" | "objective">(null);
  const [menu, setMenu] = useState(false); // solo se usa en móvil: el menú lateral se abre como panel
  const pending = useQuery({ queryKey: ["approvals", "pending-count"], queryFn: () => get<unknown[]>("/api/approvals", { status: "pending" }), refetchInterval: 5000 });
  const alerts = useQuery({ queryKey: ["alerts", "open"], queryFn: () => get<unknown[]>("/api/alerts"), refetchInterval: 8000 });
  const services = useQuery({ queryKey: ["services-light"], queryFn: () => get("/api/monitoring/overview"), refetchInterval: 10000 });
  const worker = (services.data?.services ?? []).find((s: { name: string }) => s.name.startsWith("Worker"));
  const n = pending.data?.length ?? 0;
  const admin = isAdmin(user);
  const link = (to: string, icon: React.ReactNode, label: string, count?: number) => (
    <NavLink to={to} end={to === "/"}>{icon}{label}{!!count && <span className="count">{count}</span>}</NavLink>
  );
  return (
    <div className="app">
      <aside className={"sidebar" + (menu ? " open" : "")} onClick={() => setMenu(false)}>
        <div className="brand"><div className="logo">🏢</div><div>AI Company OS<small>Centro de dirección</small></div></div>
        <nav className="nav" aria-label="Navegación principal">
          <div className="section">Operación</div>
          {link("/", <Building2 size={16} />, "Oficina")}
          {link("/dashboard", <Gauge size={16} />, "Dashboard")}
          {link("/approvals", <ShieldCheck size={16} />, "Aprobaciones", n)}
          {link("/tasks", <CheckSquare size={16} />, "Tareas")}
          {link("/projects", <Briefcase size={16} />, "Proyectos")}
          {link("/messages", <MessageSquare size={16} />, "Comunicación")}
          <div className="section">Organización</div>
          {link("/agents", <Users size={16} />, "Centro de agentes")}
          {link("/org", <Network size={16} />, "Organigrama")}
          <div className="section">Negocio</div>
          {link("/crm", <Contact size={16} />, "CRM")}
          {admin && link("/finance", <PiggyBank size={16} />, "Finanzas")}
          {link("/documents", <FileText size={16} />, "Documentación")}
          <div className="section">Sistema</div>
          {admin && link("/audit", <ScrollText size={16} />, "Auditoría")}
          {admin && link("/settings", <Settings size={16} />, "Configuración")}
        </nav>
        <div style={{ marginTop: "auto" }} className="small muted row">
          <Dot s={worker?.status === "ok" ? "ok" : "down"} /> Worker {worker?.status === "ok" ? "activo" : "detenido"}
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <button className="btn ghost sm menu-btn" onClick={() => setMenu((m) => !m)} aria-label="Abrir menú" aria-expanded={menu}><Menu size={18} /></button>
          <button className="btn primary sm" onClick={() => setModal("client")}><Plus size={14} /> Nuevo cliente</button>
          <button className="btn sm" onClick={() => setModal("objective")}><Target size={14} /> Nuevo objetivo</button>
          <div className="topright">
            <NavLink to="/dashboard" className="row small" title="Alertas abiertas"><BellRing size={16} color={(alerts.data?.length ?? 0) > 0 ? "#fbbf24" : "#5d6a9a"} />{alerts.data?.length ?? 0}</NavLink>
            <Activity size={14} color="#5d6a9a" />
            <span className="small muted">{user?.name} · {user?.role}</span>
            <button className="btn ghost sm" onClick={logout} aria-label="Cerrar sesión"><LogOut size={14} /></button>
          </div>
        </header>
        <main className="content"><Outlet /></main>
      </div>
      {modal === "client" && <NewClientModal onClose={() => setModal(null)} />}
      {modal === "objective" && <NewObjectiveModal onClose={() => setModal(null)} />}
    </div>
  );
}
