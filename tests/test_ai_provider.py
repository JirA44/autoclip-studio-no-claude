"""BYO AI provider — mock + config smoke (no network)."""
import asyncio
from pathlib import Path

import pytest

from app import ai_provider as ai
from app import motion, pipeline


def test_mock_available(monkeypatch):
    monkeypatch.setenv("AI_MOCK", "1")
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    a = ai.available()
    assert a["ok"] is True
    assert a["source"] == "mock"


def test_missing_base_url(monkeypatch):
    monkeypatch.delenv("AI_MOCK", raising=False)
    monkeypatch.delenv("AUTOCLIP_FORCE_MOCK", raising=False)
    monkeypatch.delenv("AI_BASE_URL", raising=False)
    monkeypatch.setattr(ai, "DEFAULT_BASE_URL", "")
    monkeypatch.setattr(ai, "_saved_local", lambda: {})
    a = ai.available()
    assert a["ok"] is False
    assert "AI_BASE_URL" in a["detail"]


def test_mock_json_script(monkeypatch):
    monkeypatch.setenv("AI_MOCK", "1")

    async def _run():
        raw = await ai.calc_json("sys", "topic", kind="script")
        data = ai.extract_json(raw)
        assert data["title"]
        assert len(data["scenes"]) >= 2

    asyncio.run(_run())


def test_default_engine_is_classic():
    assert pipeline.default_engine() == "classic"


def test_motion_disabled():
    st = motion.status()
    assert st["ok"] is False
    assert st["code"] == "disabled"
    assert "Quick" in st["detail"] or "disabled" in st["detail"].lower()


def test_message_text_prefers_content():
    assert ai._message_text({"content": "  PONG  ", "reasoning": "think"}) == "PONG"


def test_extract_json_strips_trailing_commas():
    data = ai.extract_json('{"title": "Popcorn", "scenes": [{"text": "Steam pops the hull.",},],}')
    assert data["title"] == "Popcorn"
    assert data["scenes"][0]["text"].startswith("Steam")


def test_message_text_falls_back_to_json_in_reasoning():
    raw = ai._message_text({"content": "", "reasoning": 'Thinking...\n{"ok": true, "ping": "x"}\n'})
    assert ai.extract_json(raw)["ping"] == "x"


def test_motion_create_refuses():
    async def _run():
        with pytest.raises(RuntimeError, match="disabled|Quick"):
            await motion.create("pid", {"topic": "x"}, Path("out.mp4"), lambda *a: None)

    asyncio.run(_run())
