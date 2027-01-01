"""First-run autoconfig: language from the OS, saved local AI, no overwrite of .env."""
from app import autoconfig, db, settings


def test_norm_lang_accepts_fr_en_vi():
    assert autoconfig._norm_lang("fr-FR") == "fr"
    assert autoconfig._norm_lang("en_US") == "en"
    assert autoconfig._norm_lang("vi") == "vi"
    assert autoconfig._norm_lang("de") == ""


def test_ensure_language_persists(monkeypatch):
    settings.put("ui", {"lang": ""})
    monkeypatch.setenv("ACS_LANG", "fr")
    assert autoconfig.ensure_language() == "fr"
    assert settings.get("ui")["lang"] == "fr"
    settings.put("ui", {"lang": "en"})
    assert autoconfig.ensure_language() == "en"


def test_saved_local_ai_is_loopback_only():
    autoconfig.persist_local_ai("https://api.openai.com/v1", "gpt", "openai")
    assert autoconfig.saved_local_ai().get("base_url") in (None, "")
    autoconfig.persist_local_ai("http://127.0.0.1:11434/v1", "llama3.2", "ollama")
    saved = autoconfig.saved_local_ai()
    assert saved["base_url"].startswith("http://127.0.0.1:11434")
    assert saved["model"] == "llama3.2"


def test_env_wins_over_saved(monkeypatch):
    autoconfig.persist_local_ai("http://127.0.0.1:11434/v1", "llama3.2", "ollama")
    monkeypatch.setenv("AI_BASE_URL", "http://127.0.0.1:1234/v1")
    autoconfig.apply_saved_ai_to_env()
    import os
    assert os.environ["AI_BASE_URL"] == "http://127.0.0.1:1234/v1"


def test_run_marks_done_and_fills_defaults(monkeypatch):
    monkeypatch.setenv("ACS_OFFLINE", "1")
    report = autoconfig.run(start_ollama=False)
    assert report["lang"] in autoconfig.UI_LANGS
    state = db.get_setting("autoconfig")
    assert state and state.get("done") is True
    again = autoconfig.run(start_ollama=False)
    assert again["first_run"] is False
