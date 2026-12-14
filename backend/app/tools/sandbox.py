"""Ejecución de código Python en un proceso hijo con aislamiento básico.

Controles: entorno vacío, directorio temporal propio, modo aislado (-I), límites rlimit (CPU, memoria, ficheros, procesos),
timeout, salida truncada y, si el kernel lo permite, red desactivada (unshare -n). NO es un contenedor: para código de
terceros no confiable usar un sandbox de contenedor/microVM (pendiente, ver documentación)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from functools import lru_cache

from ..core.config import get_settings

# shortcut: en Windows (solo desarrollo local) no hay rlimit/unshare/setuid: se ejecuta SIN aislamiento; usar Docker (Linux) para el sandbox real.
POSIX = os.name == "posix"
if POSIX:
    import resource


@dataclass
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    network_isolated: bool


@lru_cache
def _can_unshare_net() -> bool:
    if not POSIX or not shutil.which("unshare"):
        return False
    try:
        return subprocess.run(["unshare", "-n", "true"], capture_output=True, timeout=5).returncode == 0
    except Exception:
        return False


_NOBODY = 65534


def _limits() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024 * 1024, 768 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (5 * 1024 * 1024, 5 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
    os.setsid()


# Arranque del hijo: si corre como root (tras `unshare -n`) baja a 'nobody' ANTES de ejecutar el código del agente.
_BOOT = (
    "import os, sys\n"
    "if hasattr(os, 'geteuid') and os.geteuid() == 0:\n"
    "    os.setgroups([]); os.setgid(65534); os.setuid(65534)\n"
    "p = sys.argv[1]; src = open(p).read(); sys.argv = [p]\n"
    "exec(compile(src, p, 'exec'), {'__name__': '__main__', '__file__': p})\n"
)


def run_python(code: str, timeout: int | None = None) -> SandboxResult:
    timeout = min(timeout or get_settings().sandbox_timeout_seconds, 60)
    isolated = _can_unshare_net()
    with tempfile.TemporaryDirectory(prefix="aicos-sbx-") as d:
        path = os.path.join(d, "main.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)
        os.chmod(d, 0o755)
        os.chmod(path, 0o644)
        if POSIX and os.geteuid() == 0:
            os.chown(d, _NOBODY, _NOBODY)
        cmd = [sys.executable, "-I", "-B", "-c", _BOOT, path]
        if isolated:
            cmd = ["unshare", "-n", *cmd]
        try:
            env = {"PATH": "/usr/bin:/bin", "HOME": d, "PYTHONIOENCODING": "utf-8"}
            if not POSIX:
                env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "")
            p = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True,
                               timeout=timeout, preexec_fn=_limits if POSIX else None)
            return SandboxResult(p.returncode, p.stdout[-8000:], p.stderr[-8000:], False, isolated)
        except subprocess.TimeoutExpired as e:
            return SandboxResult(-9, (e.stdout or b"").decode(errors="ignore")[-2000:] if isinstance(e.stdout, bytes) else "", "Timeout superado", True, isolated)
