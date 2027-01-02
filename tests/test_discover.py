"""Local AI / MCP discovery: loopback only, no command execution, banner when nothing is reachable."""
import json

from app import discover


def test_loopback_urls_only():
    assert discover.is_loopback_url("http://127.0.0.1:11434/v1")
    assert discover.is_loopback_url("http://localhost:1234/v1")
    assert not discover.is_loopback_url("https://api.openai.com/v1")
    assert not discover.is_loopback_url("http://192.168.1.9:11434/v1")
    assert discover._get_json("https://example.com/models") is None


def test_pick_model_prefers_requested_and_skips_embeddings():
    names = ["nomic-embed", "llama3.2:3b", "mistral"]
    assert discover.pick_model(names, "llama3.2:3b") == "llama3.2:3b"
    assert discover.pick_model(names, "llama3.2") == "llama3.2:3b"
    assert "embed" not in discover.pick_model(names)


def test_closed_loopback_port_fails_fast():
    import time
    t = time.time()
    assert discover._get_json("http://127.0.0.1:1/v1/models") is None
    assert time.time() - t < 2.0


def test_timeouts_fit_a_busy_windows_box():
    assert discover.TIMEOUT >= 2.0
    assert discover.RETRY_TIMEOUT >= discover.TIMEOUT
    assert discover.CONNECT_TIMEOUT >= 0.5


def test_best_local_needs_a_model():
    assert discover.best_local([]) is None
    assert discover.best_local([{"id": "ollama", "models": [], "model": ""}]) is None
    row = discover.best_local([{"id": "ollama", "models": ["llama3.2"], "model": "llama3.2"}])
    assert row["id"] == "ollama"


def test_mcp_lists_names_from_a_temp_file(tmp_path, monkeypatch):
    cfg = tmp_path / "mcp.json"
    cfg.write_text(json.dumps({"mcpServers": {"notes": {"command": "secret-bin", "env": {"TOKEN": "abc"}}}}), encoding="utf-8")
    monkeypatch.setattr(discover, "_mcp_paths", lambda: [cfg])
    found = discover.probe_mcp()
    assert found["ok"] and found["count"] == 1
    assert found["servers"][0]["name"] == "notes"
    dumped = json.dumps(found)
    assert "secret-bin" not in dumped and "abc" not in dumped and "TOKEN" not in dumped


def test_offline_status_follows_mock(monkeypatch):
    monkeypatch.setenv("ACS_OFFLINE", "1")
    monkeypatch.setenv("AI_MOCK", "1")
    st = discover.public_status()
    assert st["connected"] and not st["need_connect"]
    monkeypatch.delenv("AI_MOCK", raising=False)
    monkeypatch.delenv("AUTOCLIP_FORCE_MOCK", raising=False)
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    from app import ai_provider as ai
    monkeypatch.setattr(ai, "DEFAULT_BASE_URL", "")
    monkeypatch.setattr(ai, "_saved_local", lambda: {})
    st = discover.public_status()
    assert st["need_connect"] and st["message_key"] == "Connect your AIs"


def test_remote_configured_endpoint_counts_as_connected(monkeypatch):
    monkeypatch.delenv("AI_MOCK", raising=False)
    monkeypatch.setenv("AI_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("AI_MODEL", "gpt-4o-mini")
    live = discover.configured_endpoint_live()
    assert live["ok"] and "openai.com" in live["detail"]


def test_status_need_connect_matches_connected_flag(monkeypatch):
    monkeypatch.setenv("ACS_OFFLINE", "1")
    monkeypatch.setenv("AI_MOCK", "1")
    st = discover.public_status()
    assert st["connected"] is True
    assert st["need_connect"] is False
    monkeypatch.delenv("AI_MOCK", raising=False)
    monkeypatch.delenv("AUTOCLIP_FORCE_MOCK", raising=False)
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    from app import ai_provider as ai
    monkeypatch.setattr(ai, "DEFAULT_BASE_URL", "")
    monkeypatch.setattr(ai, "_saved_local", lambda: {})
    st = discover.public_status()
    assert st["connected"] is False
    assert st["need_connect"] is True
    assert st["message_key"] == "Connect your AIs"


def test_invalidate_clears_cache():
    discover._cache.update(at=1.0, ai=[], mcp={}, configured={"ok": True}, ok=True)
    discover.invalidate()
    assert discover._cache["ai"] is None
    assert discover._cache["ok"] is False
