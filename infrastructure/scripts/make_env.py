#!/usr/bin/env python3
"""Genera .env con secretos aleatorios a partir de .env.example. No sobrescribe un .env existente."""
import base64
import os
import re
import secrets
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
env, example = root / ".env", root / ".env.example"
if env.exists():
    print(".env ya existe: no se modifica."); sys.exit(0)
pg = secrets.token_urlsafe(24)
owner_pw = secrets.token_urlsafe(16)
vals = {"POSTGRES_PASSWORD": pg, "AICOS_JWT_SECRET": secrets.token_urlsafe(48), "AICOS_SECRETS_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(), "AICOS_OWNER_PASSWORD": owner_pw}
text = example.read_text()
text = text.replace("postgresql://aicos:CAMBIAME@", f"postgresql://aicos:{pg}@")
for k, v in vals.items():
    text = re.sub(rf"^{k}=.*$", f"{k}={v}", text, flags=re.M)
env.write_text(text)
try:
    os.chmod(env, 0o600)
except OSError:
    pass
print(f".env creado. Usuario propietario: (ver AICOS_OWNER_EMAIL)  contraseña inicial: {owner_pw}\nGuárdala y cámbiala; no se volverá a mostrar.")
