# AI Company OS

Oficina empresarial de agentes de IA con panel visual: 13 agentes (CEO, COO, PM, 9 responsables de departamento y Calidad independiente) que reciben objetivos, planifican, ejecutan con herramientas, se validan entre sí y piden tu aprobación para acciones sensibles.

**Estado: v0.1 funcional, no es "producción lista" en todos los frentes.** Léelo todo en [`documentation/ESTADO.md`](documentation/ESTADO.md) (qué está terminado, probado, pendiente de configuración y no implementado).

> Importante: por defecto los agentes usan un **modelo simulado determinista** (sin IA real, sin red, coste 0). Genera trabajo plantillado para poder operar y probar toda la plataforma. Para trabajo real configura Ollama/Anthropic/OpenAI-compatible en *Configuración → Modelos*.

## Arranque rápido (Docker; Windows 11 + Docker Desktop/WSL2 o Linux)
```bash
./infrastructure/scripts/aicos.sh install      # Windows: .\infrastructure\scripts\aicos.ps1 install
# abre http://localhost:8080  (la contraseña inicial del propietario la imprime make_env.py)
```
## Arranque de desarrollo (sin Docker)
```bash
python -m venv .venv && . .venv/bin/activate && pip install -r backend/requirements-dev.txt
cd backend && uvicorn app.main:app --port 8000          # SQLite, worker embebido, siembra la organización
cd frontend && npm install && npm run dev               # http://localhost:5173 (proxy a :8000)
# login: owner@example.com / owner-dev-password (solo desarrollo; ver .env.example)
```
## Primeros pasos en la interfaz
1. **Oficina**: plano en vivo con los agentes. 2. **Nuevo cliente** → los agentes investigan, analizan, calculan costes y redactan la propuesta; el envío te pide **Aprobación**. 3. En **CRM** pulsa *Cliente acepta* → proyecto de entrega, el PM lo planifica, los departamentos ejecutan, Calidad valida (y rechaza lo defectuoso). 4. Registra el ingreso en **Finanzas** y consulta la rentabilidad.

## Documentación
`documentation/`: ARQUITECTURA · INSTALACION · ADMINISTRACION · USO · SEGURIDAD (informe) · PRUEBAS (informe) · ESTADO (funcionalidades).
