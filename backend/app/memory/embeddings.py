"""Embeddings locales deterministas (hashing trick, 256 dimensiones). Sin dependencias ni red.

Es una recuperación léxica-semántica ligera: suficiente para v1 y reemplazable por embeddings de Ollama/pgvector
(ver documentación: 'pendiente: pgvector en BD')."""
from __future__ import annotations

import hashlib
import math
import re

DIM = 256
_TOKEN = re.compile(r"[a-záéíóúüñ0-9]{2,}", re.I)
_STOP = {"de", "la", "el", "en", "y", "a", "los", "las", "un", "una", "que", "por", "con", "para", "del", "al", "se", "es", "su", "lo", "the", "and", "of", "to"}


def _tokens(text: str) -> list[str]:
    toks = [t.lower() for t in _TOKEN.findall(text)]
    toks = [t for t in toks if t not in _STOP]
    return toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]


def embed(text: str) -> list[float]:
    v = [0.0] * DIM
    for tok in _tokens(text[:20000]):
        h = hashlib.blake2b(tok.encode(), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "big") % DIM
        sign = 1.0 if h[4] & 1 else -1.0
        v[idx] += sign
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / norm, 5) for x in v]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))
