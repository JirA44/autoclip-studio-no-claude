"""Text layer — **no Claude Agent SDK**.

Bring-your-own AI via ``app.ai_provider`` (OpenAI-compatible HTTP).
Claude Motion is disabled — see ``motion.py``.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from . import ai_provider as ai
from . import script_guard, settings, usage
from .claude_prompts import *  # noqa: F401,F403
from .config import DATA_DIR


def cli_path() -> str | None:
    return None


def _env(source: str | None = None) -> dict:
    return {
        "AI_BASE_URL": os.environ.get("AI_BASE_URL", ""),
        "AI_MODEL": os.environ.get("AI_MODEL", ""),
    }


def _extract_json(text: str) -> dict:
    return ai.extract_json(text)


def transcript_dirs(folder: Path) -> list[Path]:
    local = folder / "ai_transcripts"
    return [local] if local.is_dir() else []


async def ask_json(prompt: str, system: str = SCRIPT_SYSTEM, *, kind: str = "script", project_id: str | None = None,
                   model: str | None = None, effort: str | None = None, tools: list[str] | None = None,
                   cwd: str | None = None, max_turns: int = 1) -> dict:
    cfg = settings.get("claude")
    if not cfg.get("source"):
        avail = ai.available()
        if avail["ok"]:
            settings.put("claude", {**cfg, "source": "openai_compat", "model": os.environ.get("AI_MODEL") or "byo-ai",
                                    "motion_model": "disabled", "designer_model": "disabled"})
        else:
            raise RuntimeError(
                "AI not connected — set AI_BASE_URL, AI_MODEL (and AI_API_KEY if needed), "
                "or AI_MOCK=1 for offline smoke"
            )
    model, effort = usage.choose("script", model, effort)
    meter = usage.Meter(kind, project_id, model, effort)
    try:
        raw = await ai.calc_json(system, prompt, kind=kind)
        try:
            data = _extract_json(raw)
        except (ValueError, json.JSONDecodeError):
            raw = await ai.calc_json(
                system,
                prompt + "\n\nReturn ONE valid JSON object only. Escape quotes inside strings. No trailing commas.",
                kind=kind,
            )
            data = _extract_json(raw)
    except Exception:
        meter.save(ok=False)
        raise
    meter.save()
    return data


async def write_script(topic: str, language: str, duration: int, style: str, notes: str, brand_context: str = "",
                       source: str = "", project_id: str | None = None, model: str | None = None,
                       effort: str | None = None, episode: bool = False) -> dict:
    words = int(duration * 2.6)
    long = duration >= LONG_VIDEO
    scenes = max(8, min(150, round(duration / 8))) if long else max(3, min(12, round(duration / 5)))
    fact_n = script_guard.FACT_N.search(topic or "")
    if fact_n and not long:
        scenes = max(scenes, min(12, int(fact_n.group(1)) + 2))  # hook + N facts + CTA
    chapters = max(3, min(12, round(duration / 120)))
    prompt = SCRIPT_PROMPT.format(
            kind=("video series episode" if episode else "video") if long else ("short video series episode" if episode else "short video"),
            chapters_rule=(f"\nGroup the scenes into {chapters} chapters that build on each other, each with a short title "
                           f"(the first one can be the opening)." if long else ""),
            chapters_key=(f'\n  "chapters": [{{"title": "chapter title in {language}, max 40 characters", '
                          f'"first_scene": "number of its first scene, from 1"}}],' if long else ""),
            topic=topic, language=language, duration=duration, words=words, scenes=scenes,
            style=style or "engaging, informative", notes=notes or "none",
            brand=f"\n{brand_context}\n" if brand_context else "",
            context=f"\n{source}\n" if source else "",
        )
    system = EPISODE_SYSTEM if episode else SCRIPT_SYSTEM

    def _normalize(data: dict) -> dict:
        if not data.get("title") or not data.get("scenes"):
            raise ValueError("AI response is missing title or scenes")
        for c in data.get("chapters") or []:
            try:
                n = int(c["first_scene"]) - 1
            except (KeyError, TypeError, ValueError):
                continue
            if 0 <= n < len(data["scenes"]) and str(c.get("title") or "").strip():
                data["scenes"][n]["chapter"] = str(c["title"]).strip()[:60]
        data["script"] = " ".join(sc["text"] for sc in data["scenes"])
        return script_guard.fill_cards(data)

    try:
        data = _normalize(await ask_json(
            prompt, system, kind="script", project_id=project_id, model=model, effort=effort,
        ))
    except Exception as e:
        if "Timeout" not in type(e).__name__ and "Timeout" not in str(e):
            raise
        data = _normalize(script_guard.seed_script(topic, language, duration))
    ok, reasons = script_guard.check_coverage(data, topic, language, duration=duration)
    if ok:
        return data
    try:
        data = _normalize(await ask_json(
            script_guard.repair_prompt(topic, language, reasons, data),
            system, kind="script", project_id=project_id, model=model, effort=effort,
        ))
    except Exception as e:
        if "Timeout" not in type(e).__name__ and "Timeout" not in str(e):
            raise
        data = _normalize(script_guard.seed_script(topic, language, duration))
    ok, reasons = script_guard.check_coverage(data, topic, language, duration=duration)
    if not ok and reasons == ["missing call to action"]:
        last = data["scenes"][-1]
        cta = "Save this and follow for more."
        last["text"] = (str(last.get("text") or "").rstrip() + " " + cta).strip()
        last["card"] = "Save and follow"
        last["badge"] = "CTA"
        data["script"] = " ".join(sc["text"] for sc in data["scenes"])
        ok, reasons = script_guard.check_coverage(data, topic, language, duration=duration)
    if not ok:
        data = _normalize(script_guard.local_repair(data, topic, duration))
        ok, reasons = script_guard.check_coverage(data, topic, language, duration=duration)
    if not ok:
        excerpt = (data.get("script") or "")[:240]
        raise script_guard.ScriptCoverageError(
            "Script does not cover the brief after one retry: " + "; ".join(reasons)
            + (f" | script: {excerpt}" if excerpt else "")
        )
    return data


async def edit_timeline(timeline: dict, meta: dict, language: str, instruction: str, brand_context: str = "",
                        source: str = "", project_id: str | None = None, model: str | None = None,
                        effort: str | None = None) -> dict:
    view = {
        "title": meta.get("title"),
        "captions": timeline["captions"],
        "voice_rate": timeline["voice_rate"],
        "motion": timeline.get("motion", True),
        "scenes": [
            {"id": s["id"], "start": s.get("start"), "end": s.get("end"), "text": s["text"], "search": s["search"]}
            for s in timeline["scenes"]
        ],
    }
    return await ask_json(
        EDIT_PROMPT.format(language=language, timeline=json.dumps(view, ensure_ascii=False, indent=1),
                           instruction=instruction, brand=f"\n{brand_context}\n" if brand_context else "",
                           context=f"\n{source}\n" if source else ""),
        system=EDIT_SYSTEM, kind="edit", project_id=project_id, model=model, effort=effort,
    )


async def compose_score(brief: str, project_id: str | None = None, model: str | None = None,
                        effort: str | None = None) -> str:
    data = await ask_json(brief, COMPOSE_SYSTEM, kind="music", project_id=project_id, model=model, effort=effort)
    code = str(data.get("code") or "")
    if "function compose" not in code:
        raise RuntimeError("AI didn't write a score — set music auto=free/off in Connections")
    return code


async def plan_video(topic: str, language: str, duration: int, format: str, extra: str = "", avoid: list[str] | None = None,
                     model: str | None = None) -> dict:
    avoid_text = ("\nIt must be a clearly different idea from these, already proposed: " + "; ".join(avoid[:5])) if avoid else ""
    data = await ask_json(CONCEPT_PROMPT.format(topic=topic, language=language, duration=duration, format=format, extra=extra,
                                                scenes=max(3, min(10, round(duration / 6))), avoid=avoid_text),
                          kind="concept", model=model, effort="low")
    outline = [str(x).strip() for x in data.get("outline") or [] if str(x).strip()][:12]
    if not data.get("title") or not outline:
        raise RuntimeError("AI didn't return a plan — try again")
    return {"title": str(data["title"])[:120], "angle": str(data.get("angle") or "")[:400],
            "audience": str(data.get("audience") or "")[:120], "hook": str(data.get("hook") or "")[:200], "outline": outline}


async def niche_queries(interest: str) -> list[str]:
    data = await ask_json(NICHE_QUERIES_PROMPT.format(interest=interest), kind="niche", effort="low")
    return [str(q).strip()[:80] for q in data.get("queries") or [] if str(q).strip()][:3]


async def niche_directions(interest: str, language: str, channels: str, count: int = 4) -> dict:
    data = await ask_json(NICHE_PROMPT.format(interest=interest, language=language, channels=channels,
                                              count=count), kind="niche", effort="medium")
    out = []
    for d in data.get("directions") or []:
        if not isinstance(d, dict) or not d.get("title"):
            continue
        out.append({**{k: str(d.get(k) or "").strip()[:600] for k in ("title", "format", "evidence", "edge", "risks", "topic")},
                    "fit": d.get("fit") if d.get("fit") in ("high", "medium", "low") else "medium",
                    "channels": [str(c)[:80] for c in d.get("channels") or []][:3],
                    "examples": [str(c)[:120] for c in d.get("examples") or []][:3]})
    if not out:
        raise RuntimeError("AI didn't return any direction — try again")
    return {"summary": str(data.get("summary") or "")[:800], "directions": out}


def _hex(c, default: str) -> str:
    return c if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) else default


async def channel_plan(topic: str, language: str, formats: list[str], platforms: list[str], competitors: str = "",
                       extra: str = "", avoid: list[str] | None = None, first: int = 3) -> dict:
    avoid_text = ("\nPropose a clearly different channel from these, already proposed: " + "; ".join(avoid[:5])) if avoid else ""
    data = await ask_json(CHANNEL_PROMPT.format(topic=topic, platforms=" and ".join(platforms) or "YouTube and TikTok",
                                                language=language, extra=extra, avoid=avoid_text, first=first,
                                                formats="; ".join(f"{f} = {FORMAT_NAMES.get(f, f)}" for f in formats),
                                                lengths=", ".join(f'"{f}": seconds per video in this format (10-1200), '
                                                                  "fitting the topic and the platform" for f in formats),
                                                format_keys=" | ".join(formats), mix=" and covering every format" if len(formats) > 1 else "",
                                                competitors=f"\n{competitors}\n" if competitors else ""),
                          kind="channel", effort="medium")
    strs = lambda v, n, cap: [str(x).strip()[:cap] for x in v or [] if str(x).strip()][:n]  # noqa: E731
    names = strs(data.get("names"), 3, 60)
    pillars = [{"name": str(p["name"])[:60], "about": str(p.get("about") or "")[:300], "examples": strs(p.get("examples"), 3, 120)}
               for p in data.get("pillars") or [] if isinstance(p, dict) and p.get("name")][:6]
    if not names or not pillars:
        raise RuntimeError("AI didn't return a channel plan — try again")
    colors = data.get("colors") if isinstance(data.get("colors"), dict) else {}
    videos = []
    for x in data.get("first_videos") or []:
        if (item := _plan_item(x)):
            videos.append({**item, "pillar": str(x.get("pillar") or "")[:60],
                           "format": x.get("format") if x.get("format") in formats else formats[0]})
    raw = data.get("lengths") if isinstance(data.get("lengths"), dict) else {}
    lengths = {}
    for f in formats:
        try:
            lengths[f] = max(10, min(1200, int(raw.get(f))))
        except (TypeError, ValueError):
            lengths[f] = 480 if f == "youtube" else 45
    return {"names": names, "name": names[0],
            "handles": [re.sub(r"[^a-z0-9._]", "", h.lower().lstrip("@"))[:30] for h in strs(data.get("handles"), 3, 40)],
            **{k: str(data.get(k) or "").strip()[:n] for k, n in
               (("tagline", 80), ("audience", 300), ("positioning", 500), ("voice", 200), ("cta", 200), ("cadence", 300),
                ("bio_youtube", 1000), ("bio_tiktok", 80), ("instructions", 2000))},
            "pillars": pillars,
            "hashtags": [h.lstrip("#").replace(" ", "") for h in strs(data.get("hashtags"), 12, 40)],
            "colors": {"primary": _hex(colors.get("primary"), "#E8385A"), "accent": _hex(colors.get("accent"), "#FFE14D"),
                       "text": _hex(colors.get("text"), "#FFFFFF")},
            "lengths": lengths, "learned": strs(data.get("learned"), 8, 300), "first_videos": videos[:first]}


def _plan_item(x: dict) -> dict | None:
    outline = [str(o).strip() for o in x.get("outline") or [] if str(o).strip()][:12] if isinstance(x, dict) else []
    if not isinstance(x, dict) or not x.get("title"):
        return None
    return {"title": str(x["title"])[:120], "angle": str(x.get("angle") or "")[:400], "hook": str(x.get("hook") or "")[:200],
            "outline": outline}


def formats_line(lengths: dict[str, int]) -> str:
    if len(lengths) == 1:
        (f, sec), = lengths.items()
        return f"each video about {sec} seconds · format: {f} = {FORMAT_NAMES.get(f, f)}"
    return "the channel makes several formats: " + "; ".join(f"{f} = {FORMAT_NAMES.get(f, f)}, about {sec} seconds"
                                                              for f, sec in lengths.items())


async def series_ideas(name: str, language: str, lengths: dict[str, int], done: list[str], count: int = 3,
                       extra: str = "", hint: str = "") -> list[dict]:
    keys = " | ".join(lengths)
    data = await ask_json(SERIES_PROMPT.format(name=name, language=language, formats=formats_line(lengths), extra=extra,
                                               format_keys=keys + (" — the format that suits this video" if len(lengths) > 1 else ""),
                                               done="\n".join(f"- {d}" for d in done[:60]) or "- none yet",
                                               hint=f"Wanted next: {hint.strip()}" if hint.strip() else "", count=count),
                          kind="concept", effort="low")
    first = next(iter(lengths))
    return [{**i, "pillar": str(x.get("pillar") or "")[:60], "format": x.get("format") if x.get("format") in lengths else first}
            for x in data.get("ideas") or [] if (i := _plan_item(x))][:count]


async def suggest_hooks(topic: str, language: str, extra: str = "", model: str | None = None) -> list[dict]:
    data = await ask_json(HOOKS_PROMPT.format(topic=topic, language=language, extra=extra), kind="hooks",
                          model=model, effort="low")
    return [h for h in data.get("hooks", []) if isinstance(h, dict) and h.get("text")][:3]


async def write_post(title: str, narration: str, language: str, extra: str = "", project_id: str | None = None,
                     model: str | None = None) -> dict:
    return await ask_json(POST_PROMPT.format(title=title, narration=narration[:6000], language=language, extra=extra),
                          kind="post", project_id=project_id, model=model, effort="low")


async def suggest_ideas(niche: str, language: str, count: int = 8) -> list[dict]:
    data = await ask_json(IDEAS_PROMPT.format(niche=niche, language=language, count=count), kind="ideas")
    return data.get("ideas", [])


# ---------- auth (BYO AI endpoint, not Agent SDK login) ----------

def auth_status() -> dict:
    cfg = settings.get("claude")
    source = cfg.get("source") or ""
    # Normalize legacy private labels out of public builds
    if source not in ("", "openai_compat", "api_key", "app", "system"):
        source = "openai_compat"
        settings.put("claude", {**cfg, "source": source, "model": cfg.get("model") if cfg.get("model") not in ("",) else "byo-ai"})
        if str(cfg.get("model") or "").endswith("-free") or "cli" in str(cfg.get("model") or "").lower():
            settings.put("claude", {**settings.get("claude"), "model": "byo-ai"})
    avail = ai.available()
    if not avail["ok"]:
        return {"ok": False, "detail": avail["detail"], "source": source or ""}
    # Configured is not enough for loopback: the UI banner uses live reachability.
    if avail.get("source") == "mock" or os.environ.get("ACS_OFFLINE") == "1":
        return {"ok": True, "detail": avail["detail"], "source": source or avail.get("source") or "openai_compat"}
    from . import discover
    base = avail.get("base_url") or ""
    if discover.is_loopback_url(base):
        live = discover.public_status()
        if live.get("connected"):
            detail = (live.get("configured") or {}).get("detail") or avail["detail"]
            return {"ok": True, "detail": detail, "source": source or avail.get("source") or "openai_compat"}
        detail = (live.get("configured") or {}).get("detail") or f"AI endpoint not reachable ({base})"
        return {"ok": False, "detail": detail, "source": source or avail.get("source") or ""}
    return {"ok": True, "detail": avail["detail"], "source": source or avail.get("source") or "openai_compat"}


def app_status() -> dict:
    return auth_status()


async def check_api_key(key: str) -> str | None:
    """Store AI_API_KEY from the Connections field (optional for local endpoints)."""
    key = (key or "").strip()
    if key:
        os.environ["AI_API_KEY"] = key
    if not os.environ.get("AI_BASE_URL") and not (os.environ.get("AI_MOCK") == "1"):
        return "Also set AI_BASE_URL (and AI_MODEL) in the environment or .env"
    return None


async def plan_usage(refresh: bool = False) -> dict:
    return {
        "source": "openai_compat",
        "applies": True,
        "plan": "Bring-your-own AI (usage billed by your provider)",
        "available": True,
        "limits": [],
        "extra": None,
        "at": time.time(),
        "status": ai.status_text()[:1500],
    }


def system_status() -> dict:
    return auth_status()


def logout_app():
    cfg = settings.get("claude")
    settings.put("claude", {**cfg, "source": "", "api_key": ""})
    os.environ.pop("AI_API_KEY", None)


class LoginSession:
    """No Claude Code login — connecting = detecting AI_BASE_URL / AI_MOCK."""

    def __init__(self):
        self.state = "done"
        self.url = None
        self.error = None
        self.started = time.time()
        avail = ai.available()
        if not avail["ok"]:
            self.state = "error"
            self.error = avail["detail"]

    def submit_code(self, code: str):
        return

    def cancel(self):
        return

    def public(self) -> dict:
        return {"state": self.state, "url": self.url, "error": self.error}


_login: LoginSession | None = None


def login_start() -> dict:
    global _login
    _login = LoginSession()
    if _login.state == "done":
        settings.put("claude", {**settings.get("claude"), "source": "openai_compat",
                                "model": os.environ.get("AI_MODEL") or "byo-ai",
                                "motion_model": "disabled", "designer_model": "disabled"})
    return _login.public()


def login_submit(code: str) -> dict:
    return login_start()


def login_cancel():
    global _login
    _login = None


def login_state() -> dict:
    return _login.public() if _login else {"state": "idle", "url": None, "error": None}
