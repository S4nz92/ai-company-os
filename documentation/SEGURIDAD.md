# Informe de seguridad (v0.1)
## Controles implementados y verificados por pruebas automáticas
Autenticación JWT+bcrypt con límite de intentos · RBAC de 4 roles · política default-deny en backend con aprobaciones específicas, caducables, revocables y de un solo uso · autorización L3 solo propietario · secretos de proveedores cifrados (Fernet), nunca devueltos por API, redactados en logs y auditoría · rechazo de credenciales en documentos/memoria creados por agentes · contenido web envuelto como no confiable + detector de inyección + auditoría · protección SSRF (IP privadas, esquemas) en `web_fetch` · sandbox de código: entorno vacío, rlimits, timeout, usuario `nobody`, sin red (`unshare -n`) cuando el kernel lo permite · auditoría encadenada con detección de manipulación · cabeceras de seguridad · validación de entradas (Pydantic + JSON Schema por herramienta) · control de acceso a documentos confidenciales · límites de coste por tarea y mensual.
## Limitaciones conocidas (honestas)
1. **HTTPS**: no lo termina la app; requiere proxy inverso.
2. **Sandbox**: aislamiento por proceso, no contenedor/microVM. No ejecutar código de terceros no confiable con él. En Docker el worker corre como usuario no root.
3. **Token en localStorage** (riesgo XSS aceptado en v1; no hay contenido HTML sin sanear: el Markdown propio no renderiza HTML).
4. **Sin 2FA/SSO**, sin rotación automática de claves, sin cifrado de BD en reposo (usar cifrado de disco/volumen).
5. **Prompt injection**: la defensa fuerte es estructural (políticas/aprobaciones/permisos en backend), no la detección por patrones, que es heurística y evadible.
6. Permisos por departamento: solo aplican a documentos confidenciales y herramientas/acciones por agente; el resto de listados es visible a cualquier usuario autenticado.
7. La cadena de auditoría detecta manipulación pero un atacante con acceso total a BD podría recalcularla; para garantías fuertes exportar el hash final a un sistema externo.
8. No se ha realizado auditoría de seguridad externa ni pruebas de carga.
