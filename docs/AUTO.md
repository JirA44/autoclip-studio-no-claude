# ACS autoconfig, language, updates, local AI

This note is for the public ACS repo. French summary: [README_FR.md](../README_FR.md).

## Why

A first start should not require hunting through settings. Language, local models, and updates should be obvious in the UI.

## What

| Feature | Behaviour |
|---|---|
| Language flag | Sidebar flag switches `fr` / `en` / `vi`. English strings are the source keys. French lives in `static/locales/fr.json`, Vietnamese in `vi.json`. Composer and Connections copy is translated; public labels say ACS / your AI. |
| Autoconfig | First run stores UI language (OS if unset), default Connections sections, and a loopback AI endpoint when one answers. Later runs reuse the saved endpoint if `.env` is empty. |
| Local AI | Probes only `127.0.0.1` / `localhost`. Typical ports: Ollama 11434, LM Studio 1234, llama.cpp 8080, LocalAI 8081, Jan 1337, GPT4All 4891. If Ollama is installed but stopped, ACS may start `ollama serve` on this computer. Probes retry once with a longer wait. Ollama counts as reachable when `/api/version` answers even if `/api/tags` is slow. |
| MCP | Reads local MCP config files and lists server **names**. Commands and tokens are not shown, not executed, and not uploaded. |
| Banner | If no mock, no reachable loopback model, and no configured remote BYO URL, the UI shows **Connect your AIs** (FR: **Connectez vos IA**). The banner stays hidden until the first `/api/status`. `/api/status` `claude.ok` matches live reachability. Scan again retries Ollama. |
| Updates | Background check + download while ACS is open, at most once a day. The panel shows the last successful check and, separately, a failed attempt. **Check now** forces one look. Apply on next start. What's new dialog from `CHANGELOG.md`. Dirty git tree: fail closed. |

## How

1. Open ACS (`start-desktop.cmd` on Windows, port 8010 by default on this install).
2. Click the flag, pick a language.
3. If the banner appears, start Ollama/LM Studio or set `AI_BASE_URL` in `.env`, then Connections → Scan again.
4. When an update is ready, keep working, then restart ACS.

API: `GET /api/status` (includes `ai`, `mcp`, `need_ai`), `GET|POST /api/autoconfig`, `PUT /api/ui/lang`, `GET /api/updates`, `POST /api/updates/check`, `POST /api/updates/ack`.

## Limits

- No GitHub Releases or tags on this repository at the time of writing. The updater then compares `__version__` on `main`.
- MCP is discovery/status only. ACS does not drive video generation through MCP tools.
- Remote BYO URLs are trusted only because **you** put them in `.env`. Autoconfig never writes a non-loopback URL.
- Apply refuses a dirty git working tree so local edits are not overwritten.
