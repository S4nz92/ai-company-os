import { useState, type FormEvent } from "react";
import { useAuth } from "./AuthContext";

export function Login() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try { await login(email, password); } catch (err) { setError(err instanceof Error ? err.message : "Error"); } finally { setBusy(false); }
  }
  return (
    <div className="login">
      <form className="card form" onSubmit={submit} aria-label="Inicio de sesión">
        <div className="brand" style={{ padding: 0 }}><div className="logo">🏢</div><div>AI Company OS<small>Centro de dirección</small></div></div>
        <label>Email<input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
        <label>Contraseña<input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
        {error && <div className="err" role="alert">{error}</div>}
        <button className="btn primary" disabled={busy} type="submit">{busy ? "Entrando…" : "Entrar"}</button>
      </form>
    </div>
  );
}
