# Changelog

What's new in **ACS** (generative short studio), newest first. Fork of [OpenYard AutoClip Studio](https://github.com/openyard-cloud/autoclip-studio). ACS is not a long-video clipper. Releases: [JirA44/autoclip-studio-no-claude](https://github.com/JirA44/autoclip-studio-no-claude/releases). To update, see the README.

## Fork — explainer scripts and fact cards — 2027-01-01

- Quick scripts must **explain the topic**. Shot lists (“a woman reads…”) are rejected.
- If the first script misses the brief, ACS retries once, then stops. No MP4 is written for an off-topic script.
- Without stock footage, scenes use ACS honey colours plus a readable fact card (headline + badge) at 1080×1920.
- Stock clips still apply when a Pixabay/Pexels key is set.

## Fork — identity, share brief — 2026-12-23

- Public name **ACS — generative studio** (window title, README, GitHub description). Credit: fork of OpenYard AutoClip Studio. Not the long-video clipper also nicknamed AutoClip.
- Share brief JSON (`GET /api/projects/{id}/share`, `POST /api/share/import`) for single-user hand-off. See `docs/COLLAB.md`.
- Update check looks at this fork’s GitHub releases, not upstream OpenYard.

## Fork — BYO AI (no Claude Agent SDK) — 2026-12-17

- **Bring your own AI** via `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` (OpenAI-compatible). `AI_MOCK=1` for offline smoke.
- **Default engine is Quick** (ffmpeg). Claude Motion / HyperFrames agent paths are disabled.
- Connections UI no longer requires Claude login; Anthropic SDK not bundled.
- BYO chat: if an Ollama thinking model leaves `content` empty, the client reads JSON from `reasoning`.
- Windows: `start-desktop.cmd` for a desktop shortcut — loads `.env`, reuses a running UI, otherwise calls `start.cmd`.
- Windows desktop: wait for HTTP 200, start in the background, logs in `D:\Temp`. UI and shortcut branded **ACS**.

## v0.1.0 — 2026-12-15

The first numbered version. AutoClip Studio already turns a topic, a website or a GitHub repo into a finished short video with Claude. From now on every version is listed here, and the app tells you when a newer one is out.

- **The same video in other formats:** make a finished video in 9:16, 16:9 or 1:1 without making it again. Each format is a version next to the original, with its own download, cover and layers.
- **Dub a video into another language:** the voice, captions and on-screen texts change, the picture stays. A line that runs long is read a little faster and its scene held longer, so no word is cut; fonts without the new letters are swapped for ones that have them.
- **A series from a sheet:** paste rows from Google Sheets or Excel, or upload a CSV, and each row becomes an episode of a template, with its own texts, numbers and pictures. Every row is checked first, and you can preview the first one in the design.
- **Share templates, and a gallery to start from:** export a template as one `.autoclip-template` file and import it on any computer. Templates → Gallery lists shared templates; the first is Planet facts.
- **Claude Motion installs on a new computer again:** the one-click install no longer stops with "Unknown skill(s)". AutoClip now brings the HyperFrames skills it needs itself.
- **Better on phones:** a video's page no longer scrolls sideways, and all five tabs fit on a small screen in English and Vietnamese.
- **Know when there's a new version:** once a day AutoClip checks GitHub for a newer version and shows what's new and how to update. Turn it off in Connections → Updates. The version you have is shown in Connections and at the bottom of the sidebar.

Behind the scenes: AutoClip moved to the [openyard-cloud](https://github.com/openyard-cloud) organization on GitHub, and every change is now checked automatically before it's merged (tests, and a security review of the code).
