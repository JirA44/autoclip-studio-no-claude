# ACS — collaboration (local, single-user)

ACS runs on **this computer**, for **one user**. There is no live multi-user session, shared inbox, accounts, or concurrent editing.

That gap is intentional for now: adding real-time collab would be a different product.

## What you can share today

| Artefact | How | What the other person does |
|---|---|---|
| **Share brief** (`*.acs-share.json`) | Video → Export → **Share brief**, or `GET /api/projects/{id}/share` | On their ACS: `POST /api/share/import` with the JSON, or paste the `request` into `POST /api/projects` |
| **MP4** | Video → Export → Download | Watch, post, or recut |
| **Layers ZIP** | Video → Export → Prepare layers | Finish in CapCut, Premiere, DaVinci Resolve, Final Cut (scenes, captions, SRT, stems) |
| **Template file** (`.autoclip-template`) | Templates → Export | Import on another ACS (Templates → Import). Motion templates stay limited while Claude Motion is disabled in this fork |

The share brief contains the topic, language, duration, format and other non-secret request fields. It does **not** contain API keys, `.env`, or your local paths.

## Optional pipeline (ACS then an external clipper)

```
 topic
   │
   ▼
 ACS (this studio) ── generates an original short (script, voice, captions, MP4)
   │
   ▼
 optional: external editor or clipper ── recut / captions restyle / social crop
```

ACS **generates**. It does **not** take a long video and cut highlights. An external clipper, if you use one, is a separate tool. This repo does not bundle or depend on any clipper.

## Recreate from a brief (API)

```bash
# export
curl -sS http://127.0.0.1:8010/api/projects/PROJECT_ID/share -o short.acs-share.json

# import on another ACS (starts a new Quick render)
curl -sS -X POST http://127.0.0.1:8010/api/share/import \
  -H "Content-Type: application/json" \
  --data-binary @short.acs-share.json
```

French: ACS est un studio local mono-utilisateur. Partagez le brief JSON, le MP4 ou le ZIP des calques. Pas de session multi-utilisateur en direct.
