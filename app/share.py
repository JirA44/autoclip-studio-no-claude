"""Shareable project brief for another ACS install — local, single-user collab.

ACS has no live multi-user session. The minimum useful artefact is a JSON brief
(`acs-share`) that another ACS can POST back to `/api/projects`. Secrets, API
keys and local file paths are stripped. Finish or recut in an external editor
via Export → layers; ACS itself is a generative studio, not a clipper.
"""
from __future__ import annotations

PRODUCT = "ACS"
KIND = "generative-short-brief"
FORMAT = "acs-share"
FORMAT_VERSION = 1

# Request fields another ACS may reuse to remake a similar short. No secrets.
SHARE_KEYS = (
    "topic", "language", "duration", "format", "style", "notes", "voice",
    "voice_rate", "engine", "music", "sfx", "hook", "playbook_id",
)


def brief(project: dict) -> dict:
    req = project.get("request") or {}
    body = {k: req[k] for k in SHARE_KEYS if req.get(k) not in (None, "")}
    body.setdefault("engine", "classic")
    if body.get("engine") == "motion":
        body["engine"] = "classic"
    title = (project.get("timeline") or {}).get("title") or req.get("topic") or project.get("id")
    return {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "product": PRODUCT,
        "kind": KIND,
        "disclaimer": (
            "ACS is a generative short studio (topic → script → voice → captions → MP4). "
            "It is not a long-video clipper. Fork of OpenYard AutoClip Studio (MIT)."
        ),
        "title": title,
        "status": project.get("status"),
        "request": body,
        "import": "On another ACS: POST /api/projects with the `request` object (same topic, duration, format).",
        "optional_pipeline": (
            "ACS generates the short. Optionally finish or recut in an external editor "
            "using Export → layers (scenes, captions, SRT, audio stems). ACS does not clip long videos."
        ),
        "collab_gap": (
            "ACS is local and single-user. There is no live multi-user session, shared inbox, "
            "or concurrent editing. Share this JSON brief, the MP4, or the layers ZIP."
        ),
    }


def request_from_brief(data: dict) -> dict:
    """Validate a share file and return a ProjectIn-compatible request dict."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError("This isn't an ACS share brief")
    if int(data.get("format_version") or 0) != FORMAT_VERSION:
        raise ValueError("This share brief was made by a newer ACS — update ACS to open it")
    req = data.get("request")
    if not isinstance(req, dict):
        raise ValueError("Share brief has no request")
    topic = str(req.get("topic") or "").strip()
    if len(topic) < 3:
        raise ValueError("Share brief topic is too short")
    out = {k: req[k] for k in SHARE_KEYS if k in req and req[k] not in (None, "")}
    out["topic"] = topic
    out["engine"] = "classic" if out.get("engine") in (None, "", "motion") else out["engine"]
    duration = int(out.get("duration") or 15)
    out["duration"] = max(10, min(1200, duration))
    return out
