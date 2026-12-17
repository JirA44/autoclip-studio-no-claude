# AutoClip Studio — fork **sans Claude SDK**

Fork de [openyard-cloud/autoclip-studio](https://github.com/openyard-cloud/autoclip-studio)
pour tourner **sans** Claude Agent SDK obligatoire.

## Bring your own AI

Les textes (scripts, plans, hooks, posts…) passent par **votre** endpoint
OpenAI-compatible. Vous branchez ce que vous voulez :

| Variable | Exemple | Rôle |
|---|---|---|
| `AI_BASE_URL` | `http://127.0.0.1:11434/v1` | Ollama, LM Studio, Groq, OpenRouter, OpenAI, proxy custom… |
| `AI_API_KEY` | *(optionnel en local)* | Bearer token si le fournisseur l’exige |
| `AI_MODEL` | `llama3.2` / `gpt-4o-mini` / … | Id modèle |
| `AI_MOCK=1` | | Smoke hors réseau |

Anthropic n’est **pas** embarqué : possible seulement si *vous* pointez
`AI_BASE_URL` vers un proxy compatible de votre choix.

## Ce qui change vs upstream

| Upstream | Ce fork |
|---|---|
| Claude Agent SDK + login Claude | **Retiré** |
| Claude Motion (HyperFrames + agent) | **Désactivé** (erreur claire) |
| Calcul / textes | **BYO AI** (`app/ai_provider.py`) |
| Rendu short-form | Moteur **Quick** (ffmpeg + edge-tts) |

Ce companion short-form ne remplace pas un pipeline manga I2V dédié.

## Démarrage

```bat
git clone https://github.com/JirA44/autoclip-studio-no-claude.git
cd autoclip-studio-no-claude
copy .env.example .env
REM éditer .env : AI_BASE_URL / AI_MODEL / AI_API_KEY

python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m app --no-browser
```

UI : http://localhost:8000

Smoke offline :

```bat
set AI_MOCK=1
.venv\Scripts\python -m app --no-browser
```

## Limites

- Pas de Claude Motion / agent Opus embarqué.
- Qualité texte = qualité de **votre** modèle / endpoint.
- Stock footage, ElevenLabs, yt-dlp : optionnels (clés hors Git).
- Aucun MP4 de démo commité.

## Fichiers fork

- `app/ai_provider.py` — client OpenAI-compatible
- `app/claude.py` — API compatible amont, backend BYO
- `app/claude_prompts.py` — prompts
- `app/usage.py` — compteurs sans Agent SDK
- `app/motion.py` — stubs, Motion disabled

## Licence

MIT (upstream). Contributions bienvenues sur le provider et le moteur Quick.
