"""Motion engine stubs — **Claude Motion DISABLED** in this fork.

Upstream used Claude Agent SDK + HyperFrames + Opus. This pragmatic fork keeps
local helpers (skills install, ffmpeg bumpers, voice tools) but refuses any
Claude/Opus agent path. Use Quick engine (ffmpeg + BYO AI texts).
"""
import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import activity, audio, brands, claude, compose, context, design, gsap, playbooks, references, render, settings, styles, tts, usage
from .config import DATA_DIR

log = logging.getLogger("motion")

MOTION_DISABLED = True
MOTION_DISABLED_MSG = (
    "Claude Motion is disabled in this fork "
    "(no Claude Agent SDK). Use the Quick engine "
    "(ffmpeg + your AI endpoint via AI_BASE_URL / AI_MODEL)."
)

HF_VERSION = "0.8.159"
HF_HOME = DATA_DIR / "hyperframes"  # the app's own HyperFrames folder (installed skills)
SKILLS_DIR = HF_HOME / ".claude" / "skills"
SKILLS_SRC = Path(__file__).parent / "assets" / "skills" / "hyperframes"  # bundled, with upstream.json and LICENSE
SKILLS = json.loads((SKILLS_SRC / "upstream.json").read_text())["skills"]
WORKFLOW = "faceless-explainer"
RESOLUTIONS = {"shorts": "portrait", "tiktok": "portrait", "youtube": "landscape", "square": "square"}
ASPECTS = {"portrait": "1080x1920", "landscape": "1920x1080", "square": "1080x1080"}
TIMEOUT = 60 * 60  # one agent run

# Shell commands the agent must never run (installs, network, privilege, VCS).
DENY = re.compile(
    r"(skills\s+(update|add)|npx\s+(-y\s+)?skills\b|\bcurl\b|\bwget\b|\bsudo\b|\bssh\b|\bscp\b|\bgit\s+(push|clone)"
    r"|\bpip3?\s+install|\bbrew\b|\bnpm\s+(i|install)\s+-g|\bheygen\b|hyperframes(@[\d.]+)?\s+(auth|publish|cloud|lambda|cloudrun)"
    r"|rm\s+-rf?\s+[/~])"
)


# ------------------------------------------------------------------ toolchain

def _node_version() -> tuple[int, ...] | None:
    node = shutil.which("node")
    if not node:
        return None
    try:
        out = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
        return tuple(int(x) for x in out.lstrip("v").split(".")[:3])
    except Exception:
        return None


def missing_skills(base: Path = SKILLS_DIR) -> list[str]:
    """The workflow's skills that `base` lacks (the installed ones by default, `SKILLS_SRC` for the bundle)."""
    return [name for name in SKILLS if not (base / name / "SKILL.md").exists()]


def _skills_ready() -> bool:
    return not missing_skills()


class InstallError(RuntimeError):
    """An install failure the UI can translate: `key` is the English message (and translation key), `vars` fill it."""

    def __init__(self, key: str, **vars):
        self.key, self.vars = key, {k: str(v) for k, v in vars.items()}
        super().__init__(key.format(**self.vars))


def status() -> dict:
    if MOTION_DISABLED:
        return {"ok": False, "code": "disabled", "detail": MOTION_DISABLED_MSG}
    node = _node_version()
    if not node or not shutil.which("npx"):
        return {"ok": False, "code": "node", "detail": "Node.js 22+ is required — https://nodejs.org"}
    if node[0] < 22:
        return {"ok": False, "code": "node", "detail": f"Node.js {'.'.join(map(str, node))} found — 22 or newer is required"}
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return {"ok": False, "code": "ffmpeg", "detail": "FFmpeg (with ffprobe) is required — e.g. brew install ffmpeg"}
    if not _skills_ready():
        return {"ok": False, "code": "install", "detail": "Ready to install (one-time download of HyperFrames)"}
    return {"ok": True, "code": "ready", "detail": f"HyperFrames {HF_VERSION} · Node {'.'.join(map(str, node))}"}


def _env(extra: dict | None = None) -> dict:
    env = {**os.environ, "HYPERFRAMES_SKIP_SKILLS": "1", "DO_NOT_TRACK": "1", **(extra or {})}
    return env


async def _run(cmd: list[str], cwd: Path, env: dict | None = None, timeout: int = 1800) -> str:
    proc = await asyncio.create_subprocess_exec(
        *cmd, cwd=cwd, env=env or _env(), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        raise RuntimeError(f"{' '.join(cmd[:4])} timed out")
    except asyncio.CancelledError:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
        raise
    text = out.decode(errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:4])} failed: {text[-800:]}")
    return text


_install_lock = asyncio.Lock()


def _tail(e: Exception, limit: int = 300) -> str:
    """The end of a failed command's output, from a line start: what to show the user."""
    text = str(e).strip()
    return text if len(text) <= limit else text[-limit:].partition("\n")[2] or text[-limit:]


async def install() -> dict:
    """Download HyperFrames and its Chrome, then copy the bundled skills into the app's own folder.

    The skills are not fetched with `hyperframes skills update`: whatever CLI version runs it, that clones HyperFrames'
    GitHub main, so pinning the CLI never pinned the skills, and main retired `faceless-explainer` and the domain skills
    it reads (heygen-com/hyperframes#5651), which broke every new install. AutoClip ships them from the pinned release.
    """
    if MOTION_DISABLED:
        raise RuntimeError(MOTION_DISABLED_MSG)
    async with _install_lock:
        st = status()
        if st["code"] in ("node", "ffmpeg", "disabled"):
            raise RuntimeError(st["detail"])
        if missing := missing_skills(SKILLS_SRC):
            raise InstallError("AutoClip is missing the HyperFrames skill “{skill}” (HyperFrames {version}) in its own "
                               "files. Update AutoClip and try again.", skill=missing[0], version=HF_VERSION)
        HF_HOME.mkdir(parents=True, exist_ok=True)
        npx = shutil.which("npx")
        try:
            await _run([npx, "-y", f"hyperframes@{HF_VERSION}", "--version"], HF_HOME)
        except RuntimeError as e:
            raise InstallError("Could not download HyperFrames {version}: {detail}",
                               version=HF_VERSION, detail=_tail(e)) from e
        try:
            await _run([npx, "-y", f"hyperframes@{HF_VERSION}", "browser", "ensure"], HF_HOME)
        except RuntimeError as e:
            raise InstallError("HyperFrames {version} could not download the Chrome it renders with: {detail}",
                               version=HF_VERSION, detail=_tail(e)) from e
        # Last, so the engine only reads as ready once the downloads worked. Replaces what an earlier install left.
        SKILLS_DIR.mkdir(parents=True, exist_ok=True)
        for name in SKILLS:
            dest = SKILLS_DIR / name
            if dest.is_symlink() or dest.is_file():
                dest.unlink()
            elif dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(SKILLS_SRC / name, dest)
        if missing := missing_skills():
            raise InstallError("The HyperFrames skill “{skill}” (HyperFrames {version}) did not install into {path}.",
                               skill=missing[0], version=HF_VERSION, path=SKILLS_DIR)
        return status()


# ------------------------------------------------------------------ project setup

def project_root(pid: str) -> Path:
    return render.project_dir(pid) / "motion"


def _brief(req: dict, brand: dict | None, resolution: str, root: Path | None = None) -> str:
    lang = tts.LANGUAGE_CODES.get(req.get("language", "English"), "en")
    topic = req["topic"].strip()
    message = topic.splitlines()[0][:160].replace('"', "'")
    lines = [
        "---", f"workflow: {WORKFLOW}", "flow: automation", "storyboard: no", f'message: "{message}"',
        "destination: shorts" if resolution == "portrait" else "destination: youtube",
        f"aspect: {ASPECTS[resolution]}", f"language: {lang}", f"length: {int(req.get('duration', 45))}s",
        "angle: concept", "---", "", "## Intent", "", topic,
    ]
    if req.get("style"):
        lines += ["", f"Tone and style: {req['style']}"]
    if req.get("notes"):
        lines += ["", req["notes"]]
    lines += ["", "## Notes", "",
              f"- Narration and all on-screen text are in {req.get('language', 'English')}.",
              "- Fully autonomous run inside AutoClip Studio: no questions, no review pauses.",
              "- Narration comes from the host's `voiceover` tool (see the run instructions), not audio.mjs."]
    if req.get("sfx", True) is False:
        lines.append("- No sound effects in this video.")
    if req.get("music") == "none":
        lines.append("- No background music in this video.")
    elif audio.composes(req.get("music"), brand):
        lines.append("- Music: you compose it (see the Music section) — write the `music:` mood in STORYBOARD.md "
                     "first, then the score once the frame durations are final.")
    else:
        lines.append("- Music: write STORYBOARD.md (with its top-block `music:` line) before calling the `voiceover` "
                     "tool. Make `music:` a concrete mood for this video's bed — genre, energy, tempo, instruments, e.g. "
                     "`music: upbeat electronic, energetic, 120 bpm, bright synths` or `music: dramatic cinematic build, "
                     "low strings and hits` — AutoClip picks an instrumental track for it.")
    if req.get("voice") == tts.NO_VOICE:
        lines.append("- No voice-over: viewers watch with music and sound effects only. Still pass every SCRIPT.md "
                     "line to the `voiceover` tool — it records silence timed to reading speed and the captions show "
                     "the lines — so write them as short on-screen copy (at most 10 words each), not as speech.")
    if req.get("context"):
        lines.append("- Source material from the user is in `source/` — base the facts on it.")
    if brand:
        c = brand["colors"]
        lines.append(f"- Brand: {brand['name']}. Colors — primary {c['primary']}, accent {c['accent']}, text {c['text']}.")
        if brand["font"]:
            lines.append(f"- Brand font: `public/brand/{brand['font']['file']}` (family \"{brand['font']['family']}\") — use it for display type.")
        if brand["logo"]:
            where = ("small (at most 12% of the width) in the top-left of the safe zone, and on the closing frame — "
                     "never as an opening card" if resolution == "portrait" else "on the opening and closing frames")
            lines.append(f"- Brand logo: `public/brand/{brand['logo']['file']}` — show it {where}.")
        if brand["clips"]:
            lines.append("- Brand footage in `public/brand/` may be used where it fits: "
                         + "; ".join(f"{x['file']} ({x['description']})" for x in brand["clips"]))
        site = brand.get("site") or {}
        if site.get("fonts") and not brand["font"]:
            lines.append(f"- The brand's website ({site.get('domain')}) uses the fonts {', '.join(site['fonts'])} — load them "
                         "from Google Fonts (they must cover Vietnamese when the narration is Vietnamese).")
        if site.get("images"):
            lines.append("- Real product visuals captured from the website are in `public/brand/site/` — feature them "
                         "(device frames, zooms, reveals) where the story talks about the product: "
                         + "; ".join(f"{Path(i['file']).name} ({i['description']})" for i in site["images"]))
        guide = brands.prompt_context({**brand, "clips": []})
        if guide:
            lines += ["", "## Customizations", "", guide]
    if req.get("hook"):
        lines += ["", "## Hook", f'The first spoken line — and the first frame\'s headline — is exactly: "{req["hook"]}"']
    if resolution == "portrait":
        lines += VERTICAL_RULES
    if root and req.get("playbook_id"):
        lines += playbooks.brief_lines(req["playbook_id"], root)
    if root and req.get("sfx", True) is not False:
        lines += audio.motion_brief(root)
    if root and req.get("style_id"):
        lines += styles.brief_lines(req["style_id"], root, bool(brand))
    if root and req.get("reference_id"):
        lines += references.brief_lines(req["reference_id"], root, float(req.get("duration", 45)), req.get("voice") or "")
    if root:
        lines += gsap.brief_lines()
    if req.get("music") != "none" and audio.composes(req.get("music"), brand):
        lines += ["", "## Music: compose the bed for this video",
                  "AutoClip has no stock music for it: you write it, timed to this video. After `sync-durations` "
                  "(the frame lengths are final) and before assembling, write `music/score.js` and call "
                  "`mcp__autoclip__compose_music` with the total length; it becomes the bed in audio_meta.json. Keep "
                  "the voice-over and the sound-effect cues as they are.", "", compose.GUIDE]
    return "\n".join(lines) + "\n"


# TikTok / Reels / Shorts: what the feed's own UI covers, and how people swipe.
VERTICAL_RULES = [
    "", "## Vertical feed (TikTok, Reels, Shorts)",
    "- Safe zone: keep every word, face, logo and key visual inside x 6–85% and y 10–78% of the canvas (1080×1920: "
    "x 65–920 px, y 190–1500 px). The app's caption, account name and music bar cover the bottom ~20%, its like/"
    "comment/share buttons the right ~15%, its tabs the top ~9%. Backgrounds may fill the whole canvas.",
    "- The first frame is the hook: its headline is on screen by 0.5 s and the hook is spoken within the first 1.5 s. "
    "No logo card, title card, slow fade-in or \"welcome\" opening — viewers decide in a second.",
    "- Captions sit around 62–72% of the height, above the app's caption area.",
    "- End so it loops: the last frame flows back into the first (no \"thanks for watching\" or subscribe card).",
]


def link_skills(root: Path):
    """Link the app's installed HyperFrames skills into a project's .claude/skills, where the agent finds them."""
    skills = root / ".claude" / "skills"
    skills.mkdir(parents=True, exist_ok=True)
    for src in (SKILLS_DIR.iterdir() if SKILLS_DIR.is_dir() else []):
        dest = skills / src.name
        if src.is_dir() and not dest.exists():
            dest.symlink_to(src.resolve(), target_is_directory=True)


async def prepare(pid: str, req: dict, brand: dict | None) -> Path:
    root = project_root(pid)
    resolution = RESOLUTIONS.get(req.get("format", "shorts"), "portrait")
    if not (root / "hyperframes.json").exists():
        if root.exists():
            shutil.rmtree(root)
        await _run([shutil.which("npx"), "-y", f"hyperframes@{HF_VERSION}", "init", str(root), "--non-interactive",
                    "--example=blank", f"--skill={WORKFLOW}", f"--resolution={resolution}"], root.parent)
    link_skills(root)
    gsap.install(root)
    if not (root / "BRIEF.md").exists():
        if req.get("sfx", True) is not False:
            await audio.sfx_pack()
        (root / "BRIEF.md").write_text(_brief(req, brand, resolution, root), encoding="utf-8")
    if req.get("context"):
        (root / "source").mkdir(exist_ok=True)
        for m in req["context"]:
            (root / "source" / f"{Path(m['name']).stem}.md").write_text(context.text(m["id"]), encoding="utf-8")
    if brand:
        dest = root / "public" / "brand"
        dest.mkdir(parents=True, exist_ok=True)
        for item in [brand["logo"], brand["font"], *brand["clips"]]:
            if item and (p := brands.asset_path(brand["id"], item["file"])).exists():
                shutil.copyfile(p, dest / item["file"])
        for item in (brand.get("site") or {}).get("images", []):
            if (p := brands.asset_path(brand["id"], item["file"])).exists():
                (dest / "site").mkdir(exist_ok=True)
                shutil.copyfile(p, dest / "site" / p.name)
    return root


# ------------------------------------------------------------------ narration tool

def voice_choice(req: dict, brand: dict | None) -> tuple[str, str, float]:
    """(language, voice, rate) for a video: its own pick, else the brand kit's voice for that language."""
    language = req.get("language", "English")
    voice = req.get("voice") or ""  # the video's pick (edge name or "eleven:<id>"); empty = default
    if not voice and brand and brand.get("voice_name") and brand.get("language") in ("", None, language):
        voice = brand["voice_name"]
    return language, re.sub(r"-(Male|Female)$", "", voice), float(req.get("voice_rate", 1.0))


async def record_voice(pid: str, root: Path, req: dict, brand: dict | None, lines: list[dict]) -> list[str]:
    """Narration for the given frames → assets/voice/NN.wav + audio_meta.json (frame-relative word timings, and the
    music bed when the video has one). Returns one summary line per recorded frame."""
    language, voice, rate = voice_choice(req, brand)
    meta_path = root / "audio_meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    voices = {v["frame"]: v for v in meta.get("voices", [])}
    (root / "assets" / "voice").mkdir(parents=True, exist_ok=True)
    done = []
    for line in lines:
        frame, text = int(line["frame"]), line["text"].strip()
        if not text:
            continue
        mp3 = root / "assets" / "voice" / f"{frame:02d}.mp3"
        wav = mp3.with_suffix(".wav")
        words = await tts.synthesize(text, language, voice, rate, mp3)
        await render._ffmpeg("-i", mp3, "-ac", "1", "-ar", "44100", wav)
        mp3.unlink(missing_ok=True)
        dur = await render.media_duration(wav)
        voices[frame] = {"frame": frame, "path": f"assets/voice/{frame:02d}.wav", "duration_s": round(dur, 3),
                         "words": [{"id": f"w{frame:02d}_{i}", "text": w, "start": round(s, 3), "end": round(e, 3)}
                                   for i, (s, e, w) in enumerate(words)], "text": text}
        done.append(f"frame {frame}: {dur:.2f}s, {len(words)} words")
        activity.add(pid, f"Scene {frame}: “{text[:140]}”", "say")
    bgm = meta.get("bgm")
    seconds = max(float(req.get("duration", 45)), sum(v["duration_s"] for v in voices.values()))
    composing = audio.composes(req.get("music"), brand)
    if not bgm and not composing and (m := await audio.pick_auto(req.get("music") or "", brand, pid,
                                                                     music_mood(root, req), seconds)):
        if m.get("file"):
            activity.add(pid, f"Music: {next((x['name'] for x in audio.music_list() if x['file'] == m['file']), '')}"
                         " — added to the library", "done")
        (root / "assets" / "music").mkdir(parents=True, exist_ok=True)
        dest = root / "assets" / "music" / Path(m["path"]).name
        shutil.copyfile(m["path"], dest)
        vol = m["volume"] * (tts.MUSIC_BOOST if voice == tts.NO_VOICE else 1)
        bgm = {"path": f"assets/music/{dest.name}", "source": "host", "volume": round(vol, 3),
               "query": None, "duration_s": round(await render.media_duration(dest), 3)}
    meta = {**meta, "bgm": bgm, "bgm_pending": False, "voices": sorted(voices.values(), key=lambda v: v["frame"]),
            "sfx": meta.get("sfx", [])}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    return done


def music_mood(root: Path, req: dict) -> str:
    """The bed's mood: the storyboard's `music:` (Claude writes it for this video), else the reference video's music,
    else the brief's tone."""
    sb = root / "STORYBOARD.md"
    head = sb.read_text(errors="replace")[:3000] if sb.exists() else ""
    m = re.search(r"^music:\s*[\"']?(.+?)[\"']?\s*$", head, re.M)
    if m and m.group(1).strip().lower() not in ("none", "null", ""):
        return m.group(1).strip()
    return references.music_mood(req.get("reference_id")) or req.get("style") or ""


def _voiceover_server(pid: str, root: Path, req: dict, brand: dict | None):
    raise RuntimeError(MOTION_DISABLED_MSG)


RULES = ""  # upstream Claude orchestrator prompt removed
DESIGNER = ""
ORCHESTRATOR_TOOLS: list[str] = []
DESIGNER_TOOLS: list[str] = []
IDLE_TOOLS: list[str] = []


def _bash_ok(cmd: str) -> str | None:
    if DENY.search(cmd):
        return "This command isn't allowed in AutoClip Studio's sandbox."
    return None


def _make_permission(root: Path):
    async def can_use_tool(name, tool_input, _ctx):
        return False
    return can_use_tool


class Progress:
    """Turns the agent's tool calls into a stage + percentage for the UI (stub)."""

    STAGES = []

    def __init__(self, root: Path, report):
        self.root, self.report, self.pct = root, report, 5

    def see(self, block):
        return


async def _agent(pid: str, root: Path, req: dict, brand: dict | None, task: str, report, kind: str = "motion",
                 model: str | None = None, effort: str | None = None) -> str:
    raise RuntimeError(MOTION_DISABLED_MSG)


# ------------------------------------------------------------------ public API
# ------------------------------------------------------------------ public API

def _frames(root: Path) -> list[dict]:
    """Scenes for the editor: narration per frame with start/end from audio_meta.json."""
    meta_path = root / "audio_meta.json"
    if not meta_path.exists():
        return []
    voices = sorted(json.loads(meta_path.read_text()).get("voices", []), key=lambda v: v["frame"])
    out, t = [], 0.0
    for v in voices:
        out.append({"id": f"f{v['frame']}", "frame": v["frame"], "text": v.get("text", ""),
                    "start": round(t, 2), "end": round(t + v["duration_s"] + v.get("hold_s", 0), 2), "search": "", "clip": None})
        t += v["duration_s"] + v.get("hold_s", 0)  # hold_s: a pause added in the Design tab
    return out


async def _finish(pid: str, root: Path, brand: dict | None, out: Path, req: dict | None = None) -> dict:
    src = root / "renders" / "video.mp4"
    if not src.exists():
        raise RuntimeError("Claude finished without rendering renders/video.mp4 — see motion/agent.log")
    if brand and RESOLUTIONS.get((req or {}).get("format", "shorts")) == "portrait":
        brand = {**brand, "intro": None}  # vertical feeds: open on the hook, not the brand intro
    bumpers = [p for p in ((brands.asset_path(brand["id"], brand[k]["file"]) if brand and brand[k] else None)
                           for k in ("intro", "outro")) if p and p.exists()]
    if not bumpers:
        shutil.copyfile(src, out)
    else:
        await _with_bumpers(pid, src, brand, out)
    return {"engine": "motion", "language": None, "scenes": _frames(root)}


async def _with_bumpers(pid: str, src: Path, brand: dict, out: Path):
    """Brand intro/outro around the motion render (re-encoded to one stream)."""
    probe = await render._ffmpeg_probe_size(src)
    parts = []
    if brand["intro"]:
        parts.append(brands.asset_path(brand["id"], brand["intro"]["file"]))
    parts.append(src)
    if brand["outro"]:
        parts.append(brands.asset_path(brand["id"], brand["outro"]["file"]))
    w, h = probe
    inputs, chains = [], []
    for i, p in enumerate(parts):
        inputs += ["-i", p]
        has_audio = await render._has_audio(p)
        chains.append(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=30,setsar=1,format=yuv420p[v{i}]")
        if has_audio:
            chains.append(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo[a{i}]")
        else:
            d = await render.media_duration(p)
            chains.append(f"anullsrc=r=44100:cl=stereo,atrim=0:{d:.3f}[a{i}]")
    graph = ";".join(chains) + ";" + "".join(f"[v{i}][a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=1[v][a]"
    await render._ffmpeg(*inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
                         "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out)


async def create(pid: str, req: dict, out: Path, report, model: str | None = None, effort: str | None = None) -> dict:
    raise RuntimeError(MOTION_DISABLED_MSG)


async def edit(pid: str, req: dict, instruction: str, out: Path, report, model: str | None = None,
               effort: str | None = None) -> dict:
    raise RuntimeError(MOTION_DISABLED_MSG)
    brand = brands.get(req.get("brand_id"))
    root = project_root(pid)
    if not (root / "STORYBOARD.md").exists():
        raise RuntimeError("This video has no motion project to edit — retry it first")
    (root / "renders" / "video.mp4").unlink(missing_ok=True)
    design.keep(root)  # unrendered Design-tab changes become part of what Claude edits
    link_skills(root)  # an episode of an imported template has no links yet
    gsap.install(root)
    report(5, "Reading your request")
    task = (f"Edit this existing HyperFrames project (an explainer made with /{WORKFLOW}). Change only what this asks, "
            f"keep everything else:\n\n{instruction}\n\nIf narration changes, update SCRIPT.md and call the voiceover tool "
            f"for the changed frames only, then sync durations and reassemble. GSAP plugins (SplitText, DrawSVG, MorphSVG…): "
            f"check the API in `.claude/skills/gsap-plugins/SKILL.md`, HyperFrames' seek-safe rules first. Re-run "
            f"lint/check, then render to renders/video.mp4. The texts, colors and pauses may have been changed by hand since the "
            f"last render: keep those changes.")
    await _agent(pid, root, req, brand, task, report, "motion-edit", model, effort)
    return await _finish(pid, root, brand, out, req)


async def check(root: Path) -> dict:
    """`hyperframes check --json` on a project: layout, contrast and runtime findings (it exits 1 when it finds any)."""
    proc = await asyncio.create_subprocess_exec(
        shutil.which("npx"), "-y", f"hyperframes@{HF_VERSION}", "check", ".", "--json", "--samples", "12",
        "--at-transitions", "--max-transition-samples", "24", cwd=root, env=_env(),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), 300)
    except asyncio.TimeoutError:
        proc.kill()
        raise RuntimeError("The quality check timed out")
    try:
        return json.loads(out.decode(errors="replace"))
    except ValueError:
        raise RuntimeError(f"The quality check failed: {err.decode(errors='replace')[-400:]}")


async def render_edits(pid: str, req: dict, out: Path, report, low: int = 3, root: Path | None = None) -> dict:
    """Render the project as it is now (direct edits from the Design tab, a template episode, another format's copy in
    `root`) — HyperFrames only, no Claude. Progress runs from `low` to 95."""
    brand = brands.get(req.get("brand_id"))
    root = root or project_root(pid)
    video = root / "renders" / "video.mp4"
    video.unlink(missing_ok=True)
    video.parent.mkdir(exist_ok=True)
    total = design.state(root)["duration"]
    expected = max(30.0, total * 3)  # about 3 s of rendering per second of video on a laptop

    async def tick():
        t0 = time.monotonic()
        while True:
            await asyncio.sleep(2)
            report(min(95, low + int((95 - low) * (time.monotonic() - t0) / expected)), "Rendering with HyperFrames")

    ticker = asyncio.create_task(tick())
    try:
        await _run([shutil.which("npx"), "-y", f"hyperframes@{HF_VERSION}", "render", ".", "--quality", "delivery",
                    "-o", str(video), "--quiet"], root, _env(), timeout=TIMEOUT)
    finally:
        ticker.cancel()
    return await _finish(pid, root, brand, out, req)
