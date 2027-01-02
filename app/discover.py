"""Find local AI endpoints and MCP servers ACS can use, without sending secrets off this computer.

Only loopback HTTP is probed (Ollama, LM Studio, llama.cpp, LocalAI, Jan, GPT4All). MCP discovery
reads local config files and lists server *names* — it never launches those commands and never
posts config contents to a remote URL.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import httpx

from .config import PORT, ROOT

log = logging.getLogger("autoclip.discover")

# Closed ports still fail on CONNECT_TIMEOUT. An open but busy Ollama on Windows
# needs a longer HTTP wait and one retry; 0.45 s flashed Connect your AIs.
TIMEOUT = 4.0
RETRY_TIMEOUT = 16.0
CONNECT_TIMEOUT = 0.8
CACHE_FOR = 12.0
CACHE_FAIL_FOR = 5.0
HTTP_TIMEOUT = httpx.Timeout(TIMEOUT, connect=CONNECT_TIMEOUT)
RETRY_HTTP_TIMEOUT = httpx.Timeout(RETRY_TIMEOUT, connect=CONNECT_TIMEOUT)
_cache: dict = {"at": 0.0, "ai": None, "mcp": None, "ok": False}
_reconnect_lock = threading.Lock()
_reconnect_busy = False

# Typical local OpenAI-compatible servers. ACS's own PORT is skipped so we never treat ourselves as a model host.
PROBES = (
    {"id": "ollama", "label": "Ollama", "base": "http://127.0.0.1:11434/v1",
     "models": "http://127.0.0.1:11434/api/tags", "kind": "ollama"},
    {"id": "lmstudio", "label": "LM Studio", "base": "http://127.0.0.1:1234/v1",
     "models": "http://127.0.0.1:1234/v1/models", "kind": "openai"},
    {"id": "llamacpp", "label": "llama.cpp", "base": "http://127.0.0.1:8080/v1",
     "models": "http://127.0.0.1:8080/v1/models", "kind": "openai"},
    {"id": "localai", "label": "LocalAI", "base": "http://127.0.0.1:8081/v1",
     "models": "http://127.0.0.1:8081/v1/models", "kind": "openai"},
    {"id": "jan", "label": "Jan", "base": "http://127.0.0.1:1337/v1",
     "models": "http://127.0.0.1:1337/v1/models", "kind": "openai"},
    {"id": "gpt4all", "label": "GPT4All", "base": "http://127.0.0.1:4891/v1",
     "models": "http://127.0.0.1:4891/v1/models", "kind": "openai"},
)

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def offline() -> bool:
    return os.environ.get("ACS_OFFLINE", "") == "1" or os.environ.get("AI_MOCK", "") == "1"


def is_loopback_url(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return False
    return host in LOOPBACK


def _port_of(url: str) -> int | None:
    try:
        p = urlparse(url)
        if p.port:
            return p.port
        return 443 if p.scheme == "https" else 80
    except ValueError:
        return None


def _port_open(url: str) -> bool:
    """True when something accepts TCP on this loopback URL. Closed ports time out on Windows."""
    try:
        parsed = urlparse(url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT):
            return True
    except OSError:
        return False


def _http_json(url: str, timeout=None):
    try:
        r = httpx.get(url, timeout=timeout or HTTP_TIMEOUT)
        if r.status_code >= 400:
            return None
        return r.json()
    except Exception:
        return None


def _get_json_once(url: str, timeout: float, http_timeout) -> object:
    # Hung listeners can ignore httpx timeouts on Windows; cap the wait on a daemon thread.
    box: dict = {}

    def _run():
        box["v"] = _http_json(url, http_timeout)

    th = threading.Thread(target=_run, daemon=True)
    th.start()
    th.join(timeout + 0.35)
    return box.get("v")


def _get_json(url: str):
    if not is_loopback_url(url):
        return None
    if not _port_open(url):
        return None
    data = _get_json_once(url, TIMEOUT, HTTP_TIMEOUT)
    if data is not None:
        return data
    # Port is open: Ollama may be busy. Retry once with a longer wait.
    if not _port_open(url):
        return None
    time.sleep(0.2)
    return _get_json_once(url, RETRY_TIMEOUT, RETRY_HTTP_TIMEOUT)


def _ollama_models(data) -> list[str]:
    models = data.get("models") if isinstance(data, dict) else None
    names = []
    for m in models or []:
        if isinstance(m, dict) and m.get("name"):
            names.append(str(m["name"]))
        elif isinstance(m, str):
            names.append(m)
    return names


def _openai_models(data) -> list[str]:
    rows = data.get("data") if isinstance(data, dict) else data
    names = []
    for m in rows or []:
        if isinstance(m, dict) and (m.get("id") or m.get("name")):
            names.append(str(m.get("id") or m.get("name")))
        elif isinstance(m, str):
            names.append(m)
    return names


def pick_model(names: list[str], preferred: str = "") -> str:
    if preferred and preferred in names:
        return preferred
    if preferred:
        for n in names:
            if n == preferred or n.startswith(preferred + ":") or preferred in n:
                return n
    # Prefer a small instruct model when several are present.
    for hint in ("llama3.2", "llama3.1", "qwen2.5", "mistral", "phi"):
        for n in names:
            if hint in n.lower() and "embed" not in n.lower():
                return n
    for n in names:
        if "embed" not in n.lower():
            return n
    return names[0] if names else ""


def _ollama_bin() -> str | None:
    found = shutil.which("ollama")
    if found:
        return found
    extra = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
        Path("D:/Ollama/ollama.exe"),
        Path("/usr/local/bin/ollama"),
        Path.home() / ".ollama" / "ollama",
    ]
    for p in extra:
        if p and p.is_file():
            return str(p)
    return None


def invalidate() -> None:
    """Drop the discovery cache so the next status call probes again."""
    _cache.update(at=0.0, ai=None, mcp=None, configured=None, ok=False)


def ollama_alive() -> bool:
    """True when Ollama answers /api/version. Tags can lag while a model loads."""
    url = "http://127.0.0.1:11434/api/version"
    if not _port_open(url):
        return False
    data = _get_json_once(url, TIMEOUT, HTTP_TIMEOUT)
    return isinstance(data, dict) and bool(data.get("version"))


def ensure_ollama(start: bool = True) -> bool:
    """If Ollama is installed but not answering, start `ollama serve` on this computer only."""
    tags_url = "http://127.0.0.1:11434/api/tags"
    if ollama_alive() or _get_json(tags_url) is not None:
        return True
    if not start or offline():
        return False
    # Port already taken: Ollama is up but busy or hung. Retry, do not start a second serve.
    if _port_open(tags_url):
        for _ in range(3):
            time.sleep(0.6)
            if ollama_alive() or _get_json(tags_url) is not None:
                return True
        return False
    binary = _ollama_bin()
    if not binary:
        return False
    try:
        kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            kwargs["start_new_session"] = True
        subprocess.Popen([binary, "serve"], **kwargs)
    except OSError as e:
        log.info("couldn't start Ollama: %s", e)
        return False
    for _ in range(12):
        time.sleep(0.5)
        if ollama_alive() or _get_json("http://127.0.0.1:11434/api/tags") is not None:
            return True
    return False


def probe_ai(*, start_ollama: bool = False) -> list[dict]:
    """Local OpenAI-compatible servers that answered, with the model ids they listed."""
    if offline() and os.environ.get("ACS_OFFLINE") == "1":
        return []
    found = []
    skip_port = int(PORT) if str(PORT).isdigit() else None
    if start_ollama:
        ensure_ollama(True)
    specs = []
    for spec in PROBES:
        port = _port_of(spec["models"])
        if skip_port and port == skip_port:
            continue
        specs.append(spec)

    def _one(spec):
        data = _get_json(spec["models"])
        names = []
        if data is not None:
            names = _ollama_models(data) if spec["kind"] == "ollama" else _openai_models(data)
        elif spec["kind"] == "ollama" and ollama_alive():
            # Version is up while tags is slow or 500 during a model load.
            ps = _get_json("http://127.0.0.1:11434/api/ps")
            names = _ollama_models(ps) if ps is not None else []
            if not names:
                fallback = os.environ.get("AI_MODEL") or "ollama"
                names = [fallback]
        else:
            return None
        return {
            "id": spec["id"], "label": spec["label"], "base_url": spec["base"],
            "models": names, "model": pick_model(names, os.environ.get("AI_MODEL", "")),
        }

    with ThreadPoolExecutor(max_workers=min(6, len(specs) or 1)) as pool:
        for row in pool.map(_one, specs):
            if row:
                found.append(row)
    return found


def configured_endpoint_live(found: list[dict] | None = None) -> dict:
    """Whether the endpoint ACS is already configured to use answers on this computer or the network."""
    from . import ai_provider as ai

    cfg = ai._cfg()
    if cfg["mock"]:
        return {"ok": True, "detail": "AI mock mode (AI_MOCK=1)", "source": "mock", "models": ["mock"], "model": "mock",
                "base_url": cfg["base_url"]}
    base = cfg["base_url"]
    if not base:
        return {"ok": False, "detail": "No AI endpoint configured", "source": "", "models": [], "model": "", "base_url": ""}
    models_url = base.rstrip("/")
    if models_url.endswith("/v1"):
        models_url = models_url + "/models"
    else:
        models_url = models_url + "/v1/models"
    # Local Ollama also exposes /api/tags
    names: list[str] = []
    parsed = urlparse(base)
    if is_loopback_url(base) and not _port_open(base):
        return {"ok": False, "detail": f"AI endpoint not reachable ({base})", "source": "", "models": [],
                "model": cfg["model"], "base_url": base}
    if is_loopback_url(base) and parsed.port == 11434:
        if found is not None:
            row = next((f for f in found if f.get("id") == "ollama"), None)
            if row:
                names = row.get("models") or []
                return {"ok": True, "detail": f"Ollama · {cfg['model']}", "source": "openai_compat",
                        "models": names, "model": cfg["model"] or pick_model(names), "base_url": base}
            return {"ok": False, "detail": f"AI endpoint not reachable ({base})", "source": "", "models": [],
                    "model": cfg["model"], "base_url": base}
        tags = _get_json("http://127.0.0.1:11434/api/tags")
        if tags is not None:
            names = _ollama_models(tags)
            return {"ok": True, "detail": f"Ollama · {cfg['model']}", "source": "openai_compat",
                    "models": names, "model": cfg["model"] or pick_model(names), "base_url": base}
        if ollama_alive():
            ps = _get_json("http://127.0.0.1:11434/api/ps")
            names = _ollama_models(ps) if ps is not None else []
            model = cfg["model"] or pick_model(names) or (names[0] if names else "")
            return {"ok": True, "detail": f"Ollama · {model or 'running'}", "source": "openai_compat",
                    "models": names, "model": model, "base_url": base}
        # Port is open but tags did not answer: do not wait on /v1/models as well.
        return {"ok": False, "detail": f"AI endpoint not reachable ({base})", "source": "", "models": [],
                "model": cfg["model"], "base_url": base}
    if is_loopback_url(base):
        try:
            r = httpx.get(models_url, timeout=HTTP_TIMEOUT)
            if r.status_code < 400:
                names = _openai_models(r.json())
                host = (parsed.hostname or base)
                return {"ok": True, "detail": f"AI endpoint · {host} · model {cfg['model']}", "source": "openai_compat",
                        "models": names, "model": cfg["model"], "base_url": base}
        except Exception:
            pass
        return {"ok": False, "detail": f"AI endpoint not reachable ({base})", "source": "", "models": names,
                "model": cfg["model"], "base_url": base}
    # Remote BYO (OpenAI, Groq, …): the user configured it. Do not probe with a short timeout and do not
    # treat a slow /models as "no AI". The API key stays on the configured host only, and only for real calls.
    host = parsed.hostname or base
    return {"ok": True, "detail": f"AI endpoint · {host} · model {cfg['model']}", "source": "openai_compat",
            "models": [], "model": cfg["model"], "base_url": base}


def _mcp_paths() -> list[Path]:
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    return [
        ROOT / ".mcp.json",
        home / ".cursor" / "mcp.json",
        home / ".claude" / "mcp.json",
        appdata / "Claude" / "claude_desktop_config.json",
        home / ".config" / "claude" / "mcp.json",
        home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json",
    ]


def _server_names(data) -> list[str]:
    if not isinstance(data, dict):
        return []
    block = data.get("mcpServers") or data.get("servers") or {}
    if isinstance(block, dict):
        return [str(k) for k in block.keys()]
    if isinstance(block, list):
        names = []
        for item in block:
            if isinstance(item, dict) and item.get("name"):
                names.append(str(item["name"]))
            elif isinstance(item, str):
                names.append(item)
        return names
    return []


def probe_mcp() -> dict:
    """Local MCP configs ACS can see. Commands are not executed."""
    servers = []
    files = []
    for path in _mcp_paths():
        try:
            if not path.is_file():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        names = _server_names(data)
        if not names:
            continue
        files.append(str(path.name))
        for name in names:
            servers.append({"name": name, "file": path.name})
    # Unique by name, keep first file.
    seen, unique = set(), []
    for s in servers:
        if s["name"] in seen:
            continue
        seen.add(s["name"])
        unique.append(s)
    return {
        "ok": bool(unique),
        "connected": bool(unique),
        "count": len(unique),
        "servers": unique,
        "files": files,
        "detail": (f"{len(unique)} local MCP server(s)" if unique else "No local MCP config found"),
        "limit": "ACS lists local MCP servers and keeps their names on this computer. Video generation still uses the OpenAI-compatible AI endpoint.",
    }


def snapshot(*, refresh: bool = False, start_ollama: bool = False) -> dict:
    now = time.time()
    ttl = CACHE_FOR if _cache.get("ok") else CACHE_FAIL_FOR
    if not refresh and _cache["ai"] is not None and now - _cache["at"] < ttl:
        return {"ai_found": _cache["ai"], "mcp": _cache["mcp"], "configured": _cache.get("configured")}
    found = probe_ai(start_ollama=start_ollama)
    mcp = probe_mcp()
    configured = configured_endpoint_live(found)
    ok = bool((configured or {}).get("ok") or best_local(found))
    _cache.update(at=now, ai=found, mcp=mcp, configured=configured, ok=ok)
    return {"ai_found": found, "mcp": mcp, "configured": configured}


def reconnect_local() -> bool:
    """If the saved loopback endpoint is down, start Ollama when needed and probe again."""
    if offline() and os.environ.get("ACS_OFFLINE") == "1":
        return False
    from . import ai_provider as ai

    cfg = ai._cfg()
    if cfg.get("mock"):
        return True
    base = cfg.get("base_url") or ""
    if base and not is_loopback_url(base):
        return True
    snap = snapshot()
    if (snap.get("configured") or {}).get("ok") or best_local(snap.get("ai_found")):
        return True
    started = False
    if not base or (urlparse(base).port == 11434) or "11434" in base:
        started = ensure_ollama(True)
    invalidate()
    snap = snapshot(refresh=True, start_ollama=False)
    return bool(started or (snap.get("configured") or {}).get("ok") or best_local(snap.get("ai_found")))


def schedule_reconnect() -> None:
    """Start Ollama / re-probe in the background so /api/status stays responsive."""
    global _reconnect_busy
    if os.environ.get("ACS_OFFLINE") == "1":
        return
    with _reconnect_lock:
        if _reconnect_busy:
            return
        _reconnect_busy = True

    def _run():
        global _reconnect_busy
        try:
            reconnect_local()
        except Exception as e:
            log.info("reconnect failed: %s", e)
        finally:
            with _reconnect_lock:
                _reconnect_busy = False

    threading.Thread(target=_run, daemon=True, name="acs-ai-reconnect").start()


def best_local(found: list[dict] | None = None) -> dict | None:
    rows = found if found is not None else probe_ai()
    for row in rows:
        if row.get("model") or row.get("models"):
            return row
        # A server that answers with an empty model list is not usable yet.
    return None


def ai_connected() -> bool:
    snap = snapshot()
    if snap["configured"] and snap["configured"].get("ok"):
        return True
    return best_local(snap["ai_found"]) is not None


def public_status() -> dict:
    if os.environ.get("ACS_OFFLINE") == "1":
        from . import ai_provider as ai
        a = ai.available()
        mcp = {"ok": False, "connected": False, "count": 0, "servers": [], "files": [],
               "detail": "No local MCP config found", "limit": ""}
        return {
            "connected": bool(a.get("ok")),
            "need_connect": not a.get("ok"),
            "configured": {k: a.get(k) for k in ("ok", "detail", "source", "model", "base_url")} | {"models": []},
            "found": [],
            "mcp": mcp,
            "message_key": "" if a.get("ok") else "Connect your AIs",
        }
    snap = snapshot()
    configured = snap["configured"] or {}
    found = snap["ai_found"] or []
    best = best_local(found)
    connected = bool(configured.get("ok") or best)
    if not connected:
        schedule_reconnect()
    model = configured.get("model") or (best or {}).get("model") or ""
    label = (best or {}).get("label") or ""
    if connected and model and label and label not in str(configured.get("detail") or ""):
        detail = f"{label} · {model}"
    else:
        detail = configured.get("detail") or (f"{label} · {model}" if model else "")
    configured_out = {k: configured.get(k) for k in ("ok", "detail", "source", "model", "base_url", "models")}
    if model:
        configured_out["model"] = model
    if detail:
        configured_out["detail"] = detail
    if connected:
        configured_out["ok"] = True
    return {
        "connected": connected,
        "need_connect": not connected,
        "checking": False,
        "configured": configured_out,
        "found": [{"id": f["id"], "label": f["label"], "base_url": f["base_url"], "model": f["model"],
                   "models": f["models"][:12]} for f in found],
        "mcp": snap["mcp"],
        "message_key": "Connect your AIs" if not connected else "",
    }
