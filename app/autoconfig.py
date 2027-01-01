"""First-run defaults so ACS can start without hunting through settings.

Safe choices only: data folders (already created), UI language from the OS/browser when unset,
local AI endpoints found on loopback, MCP listing. Explicit `.env` values always win. Nothing
is written outside DATA_DIR / the local SQLite settings. Secrets are never copied into logs.
"""
from __future__ import annotations

import locale
import logging
import os
from pathlib import Path

from . import db, discover, settings
from .config import DATA_DIR, ROOT

log = logging.getLogger("autoclip.autoconfig")

UI_LANGS = ("fr", "en", "vi")
VIDEO_LANG = {"fr": "French", "en": "English", "vi": "Vietnamese"}
STATE_KEY = "autoconfig"
LOCAL_AI_KEY = "cfg.local_ai"


def os_lang() -> str:
    for raw in (os.environ.get("ACS_LANG"), os.environ.get("LANG"), os.environ.get("LC_ALL"),
                locale.getlocale()[0] if locale.getlocale() else None):
        code = _norm_lang(raw)
        if code:
            return code
    if os.name == "nt":
        try:
            import ctypes
            lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            primary = lid & 0xFF
            # 0x0C French, 0x09 English, 0x2A Vietnamese
            return {0x0C: "fr", 0x09: "en", 0x2A: "vi"}.get(primary, "en")
        except Exception:
            pass
    return "en"


def _norm_lang(raw) -> str:
    text = str(raw or "").strip().replace("_", "-").lower()
    if not text:
        return ""
    short = text.split(".")[0].split("-")[0]
    return short if short in UI_LANGS else ""


def saved_local_ai() -> dict:
    data = db.get_setting(LOCAL_AI_KEY, {}) or {}
    return data if isinstance(data, dict) else {}


def apply_saved_ai_to_env() -> dict:
    """If `.env` did not set AI_BASE_URL, reuse the endpoint found on a previous run."""
    saved = saved_local_ai()
    if os.environ.get("AI_BASE_URL"):
        return saved
    base = (saved.get("base_url") or "").rstrip("/")
    model = saved.get("model") or ""
    if base and discover.is_loopback_url(base):
        os.environ["AI_BASE_URL"] = base
        if model and not os.environ.get("AI_MODEL"):
            os.environ["AI_MODEL"] = model
    return saved


def persist_local_ai(base_url: str, model: str, source: str):
    if not discover.is_loopback_url(base_url):
        return
    db.set_setting(LOCAL_AI_KEY, {"base_url": base_url.rstrip("/"), "model": model, "source": source})


def connect_found_ai(*, start_ollama: bool = True) -> dict | None:
    """Probe loopback AI servers and, when `.env` has no endpoint, attach the first usable one."""
    apply_saved_ai_to_env()
    env_base = (os.environ.get("AI_BASE_URL") or "").rstrip("/")
    found = discover.probe_ai(start_ollama=start_ollama and not env_base)
    if env_base:
        live = discover.configured_endpoint_live()
        if live.get("ok"):
            cfg = settings.get("claude")
            if not cfg.get("source"):
                settings.put("claude", {**cfg, "source": "openai_compat",
                                        "model": os.environ.get("AI_MODEL") or cfg.get("model") or "byo-ai",
                                        "motion_model": "disabled", "designer_model": "disabled"})
            return {"base_url": env_base, "model": os.environ.get("AI_MODEL") or "", "source": "env", "live": True}
        # Env points at a local server that is down: try to start Ollama, then fall through to a scan.
        if discover.is_loopback_url(env_base) and start_ollama:
            discover.ensure_ollama(True)
            live = discover.configured_endpoint_live()
            if live.get("ok"):
                return {"base_url": env_base, "model": os.environ.get("AI_MODEL") or "", "source": "env", "live": True}
        return {"base_url": env_base, "model": os.environ.get("AI_MODEL") or "", "source": "env", "live": False}

    best = discover.best_local(found)
    if not best:
        return None
    model = best.get("model") or discover.pick_model(best.get("models") or [])
    if not model:
        return None
    os.environ["AI_BASE_URL"] = best["base_url"]
    os.environ["AI_MODEL"] = model
    persist_local_ai(best["base_url"], model, best["id"])
    cfg = settings.get("claude")
    settings.put("claude", {**cfg, "source": "openai_compat", "model": model,
                            "motion_model": "disabled", "designer_model": "disabled"})
    log.info("autoconfig: connected local %s model %s", best["id"], model)
    return {"base_url": best["base_url"], "model": model, "source": best["id"], "live": True}


def ensure_language(requested: str = "") -> str:
    ui = settings.get("ui")
    lang = _norm_lang(requested) or _norm_lang(ui.get("lang")) or os_lang()
    if ui.get("lang") != lang:
        settings.put("ui", {**ui, "lang": lang})
    return lang


def run(*, start_ollama: bool = True) -> dict:
    """Apply first-run defaults. Safe to call on every start: later runs stay silent."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    done = db.get_setting(STATE_KEY, {}) or {}
    if not isinstance(done, dict):
        done = {}
    lang = ensure_language()
    ai = None
    mcp = discover.probe_mcp()
    if os.environ.get("ACS_OFFLINE") != "1":
        try:
            ai = connect_found_ai(start_ollama=start_ollama)
        except Exception as e:
            log.info("autoconfig AI scan failed: %s", e)
    else:
        apply_saved_ai_to_env()
    report = {
        "lang": lang,
        "video_language": VIDEO_LANG.get(lang, "English"),
        "ai": ai,
        "mcp": {"count": mcp.get("count", 0), "ok": mcp.get("ok", False)},
        "data_dir": str(DATA_DIR),
        "root": str(ROOT),
        "first_run": not done.get("done"),
    }
    db.set_setting(STATE_KEY, {"done": True, "lang": lang, "ai": (ai or {}).get("source", ""),
                               "mcp": mcp.get("count", 0)})
    # Default footage/music already have settings.DEFAULTS; persist them so Connections is filled in.
    for section in settings.DEFAULTS:
        if db.get_setting(f"cfg.{section}") is None:
            settings.put(section, settings.get(section))
    return report


def public() -> dict:
    ui = settings.get("ui")
    return {
        "lang": ui.get("lang") or os_lang(),
        "ui_langs": list(UI_LANGS),
        "video_language": VIDEO_LANG.get(ui.get("lang") or os_lang(), "English"),
        "saved_ai": {k: saved_local_ai().get(k) for k in ("base_url", "model", "source")},
        "state": db.get_setting(STATE_KEY, {}) or {},
    }
