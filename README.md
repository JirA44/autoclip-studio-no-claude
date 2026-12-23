# ACS — **BYO AI** fork of AutoClip Studio (no Claude Agent SDK)

Fork of [openyard-cloud/autoclip-studio](https://github.com/openyard-cloud/autoclip-studio) that runs **without** Claude Agent SDK, Claude login, or Claude Motion.

**Bring your own AI** — any OpenAI-compatible endpoint (Ollama, LM Studio, OpenAI, Groq, OpenRouter, custom proxy). Default video engine is **Quick** (ffmpeg + edge-tts).

| | This fork | Upstream OpenYard |
|---|---|---|
| Text / planning | Your endpoint via `AI_BASE_URL` | Claude Agent SDK |
| Motion (HyperFrames agent) | **Disabled** | Claude Motion |
| Default engine | **Quick** (ffmpeg) | Claude Motion |
| Required setup | `.env` with AI endpoint | “Connect Claude” |

## Quick start

```bash
git clone https://github.com/JirA44/autoclip-studio-no-claude.git
cd autoclip-studio-no-claude
cp .env.example .env   # Windows: copy .env.example .env
# edit .env — set AI_BASE_URL, AI_MODEL, and AI_API_KEY if needed
./start.sh             # Windows: start.cmd
```

UI: http://localhost:8000 (or `PORT` from `.env`, e.g. `8010`).

Windows desktop: `start-desktop.cmd` (or `start-desktop.vbs` / shortcut `ACS.lnk`) loads `.env`, opens the browser if ACS already answers HTTP 200, otherwise starts the server in the background, waits for HTTP 200, then opens the UI. Logs: `D:\Temp\acs-launch.log`. Claude is not required.

Offline smoke (no network):

```bash
AI_MOCK=1 ./start.sh --no-browser
```

**Requirements:** Python 3.11+. FFmpeg is used by the Quick engine (bundled helper or system install).

## Bring your own AI

| Variable | Example | Role |
|---|---|---|
| `AI_BASE_URL` | `http://127.0.0.1:11434/v1` | Ollama, LM Studio, OpenAI, Groq, OpenRouter, custom HTTP… |
| `AI_API_KEY` | *(optional locally)* | Bearer token when the provider requires it |
| `AI_MODEL` | `llama3.2` / `gpt-4o-mini` / … | Model id (prefer a non-thinking instruct model) |
| `AI_MOCK=1` | | Offline smoke responses |

Anthropic is **not** bundled. Pointing `AI_BASE_URL` at a third-party Anthropic-compatible proxy is your choice — this fork does not embed the Claude Agent SDK.

French guide: **[README_FR.md](README_FR.md)**.

## What works

- Studio UI: topic → plan (optional) → **Quick** short (voice, captions, stock or animated backgrounds)
- Templates / sheets / brand kits / export / dubs where they only need the text layer + ffmpeg
- Optional: ElevenLabs, Pixabay/Pexels, GitHub token (keys stay out of git)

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
 review · edit · other formats · dub · export MP4 / layers
```

## Project layout (fork-relevant)

| Path | Role |
|---|---|
| `app/ai_provider.py` | OpenAI-compatible chat client |
| `app/claude.py` | Upstream-compatible API surface → BYO backend |
| `app/motion.py` | Motion stubs (disabled) |
| `app/render.py` | Quick engine (ffmpeg) |
| `.env.example` | `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` |

## License

MIT (upstream). Credit: fork of [OpenYard AutoClip Studio](https://github.com/openyard-cloud/autoclip-studio).
