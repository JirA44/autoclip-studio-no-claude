# ACS — generative short studio (BYO AI)

**ACS** turns a topic into an original short: script, voice-over, captions, MP4. It is a **generative studio**, not a clipper that cuts long videos into highlights.

This repository is a fork of [OpenYard AutoClip Studio](https://github.com/openyard-cloud/autoclip-studio) (MIT). Credit stays with OpenYard. ACS is **not** the popular long-video clipper also nicknamed AutoClip (`zhouxiaoka/autoclip`, OpusClip-style). Do not treat this project as that clipper, and do not use its name for SEO.

It runs **without** Claude Agent SDK, Claude login, or Claude Motion.

**Bring your own AI** — any OpenAI-compatible endpoint (Ollama, LM Studio, OpenAI, Groq, OpenRouter, custom proxy). Default video engine is **Quick** (ffmpeg + edge-tts).

| | ACS (this fork) | Upstream OpenYard |
|---|---|---|
| Job | Generative shorts from a topic | Same studio, Claude-backed |
| Text / planning | Your endpoint via `AI_BASE_URL` | Claude Agent SDK |
| Motion (HyperFrames agent) | **Disabled** | Claude Motion |
| Default engine | **Quick** (ffmpeg) | Claude Motion |
| Required setup | `.env` with AI endpoint | “Connect Claude” |
| Collaboration | Local, single-user; share a brief / MP4 / layers ZIP | Same local model |

## Quick start

```bash
git clone https://github.com/JirA44/autoclip-studio-no-claude.git
cd autoclip-studio-no-claude
cp .env.example .env   # Windows: copy .env.example .env
# edit .env — set AI_BASE_URL, AI_MODEL, and AI_API_KEY if needed
./start.sh             # Windows: start.cmd
```

UI: http://localhost:8000 (or `PORT` from `.env`, e.g. `8010`). Window title: **ACS — generative studio**.

Windows desktop: `start-desktop.cmd` (or `start-desktop.vbs` / shortcut `ACS.lnk`) loads `.env`, opens the browser if ACS already answers HTTP 200, otherwise starts the server in the background, waits for HTTP 200, then opens the UI. Logs: `D:\Temp\acs-launch.log`. Claude is not required.

Offline smoke (no network):

```bash
AI_MOCK=1 ./start.sh --no-browser
```

**Requirements:** Python 3.11+. FFmpeg is used by the Quick engine (bundled helper or system install).

## Language, autoconfig, updates

- Click the **flag** next to ACS to switch **French / English / Vietnamese**. The choice is remembered.
- First start configures language and, when `.env` has no `AI_BASE_URL`, a local model ACS can reach on this computer (`127.0.0.1` only).
- While ACS is open it can check and **download updates in the background**, at most once a day. The Updates panel shows the last successful check; a failed attempt is listed separately. **Check now** asks immediately. Restart to finish. After an upgrade, **What's new** lists this version.
- If no AI is reachable, the UI shows **Connect your AIs**. Connections lists MCP names found on this computer (names only; nothing is started or uploaded). Status and the banner follow a live probe; Scan again retries Ollama.

Details: [docs/AUTO.md](docs/AUTO.md). French: [README_FR.md](README_FR.md).

## Bring your own AI

| Variable | Example | Role |
|---|---|---|
| `AI_BASE_URL` | `http://127.0.0.1:11434/v1` | Ollama, LM Studio, OpenAI, Groq, OpenRouter, custom HTTP… |
| `AI_API_KEY` | *(optional locally)* | Bearer token when the provider requires it |
| `AI_MODEL` | `llama3.2` / `gpt-4o-mini` / … | Model id (prefer a non-thinking instruct model) |
| `AI_MOCK=1` | | Offline smoke responses |

Anthropic is **not** bundled. Pointing `AI_BASE_URL` at a third-party Anthropic-compatible proxy is your choice — this fork does not embed the Claude Agent SDK.

French guide: **[README_FR.md](README_FR.md)**. Collaboration: **[docs/COLLAB.md](docs/COLLAB.md)**.

## What works

- Studio UI: topic → plan (optional) → **Quick** short (voice, captions, stock or animated backgrounds)
- The script must explain the topic. Off-topic shot lists are retried once, then the job fails (no MP4).
- Without a stock key, Quick draws ACS fact cards on brand-coloured motion backgrounds (1080×1920).
- The MP4 aims at the requested length (±3 s). A short that misses that window fails instead of shipping.
- Templates / sheets / brand kits / export / dubs where they only need the text layer + ffmpeg
- Share a project as an **ACS share brief** (JSON) so another ACS can remake a similar short
- Optional: ElevenLabs, Pixabay/Pexels, GitHub token (keys stay out of git)

## Collaboration

ACS is **local and single-user**. There is no live multi-user editing. Share:

1. the **share brief** (`GET /api/projects/{id}/share`) — another ACS imports it with `POST /api/share/import`
2. the **MP4**
3. the **layers ZIP** (scenes, captions, SRT, audio) for an external editor

Optional pipeline: **ACS generates** the short → an external clipper or editor may recut it. ACS does not clip long videos and does not bundle a clipper.

## What is removed or disabled

- Claude Agent SDK dependency and Claude Code / Anthropic login flows
- Claude Motion (HyperFrames agent) — selecting it returns a clear error; use **Quick**
- Upstream demos that quote Opus token counts and API dollar costs

## Flow (this fork)

```
 topic · website · GitHub · files
        │
        ▼
 your AI (OpenAI-compatible) ── script / plan / hooks / post copy
        │
        ▼
 Quick engine (ffmpeg): voice-over + captions over clips or animated backgrounds  ~1 min
        │
        ▼
 review · edit · other formats · dub · export MP4 / layers / share brief
        │
        ▼
 optional: external editor or clipper (not bundled)
```

## Project layout (fork-relevant)

| Path | Role |
|---|---|
| `app/ai_provider.py` | OpenAI-compatible chat client |
| `app/claude.py` | Upstream-compatible API surface → BYO backend |
| `app/motion.py` | Motion stubs (disabled) |
| `app/render.py` | Quick engine (ffmpeg) |
| `app/share.py` | Share brief export / import (single-user collab) |
| `.env.example` | `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` |

## License

MIT (upstream). Credit: fork of [OpenYard AutoClip Studio](https://github.com/openyard-cloud/autoclip-studio). ACS is a generative studio; it is not a long-video clipper.
