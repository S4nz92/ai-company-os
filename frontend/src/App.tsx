import { Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { Loading } from "./components/ui";
import { useAuth, isAdmin } from "./features/auth/AuthContext";
import { Login } from "./features/auth/Login";
import { OfficePage } from "./features/office/Office";
import { DashboardPage } from "./features/dashboard/Dashboard";
import { OrgChartPage } from "./features/org/OrgChart";
import { AgentsPage } from "./features/agents/Agents";
import { ProjectsPage, ProjectDetailPage } from "./features/projects/Projects";
import { TasksPage } from "./features/tasks/Tasks";
import { ApprovalsPage } from "./features/approvals/Approvals";
import { MessagesPage } from "./features/messages/Messages";
import { CrmPage } from "./features/crm/Crm";
import { FinancePage } from "./features/finance/Finance";
import { DocumentsPage } from "./features/documents/Documents";
import { AuditPage } from "./features/audit/Audit";
import { SettingsPage } from "./features/settings/Settings";

export function App() {
  const { user, loading } = useAuth();
  if (loading) return <Loading label="Iniciando sesión…" />;
  if (!user) return <Login />;
  const admin = isAdmin(user);
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<OfficePage />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="org" element={<OrgChartPage />} />
        <Route path="agents" element={<AgentsPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="projects/:id" element={<ProjectDetailPage />} />
        <Route path="tasks" element={<TasksPage />} />
        <Route path="approvals" element={<ApprovalsPage />} />
        <Route path="messages" element={<MessagesPage />} />
        <Route path="crm" element={<CrmPage />} />
        <Route path="finance" element={admin ? <FinancePage /> : <Navigate to="/" />} />
        <Route path="documents" element={<DocumentsPage />} />
        <Route path="audit" element={admin ? <AuditPage /> : <Navigate to="/" />} />
        <Route path="settings" element={admin ? <SettingsPage /> : <Navigate to="/" />} />
        <Route path="*" element={<Navigate to="/" />} />
      </Route>
    </Routes>
  );
}
