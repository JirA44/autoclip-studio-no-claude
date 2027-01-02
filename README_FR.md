# ACS — studio génératif de shorts (BYO AI)

**ACS** transforme un sujet en short original : script, voix, sous-titres, MP4. C’est un **studio génératif**, pas un clipper qui découpe de longues vidéos en extraits.

Ce dépôt est un fork de [OpenYard AutoClip Studio](https://github.com/openyard-cloud/autoclip-studio) (MIT). Le crédit reste à OpenYard. ACS n’est **pas** le clipper populaire aussi surnommé AutoClip (`zhouxiaoka/autoclip`, façon OpusClip). Ne pas présenter ce projet comme ce clipper, ni reprendre son nom pour le SEO.

Il tourne **sans** Claude Agent SDK, login Claude, ni Claude Motion.

**Apportez votre IA** — endpoint OpenAI-compatible (Ollama, LM Studio, OpenAI, Groq,
OpenRouter, proxy custom). Moteur vidéo par défaut : **Quick** (ffmpeg + edge-tts).

| | ACS (ce fork) | Upstream OpenYard |
|---|---|---|
| Métier | Shorts génératifs à partir d’un sujet | Même studio, branché Claude |
| Textes / plans | Votre endpoint (`AI_BASE_URL`) | Claude Agent SDK |
| Motion (agent HyperFrames) | **Désactivé** | Claude Motion |
| Moteur par défaut | **Quick** (ffmpeg) | Claude Motion |
| Setup requis | `.env` (endpoint AI) | « Connect Claude » |
| Collaboration | Local, un utilisateur ; brief / MP4 / ZIP calques | Même modèle local |

## Démarrage

```bat
git clone https://github.com/JirA44/autoclip-studio-no-claude.git
cd autoclip-studio-no-claude
copy .env.example .env
REM éditer .env : AI_BASE_URL / AI_MODEL / AI_API_KEY

start.cmd
```

UI : http://localhost:8000 (ou le `PORT` défini dans `.env`, ex. `8010`). Titre de fenêtre : **ACS — generative studio**.

Raccourci Bureau Windows : `ACS.lnk` (via `start-desktop.vbs`) lit `.env`, ouvre le navigateur si ACS répond déjà HTTP 200, sinon démarre le serveur en arrière-plan, attend HTTP 200, puis ouvre l’UI. Journaux : `D:\Temp\acs-launch.log`. Aucun login Claude.

Smoke hors réseau :

```bat
set AI_MOCK=1
.venv\Scripts\python -m app --no-browser
```

**Prérequis :** Python 3.11+. FFmpeg pour le moteur Quick.

## Langue, autoconfig, mises à jour

- Cliquez le **drapeau** à côté d’ACS pour choisir **français / anglais / vietnamien**. Le choix est mémorisé.
- Le premier démarrage règle la langue et, si `.env` n’a pas `AI_BASE_URL`, un modèle local joignable (`127.0.0.1` seulement).
- Tant qu’ACS est ouvert, il peut chercher et **télécharger une mise à jour en arrière-plan**, au plus une fois par jour. Le panneau Mises à jour affiche le dernier contrôle réussi ; une tentative échouée est indiquée à part. **Vérifier maintenant** interroge tout de suite. Redémarrez pour terminer. Après coup, **Nouveautés** affiche cette version.
- Si aucune IA n’est joignable, l’UI affiche **Connectez vos IA**. Connexions liste les noms MCP trouvés sur cet ordinateur (noms seulement ; rien n’est lancé ni envoyé). Le statut et le bandeau suivent une sonde réelle ; Scanner à nouveau relance Ollama.

Détails : [docs/AUTO.md](docs/AUTO.md). English: [README.md](README.md).

## Bring your own AI

| Variable | Exemple | Rôle |
|---|---|---|
| `AI_BASE_URL` | `http://127.0.0.1:11434/v1` | Ollama, LM Studio, Groq, OpenRouter, OpenAI, proxy… |
| `AI_API_KEY` | *(optionnel en local)* | Bearer token si le fournisseur l’exige |
| `AI_MODEL` | `llama3.2` / `gpt-4o-mini` / … | Id modèle (préférer un instruct sans thinking) |
| `AI_MOCK=1` | | Smoke hors réseau |

Anthropic n’est **pas** embarqué. Pointer `AI_BASE_URL` vers un proxy compatible
Anthropic reste *votre* choix — ce fork n’embarque pas le Claude Agent SDK.

English README: **[README.md](README.md)**. Collaboration : **[docs/COLLAB.md](docs/COLLAB.md)**.

## Ce qui marche

- UI Studio : sujet → plan (optionnel) → short **Quick** (voix, sous-titres, stock ou fonds animés)
- Le script doit expliquer le sujet. Une liste de plans hors sujet est relancée une fois, puis le job échoue (pas de MP4).
- Sans clé stock, Quick affiche des cartes factuelles ACS sur fonds animés aux couleurs miel (1080×1920).
- Le MP4 vise la durée demandée (±3 s). Un short hors fenêtre échoue au lieu d’être livré.
- Templates / feuilles / brand kits / export / dubs quand seul le texte + ffmpeg suffisent
- Partage d’un **brief ACS** (JSON) pour qu’un autre ACS refasse un short proche
- Optionnel : ElevenLabs, Pixabay/Pexels, token GitHub (clés hors Git)

## Collaboration

ACS est **local et mono-utilisateur**. Pas d’édition multi-utilisateur en direct. On partage :

1. le **brief** (`GET /api/projects/{id}/share`) — un autre ACS l’importe via `POST /api/share/import`
2. le **MP4**
3. le **ZIP des calques** (scènes, sous-titres, SRT, pistes audio) pour un monteur externe

Pipeline optionnel : **ACS génère** le short → un clipper ou un monteur externe peut recouper. ACS ne découpe pas de longues vidéos et n’embarque aucun clipper.

## Limites (volontaires)

- Pas de Claude Motion / agent Opus embarqué
- Qualité texte = qualité de **votre** modèle / endpoint
- Pas de démos tokens Opus / coûts API dollars dans la doc publique
- Pas de session collaborative temps réel

## Fichiers fork

- `app/ai_provider.py` — client OpenAI-compatible
- `app/claude.py` — surface API amont, backend BYO
- `app/motion.py` — stubs, Motion disabled
- `app/render.py` — moteur Quick (ffmpeg)
- `app/share.py` — brief de partage (collab mono-utilisateur)
- `.env.example` — `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL`

## Licence

MIT (upstream). Crédit : fork de [OpenYard AutoClip Studio](https://github.com/openyard-cloud/autoclip-studio). ACS est un studio génératif ; ce n’est pas un clipper de longues vidéos.
