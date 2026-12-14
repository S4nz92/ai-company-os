import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { vi } from "vitest";
import { api, setToken } from "../api/client";
import { Login } from "../features/auth/Login";
import { AuthProvider } from "../features/auth/AuthContext";
import { ToastProvider } from "../components/ui";
import { ApprovalsPage } from "../features/approvals/Approvals";
import { KanbanBoard } from "../features/tasks/Tasks";
import { App } from "../App";

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
const wrap = (ui: React.ReactNode, route = "/") => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[route]}><ToastProvider><AuthProvider>{ui}</AuthProvider></ToastProvider></MemoryRouter>
  </QueryClientProvider>
);
afterEach(() => vi.unstubAllGlobals());

describe("cliente API", () => {
  it("adjunta el token y propaga errores del backend", async () => {
    setToken("abc");
    const f = vi.fn().mockReturnValue(json({ detail: "Nope" }, 403));
    vi.stubGlobal("fetch", f);
    await expect(api("/api/x")).rejects.toThrow("Nope");
    expect(f.mock.calls[0][1].headers.Authorization).toBe("Bearer abc");
  });
  it("un 401 limpia el token y avisa", async () => {
    setToken("abc");
    const h = vi.fn();
    window.addEventListener("aicos:unauthorized", h);
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(json({ detail: "x" }, 401)));
    await expect(api("/api/x")).rejects.toThrow();
    expect(localStorage.getItem("aicos_token")).toBeNull();
    expect(h).toHaveBeenCalled();
  });
  it("error de red legible", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("x")));
    await expect(api("/api/x")).rejects.toThrow("No se puede conectar");
  });
});

describe("login", () => {
  it("envía credenciales y muestra el error", async () => {
    const f = vi.fn().mockReturnValue(json({ detail: "Credenciales incorrectas" }, 401));
    vi.stubGlobal("fetch", f);
    render(wrap(<Login />));
    await userEvent.type(screen.getByLabelText("Email"), "a@b.es");
    await userEvent.type(screen.getByLabelText("Contraseña"), "mala");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Credenciales incorrectas");
    expect(JSON.parse(f.mock.calls[0][1].body)).toEqual({ email: "a@b.es", password: "mala" });
  });
  it("sin sesión la app muestra el login", async () => {
    render(wrap(<App />));
    expect(await screen.findByRole("button", { name: "Entrar" })).toBeInTheDocument();
  });
});

describe("aprobaciones", () => {
  const ap = { id: "1", action_key: "send_proposal", level: 2, status: "pending", description: "Enviar la propuesta PRE-0001 a marta@x.es", requester_name: "Carla", task_title: "Enviar", project_code: "PRJ-1", project_name: "P", estimated_cost: 0, affected_data: ["email:marta@x.es"], risks: ["Compromiso comercial"], payload: { to: "marta@x.es" }, created_at: new Date().toISOString(), expires_at: new Date().toISOString() };
  it("muestra contexto y envía la decisión", async () => {
    setToken("t");
    const f = vi.fn((url: string, init?: RequestInit) => {
      if (url.startsWith("/api/auth/me")) return json({ id: "u", role: "owner", name: "O" });
      if (init?.method === "POST") return json({ ...ap, status: "approved" });
      return json([ap]);
    });
    vi.stubGlobal("fetch", f);
    render(wrap(<ApprovalsPage />));
    expect(await screen.findByText(/Enviar la propuesta PRE-0001/)).toBeInTheDocument();
    expect(screen.getByText("Compromiso comercial")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: /Aprobar/ })).toBeEnabled());
    await userEvent.click(screen.getByRole("button", { name: /Aprobar/ }));
    await waitFor(() => expect(f.mock.calls.some((c) => String(c[0]).includes("/resolve") && JSON.parse(String(c[1]?.body)).decision === "approve")).toBe(true));
  });
  it("estado vacío", async () => {
    setToken("t");
    vi.stubGlobal("fetch", vi.fn((u: string) => (u.startsWith("/api/auth/me") ? json({ role: "owner" }) : json([]))));
    render(wrap(<ApprovalsPage />));
    expect(await screen.findByText("No hay aprobaciones pendientes")).toBeInTheDocument();
  });
  it("rechazar exige nota", async () => {
    setToken("t");
    vi.stubGlobal("fetch", vi.fn((u: string) => (u.startsWith("/api/auth/me") ? json({ role: "owner" }) : json([ap]))));
    render(wrap(<ApprovalsPage />));
    expect(await screen.findByRole("button", { name: /Rechazar/ })).toBeDisabled();
  });
});

describe("kanban", () => {
  it("agrupa tareas por estado", () => {
    const tasks = [{ id: "1", title: "A", status: "completed", priority: "high" }, { id: "2", title: "B", status: "blocked", priority: "low" }, { id: "3", title: "C", status: "completed", priority: "low" }];
    render(<KanbanBoard tasks={tasks} onOpen={() => {}} />);
    expect(screen.getByTestId("col-completed").textContent).toContain("A");
    expect(screen.getByTestId("col-completed").textContent).toContain("C");
    expect(screen.getByTestId("col-blocked").textContent).toContain("B");
  });
});
