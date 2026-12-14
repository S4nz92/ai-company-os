// Cliente HTTP mínimo. El token JWT se guarda en localStorage (ver documentation/SEGURIDAD.md sobre el compromiso XSS).
export type Obj = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

const TOKEN_KEY = "aicos_token";
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t: string | null) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY));

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function detailToText(d: unknown): string {
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => (x?.msg ? `${(x.loc ?? []).slice(1).join(".")}: ${x.msg}` : String(x))).join("; ");
  return "Error desconocido";
}

export async function api<T = Obj>(path: string, opts: { method?: string; body?: unknown; params?: Record<string, string | number | boolean | undefined | null> } = {}): Promise<T> {
  const url = new URL(path, window.location.origin);
  for (const [k, v] of Object.entries(opts.params ?? {})) if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
  const headers: Record<string, string> = {};
  const tok = getToken();
  if (tok) headers.Authorization = `Bearer ${tok}`;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(url.pathname + url.search, { method: opts.method ?? "GET", headers, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined });
  } catch {
    throw new ApiError(0, "No se puede conectar con el servidor");
  }
  if (res.status === 401 && tok) {
    setToken(null);
    window.dispatchEvent(new Event("aicos:unauthorized"));
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      msg = detailToText((await res.json()).detail);
    } catch {
      /* respuesta sin JSON */
    }
    throw new ApiError(res.status, msg);
  }
  return (await res.json()) as T;
}

export const get = <T = Obj>(path: string, params?: Record<string, string | number | boolean | undefined | null>) => api<T>(path, { params });
export const post = <T = Obj>(path: string, body?: unknown) => api<T>(path, { method: "POST", body: body ?? {} });
export const patch = <T = Obj>(path: string, body?: unknown) => api<T>(path, { method: "PATCH", body: body ?? {} });
export const put = <T = Obj>(path: string, body?: unknown) => api<T>(path, { method: "PUT", body: body ?? {} });
export const del = <T = Obj>(path: string) => api<T>(path, { method: "DELETE" });
