import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post, type Obj } from "../../api/client";
import { Badge, Card, Empty, ErrorBox, Loading, Markdown, Modal, fmtDate, useToast } from "../../components/ui";
import { useAuth, isManager } from "../auth/AuthContext";

export function DocumentsPage() {
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const [version, setVersion] = useState<number | undefined>();
  const [creating, setCreating] = useState(false);
  const { user } = useAuth();
  const list = useQuery({ queryKey: ["documents", q], queryFn: () => get<Obj[]>("/api/documents", { q }), refetchInterval: 6000 });
  const doc = useQuery({ queryKey: ["doc", sel, version], queryFn: () => get(`/api/documents/${sel}`, { version }), enabled: !!sel });
  const mem = useQuery({ queryKey: ["memory-stats"], queryFn: () => get("/api/memory/stats") });
  if (list.isLoading) return <Loading />;
  if (list.error) return <ErrorBox error={list.error} />;
  const folders = [...new Set((list.data ?? []).map((d) => d.folder))];
  return (
    <>
      <div className="page-head"><div><h1>Documentación</h1><p>Repositorio versionado, con clasificación y control de acceso. Búsqueda por título y contenido.</p></div>
        <div className="row"><input style={{ width: 240 }} placeholder="Buscar en documentos…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar documentos" />{isManager(user) && <button className="btn primary" onClick={() => setCreating(true)}>+ Documento</button>}</div></div>
      <div className="row small muted" style={{ marginBottom: 12 }}>Memoria: <Badge color="blue">operativa {mem.data?.by_tier?.operational ?? 0}</Badge><Badge color="purple">conocimiento {mem.data?.by_tier?.knowledge ?? 0}</Badge><Badge color="amber">histórica {mem.data?.by_tier?.historical ?? 0}</Badge>{(mem.data?.stale ?? 0) > 0 && <Badge color="red">{mem.data?.stale} obsoletos por revisar</Badge>}</div>
      <div className="grid" style={{ gridTemplateColumns: "340px 1fr" }}>
        <div className="stack">
          {(list.data ?? []).length === 0 ? <Empty title="No hay documentos" hint="Los agentes guardan aquí sus entregables." /> : folders.map((f) => (
            <div key={f}><div className="small faint" style={{ margin: "4px 0" }}>📁 {f}</div>
              {(list.data ?? []).filter((d) => d.folder === f).map((d) => <div key={d.id} className="list-item click" style={{ marginBottom: 6, borderColor: sel === d.id ? "var(--accent)" : undefined }} onClick={() => { setSel(d.id); setVersion(undefined); }}><strong>{d.title}</strong><div className="row small muted"><Badge>{d.doc_type}</Badge><span>v{d.current_version}</span>{d.classification !== "internal" && <Badge color="red">{d.classification}</Badge>}</div></div>)}</div>))}
        </div>
        <Card>
          {!sel ? <Empty title="Selecciona un documento" icon="📄" /> : doc.isLoading ? <Loading /> : doc.data && (
            <div className="stack">
              <div className="row between"><h2 style={{ margin: 0 }}>{doc.data.title}</h2>
                <select style={{ width: 200 }} value={doc.data.shown_version} onChange={(e) => setVersion(Number(e.target.value))} aria-label="Versión">{doc.data.versions.map((v: Obj) => <option key={v.id} value={v.version}>v{v.version} · {fmtDate(v.created_at)} · {v.author_type}</option>)}</select></div>
              <div className="small muted">Etiquetas: {(doc.data.tags ?? []).join(", ") || "—"} · {doc.data.versions.length} versiones · {doc.data.versions.find((v: Obj) => v.version === doc.data.shown_version)?.change_note}</div>
              {doc.data.doc_type === "code" ? <pre>{doc.data.content}</pre> : <Markdown text={doc.data.content} />}
            </div>
          )}
        </Card>
      </div>
      {creating && <NewDoc onClose={() => setCreating(false)} />}
    </>
  );
}

function NewDoc({ onClose }: { onClose: () => void }) {
  const [f, setF] = useState({ title: "", content: "", classification: "internal" });
  const qc = useQueryClient();
  const toast = useToast();
  const m = useMutation({ mutationFn: () => post("/api/documents", f), onSuccess: () => { toast("Documento creado", "success"); qc.invalidateQueries({ queryKey: ["documents"] }); onClose(); }, onError: (e: Error) => toast(e.message, "error") });
  return (
    <Modal title="Nuevo documento" onClose={onClose}>
      <form className="form" onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
        <label>Título<input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} required /></label>
        <label>Clasificación<select value={f.classification} onChange={(e) => setF({ ...f, classification: e.target.value })}><option value="public">Pública</option><option value="internal">Interna</option><option value="confidential">Confidencial</option></select></label>
        <label>Contenido (Markdown)<textarea style={{ minHeight: 200 }} value={f.content} onChange={(e) => setF({ ...f, content: e.target.value })} required /></label>
        <div className="row"><button className="btn primary" disabled={m.isPending}>Guardar</button><button type="button" className="btn" onClick={onClose}>Cancelar</button></div>
      </form>
    </Modal>
  );
}
