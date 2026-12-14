"""parse_action tolera razonamiento previo (modelos reales) y devuelve la última acción válida."""
from app.agents.runtime import parse_action


def test_plain_json_and_noise():
    assert parse_action('{"tool": "memory_search", "args": {}}')["tool"] == "memory_search"
    assert parse_action("sin json") is None
    assert parse_action('{"otra": 1}') is None


def test_reasoning_before_json_and_last_action_wins():
    txt = 'Pienso en {args} y en {"tool": "a", "args": {}}. Mejor:\n```json\n{"final": {"summary": "ok", "deliverable_doc_id": null}}\n```'
    assert "final" in parse_action(txt)
