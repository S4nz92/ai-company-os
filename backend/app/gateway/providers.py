"""Proveedores de modelos. Cada uno traduce una petición común a la API real del proveedor."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx


@dataclass
class LLMResult:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    raw: dict = field(default_factory=dict)


class ProviderError(Exception):
    pass


class Provider(Protocol):
    def chat(self, *, base_url: str | None, api_key: str | None, model: str, messages: list[dict], max_tokens: int, temperature: float,
             timeout: float, meta: dict | None, config: dict) -> LLMResult: ...


def _approx_tokens(s: str) -> int:
    return max(1, len(s) // 4)


class MockProvider:
    """Proveedor SIMULADO determinista (sin red ni coste). Genera trabajo plantillado según el puesto del agente.
    No es inteligencia real: sirve para operar y probar la plataforma sin credenciales."""

    def chat(self, *, messages, meta, **_) -> LLMResult:  # type: ignore[override]
        from ..agents.mock_llm import respond

        text = respond(meta or {}, messages)
        return LLMResult(text=text, tokens_in=_approx_tokens("".join(m["content"] for m in messages)), tokens_out=_approx_tokens(text))


class OllamaProvider:
    def chat(self, *, base_url, model, messages, max_tokens, temperature, timeout, config, **_) -> LLMResult:  # type: ignore[override]
        url = (base_url or "http://localhost:11434").rstrip("/") + "/api/chat"
        body = {"model": model, "messages": messages, "stream": False, "options": {"temperature": temperature, "num_predict": max_tokens}}
        if config.get("json_mode", True):
            body["format"] = "json"
        r = _post(url, body, {}, timeout, config)
        d = r.json()
        return LLMResult(text=d.get("message", {}).get("content", ""), tokens_in=d.get("prompt_eval_count", 0), tokens_out=d.get("eval_count", 0), raw=d)


class OpenAICompatProvider:
    def chat(self, *, base_url, api_key, model, messages, max_tokens, temperature, timeout, config, **_) -> LLMResult:  # type: ignore[override]
        url = (base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        body: dict[str, Any] = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
        r = _post(url, body, headers, timeout, config)
        d = r.json()
        u = d.get("usage", {})
        try:
            text = d["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError) as e:
            raise ProviderError("Respuesta inesperada del proveedor") from e
        return LLMResult(text=text, tokens_in=u.get("prompt_tokens", 0), tokens_out=u.get("completion_tokens", 0), raw=d)


class AnthropicProvider:
    def chat(self, *, base_url, api_key, model, messages, max_tokens, temperature, timeout, config, **_) -> LLMResult:  # type: ignore[override]
        if not api_key:
            raise ProviderError("Falta la API key del proveedor Anthropic (configúrala en Ajustes → Proveedores)")
        url = (base_url or "https://api.anthropic.com").rstrip("/") + "/v1/messages"
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        conv = [m for m in messages if m["role"] != "system"]
        body = {"model": model, "max_tokens": max_tokens, "temperature": temperature, "messages": conv}
        if system:
            body["system"] = system
        headers = {"x-api-key": api_key, "anthropic-version": config.get("api_version", "2023-06-01")}
        r = _post(url, body, headers, timeout, config)
        d = r.json()
        text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
        u = d.get("usage", {})
        return LLMResult(text=text, tokens_in=u.get("input_tokens", 0), tokens_out=u.get("output_tokens", 0), raw=d)


_transport: httpx.BaseTransport | None = None  # inyectable en tests


def set_transport(t: httpx.BaseTransport | None) -> None:
    global _transport
    _transport = t


def _post(url: str, body: dict, headers: dict, timeout: float, config: dict) -> httpx.Response:
    try:
        with httpx.Client(timeout=timeout, transport=_transport) as c:
            r = c.post(url, json=body, headers=headers)
    except httpx.HTTPError as e:
        raise ProviderError(f"Error de red con el proveedor: {type(e).__name__}") from e
    if r.status_code >= 400:
        raise ProviderError(f"El proveedor respondió HTTP {r.status_code}: {r.text[:200]}")
    return r


PROVIDERS: dict[str, Provider] = {
    "mock": MockProvider(), "ollama": OllamaProvider(), "openai_compat": OpenAICompatProvider(), "anthropic": AnthropicProvider(),
}
