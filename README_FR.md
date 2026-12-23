# ACS — fork **BYO AI** d’AutoClip Studio (sans Claude Agent SDK)

Fork de [openyard-cloud/autoclip-studio](https://github.com/openyard-cloud/autoclip-studio)
pour tourner **sans** Claude Agent SDK, login Claude, ni Claude Motion.

**Apportez votre IA** — endpoint OpenAI-compatible (Ollama, LM Studio, OpenAI, Groq,
OpenRouter, proxy custom). Moteur vidéo par défaut : **Quick** (ffmpeg + edge-tts).

| | Ce fork | Upstream OpenYard |
|---|---|---|
| Textes / plans | Votre endpoint (`AI_BASE_URL`) | Claude Agent SDK |
| Motion (agent HyperFrames) | **Désactivé** | Claude Motion |
| Moteur par défaut | **Quick** (ffmpeg) | Claude Motion |
| Setup requis | `.env` (endpoint AI) | « Connect Claude » |

## Démarrage

```bat
git clone https://github.com/JirA44/autoclip-studio-no-claude.git
cd autoclip-studio-no-claude
copy .env.example .env
REM éditer .env : AI_BASE_URL / AI_MODEL / AI_API_KEY

start.cmd
```

UI : http://localhost:8000 (ou le `PORT` défini dans `.env`, ex. `8010`).

Raccourci Bureau Windows : `ACS.lnk` (via `start-desktop.vbs`) lit `.env`, ouvre le navigateur si ACS répond déjà HTTP 200, sinon démarre le serveur en arrière-plan, attend HTTP 200, puis ouvre l’UI. Journaux : `D:\Temp\acs-launch.log`. Aucun login Claude.

Smoke hors réseau :

```bat
set AI_MOCK=1
.venv\Scripts\python -m app --no-browser
```

**Prérequis :** Python 3.11+. FFmpeg pour le moteur Quick.

## Bring your own AI

| Variable | Exemple | Rôle |
|---|---|---|
| `AI_BASE_URL` | `http://127.0.0.1:11434/v1` | Ollama, LM Studio, Groq, OpenRouter, OpenAI, proxy… |
| `AI_API_KEY` | *(optionnel en local)* | Bearer token si le fournisseur l’exige |
| `AI_MODEL` | `llama3.2` / `gpt-4o-mini` / … | Id modèle (préférer un instruct sans thinking) |
| `AI_MOCK=1` | | Smoke hors réseau |

Anthropic n’est **pas** embarqué. Pointer `AI_BASE_URL` vers un proxy compatible
Anthropic reste *votre* choix — ce fork n’embarque pas le Claude Agent SDK.

English README: **[README.md](README.md)**.

## Ce qui marche

- UI Studio : sujet → plan (optionnel) → short **Quick** (voix, sous-titres, stock ou fonds animés)
- Templates / feuilles / brand kits / export / dubs quand seul le texte + ffmpeg suffisent
- Optionnel : ElevenLabs, Pixabay/Pexels, token GitHub (clés hors Git)

## Limites (volontaires)

- Pas de Claude Motion / agent Opus embarqué
- Qualité texte = qualité de **votre** modèle / endpoint
- Pas de démos tokens Opus / coûts API dollars dans la doc publique

## Fichiers fork

- `app/ai_provider.py` — client OpenAI-compatible
- `app/claude.py` — surface API amont, backend BYO
- `app/motion.py` — stubs, Motion disabled
- `app/render.py` — moteur Quick (ffmpeg)
- `.env.example` — `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL`

## Licence

MIT (upstream). Crédit : fork de [OpenYard AutoClip Studio](https://github.com/openyard-cloud/autoclip-studio).
