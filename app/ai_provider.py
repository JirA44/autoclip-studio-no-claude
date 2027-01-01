"""Bring-your-own AI — OpenAI-compatible chat completions.

Configure via environment (or Connections UI fields mapped to the same keys):

    AI_BASE_URL   e.g. https://api.openai.com/v1  or  http://127.0.0.1:11434/v1
    AI_API_KEY    bearer token (optional for local Ollama)
    AI_MODEL      model id
    AI_MOCK=1     offline smoke (no network)

Any OpenAI-compatible endpoint works (OpenAI, Groq, OpenRouter, Ollama, LM Studio,
vLLM, custom HTTP gateway). Anthropic is only used if *you* point AI_BASE_URL at
an Anthropic-compatible proxy — this fork does not embed the Claude Agent SDK.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

import httpx

DEFAULT_BASE_URL = os.environ.get("AI_BASE_URL", "").rstrip("/")
DEFAULT_API_KEY = os.environ.get("AI_API_KEY", "")
DEFAULT_MODEL = os.environ.get("AI_MODEL", "gpt-4o-mini")


def _saved_local() -> dict:
    """Loopback AI saved by autoconfig. Empty if nothing is stored."""
    try:
        from . import autoconfig
        saved = autoconfig.saved_local_ai() or {}
    except Exception:
        return {}
    base = str(saved.get("base_url") or "").rstrip("/")
    if not base:
        return {}
    host = base.replace("https://", "").replace("http://", "").split("/")[0].split(":")[0]
    if host not in ("127.0.0.1", "localhost", "::1"):
        return {}
    return {"base_url": base, "model": str(saved.get("model") or "")}


def _cfg() -> dict[str, str]:
    saved = _saved_local()
    return {
        "base_url": (os.environ.get("AI_BASE_URL") or DEFAULT_BASE_URL or saved.get("base_url") or "").rstrip("/"),
        "api_key": os.environ.get("AI_API_KEY") or DEFAULT_API_KEY or "",
        "model": os.environ.get("AI_MODEL") or saved.get("model") or DEFAULT_MODEL or "gpt-4o-mini",
        "mock": os.environ.get("AI_MOCK", "") == "1" or os.environ.get("AUTOCLIP_FORCE_MOCK", "") == "1",
    }


def available() -> dict[str, Any]:
    c = _cfg()
    if c["mock"]:
        return {"ok": True, "detail": "AI mock mode (AI_MOCK=1)", "source": "mock", **{k: c[k] for k in ("base_url", "model")}}
    if c["base_url"]:
        host = c["base_url"].replace("https://", "").replace("http://", "").split("/")[0]
        return {"ok": True, "detail": f"AI endpoint · {host} · model {c['model']}", "source": "openai_compat",
                "base_url": c["base_url"], "model": c["model"]}
    return {"ok": False, "detail": "Set AI_BASE_URL (+ optional AI_API_KEY) and AI_MODEL", "source": "",
            "base_url": "", "model": c["model"]}


def status_text() -> str:
    a = available()
    return a.get("detail") or "AI not configured"


def _mock_json(kind: str, prompt: str) -> str:
    if kind in ("script", "episode"):
        topic = "the requested topic"
        m = re.search(r"Topic:\s*(.+)", prompt or "")
        if m:
            topic = m.group(1).strip().split("\n")[0][:80]
        return json.dumps({
            "title": f"Smoke: {topic}"[:90],
            "scenes": [
                {"text": f"Here is why {topic} matters, in one clear hook that names the subject.", "card": topic[:40],
                 "search": "honey jar close", "asset": None},
                {"text": f"First fact: {topic} stays stable because the explanation is spoken, not filmed.",
                 "card": "First fact", "search": "golden honey drip", "asset": None},
                {"text": f"Second fact: {topic} is easier to remember when each scene teaches one idea.",
                 "card": "Second fact", "search": "honeycomb texture", "asset": None},
                {"text": f"Third fact: {topic} needs a closing proof, so the brief is fully answered.",
                 "card": "Third fact", "search": "honey jar sealed", "asset": None},
                {"text": "Save this and follow for the next fact, because a short ending helps the idea stick.",
                 "card": "Save and follow", "search": "checkmark gold", "asset": None},
            ],
            "description": f"A short explainer about {topic}. Follow for more.",
            "hashtags": ["autoclip", "byoai", "smoke"],
            "youtube_tags": ["autoclip", "shorts"],
            "music": "calm electronic, soft, 100 bpm",
        }, ensure_ascii=False)
    if kind == "concept":
        return json.dumps({
            "title": "Plan smoke",
            "angle": "Prove Quick + BYO AI without Claude SDK.",
            "audience": "local ops",
            "hook": "Sans SDK Claude, ça tourne ?",
            "outline": ["Hook", "BYO AI", "ffmpeg render"],
        }, ensure_ascii=False)
    if kind == "ideas":
        return json.dumps({"ideas": [{"topic": "Smoke BYO AI", "hook": "Your endpoint, your model", "why": "test"}]})
    if kind == "hooks":
        return json.dumps({"hooks": [{"text": "Branch your own AI and ship the short.", "angle": "proof"}]})
    if kind == "post":
        return json.dumps({
            "title": "Smoke AutoClip local",
            "description": "Fork without Claude SDK — texts via your AI endpoint.",
            "hashtags": ["autoclip", "byoai"],
            "youtube_tags": ["shorts"],
            "thumbnail_text": "BYO AI",
        })
    if kind == "music":
        return json.dumps({"code": "async function compose(Tone){ /* smoke */ }"})
    return json.dumps({"ok": True, "kind": kind, "note": "mock", "text": prompt[:200]}, ensure_ascii=False)


def _chat_url(base: str) -> str:
    base = base.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


async def calc_text(system: str, prompt: str, *, kind: str = "script", timeout: int = 180) -> str:
    c = _cfg()
    if c["mock"]:
        return _mock_json(kind, prompt)
    if not c["base_url"]:
        raise RuntimeError(
            "AI not configured — set AI_BASE_URL and AI_MODEL "
            "(OpenAI-compatible / Ollama / custom HTTP). Optional AI_API_KEY. "
            "Or AI_MOCK=1 for offline smoke."
        )

    url = _chat_url(c["base_url"])
    headers = {"Content-Type": "application/json"}
    if c["api_key"]:
        headers["Authorization"] = f"Bearer {c['api_key']}"

    body = {
        "model": c["model"],
        "temperature": 0.4,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": (
                f"[AutoClip kind={kind}]\n{prompt}\n\n"
                "Reply with ONE JSON object only, no markdown fences, no commentary."
            )},
        ],
    }

    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(url, headers=headers, json=body)
        if r.status_code >= 400:
            raise RuntimeError(f"AI HTTP {r.status_code}: {(r.text or '')[:400]}")
        data = r.json()
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"Unexpected AI response shape: {str(data)[:300]}") from e
    return _message_text(message)


def _message_text(message: dict[str, Any] | None) -> str:
    """Ollama thinking models may leave content empty and put tokens in reasoning."""
    if not isinstance(message, dict):
        return ""
    text = (message.get("content") or "").strip()
    if text:
        return text
    for key in ("reasoning", "reasoning_content"):
        alt = (message.get(key) or "").strip()
        if not alt:
            continue
        start, end = alt.find("{"), alt.rfind("}")
        if start != -1 and end > start:
            return alt[start : end + 1]
        return alt
    return ""


async def calc_json(system: str, prompt: str, *, kind: str = "script", timeout: int = 180) -> str:
    if kind in ("script", "episode") and timeout == 180:
        timeout = 360
    return await calc_text(system, prompt, kind=kind, timeout=timeout)


def extract_json(text: str) -> dict:
    text = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"AI did not return JSON: {text[:300]}")
    blob = text[start : end + 1]
    try:
        return json.loads(blob)
    except json.JSONDecodeError:
        repaired = re.sub(r",(\s*[}\]])", r"\1", blob)
        return json.loads(repaired)
