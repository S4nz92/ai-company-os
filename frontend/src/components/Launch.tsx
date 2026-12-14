import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { post } from "../api/client";
import { Modal, useToast } from "./ui";

export function NewClientModal({ onClose }: { onClose: () => void }) {
  const [f, setF] = useState({ company: "", contact_name: "", contact_email: "", industry: "", website: "", need: "", simulate_defect: false });
  const qc = useQueryClient();
  const toast = useToast();
  const nav = useNavigate();
  const m = useMutation({
    mutationFn: () => post<{ project_id: string }>("/api/workflows/client-onboarding", f),
    onSuccess: (r) => { toast("Cliente registrado: los agentes han empezado la preventa", "success"); qc.invalidateQueries(); onClose(); nav(`/projects/${r.project_id}`); },
    onError: (e: Error) => toast(e.message, "error"),
  });
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return (
    <Modal title="Nuevo cliente — flujo de preventa" onClose={onClose}>
      <form className="form" onSubmit={(e: FormEvent) => { e.preventDefault(); m.mutate(); }}>
        <p className="muted small" style={{ margin: 0 }}>Se registrará el cliente en el CRM y los agentes investigarán, analizarán necesidades, calcularán costes y prepararán la propuesta. El envío al cliente requiere tu aprobación.</p>
        <div className="two"><label>Empresa<input value={f.company} onChange={set("company")} required /></label><label>Sector<input value={f.industry} onChange={set("industry")} /></label></div>
        <div className="two"><label>Persona de contacto<input value={f.contact_name} onChange={set("contact_name")} required /></label><label>Email de contacto<input type="email" value={f.contact_email} onChange={set("contact_email")} required /></label></div>
        <label>Web<input value={f.website} onChange={set("website")} placeholder="https://" /></label>
        <label>Necesidad del cliente<textarea value={f.need} onChange={set("need")} required minLength={3} /></label>
        <label style={{ flexDirection: "row", alignItems: "center", gap: 8 }}><input type="checkbox" style={{ width: "auto" }} checked={f.simulate_defect} onChange={(e) => setF({ ...f, simulate_defect: e.target.checked })} />Demostración: provocar un defecto en el entregable de desarrollo para ver actuar a Calidad</label>
        <div className="row"><button className="btn primary" disabled={m.isPending} type="submit">Iniciar preventa</button><button type="button" className="btn" onClick={onClose}>Cancelar</button></div>
      </form>
    </Modal>
  );
}

export function NewObjectiveModal({ onClose }: { onClose: () => void }) {
  const [f, setF] = useState({ title: "", description: "" });
  const qc = useQueryClient();
  const toast = useToast();
  const nav = useNavigate();
  const m = useMutation({
    mutationFn: () => post<{ project_id: string }>("/api/objectives", f),
    onSuccess: (r) => { toast("Objetivo enviado al CEO", "success"); qc.invalidateQueries(); onClose(); nav(`/projects/${r.project_id}`); },
    onError: (e: Error) => toast(e.message, "error"),
  });
  return (
    <Modal title="Nuevo objetivo para la dirección" onClose={onClose}>
      <form className="form" onSubmit={(e: FormEvent) => { e.preventDefault(); m.mutate(); }}>
        <p className="muted small" style={{ margin: 0 }}>El CEO interpreta el objetivo y lo delega al COO, que lo convierte en un plan con tareas, responsables y dependencias.</p>
        <label>Objetivo<input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} required minLength={3} /></label>
        <label>Contexto y criterios de éxito<textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        <div className="row"><button className="btn primary" disabled={m.isPending} type="submit">Enviar a dirección</button><button type="button" className="btn" onClick={onClose}>Cancelar</button></div>
      </form>
    </Modal>
  );
}
