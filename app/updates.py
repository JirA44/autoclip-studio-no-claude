"""The "new version" notice. At most once a day, while the app is open, ask GitHub for AutoClip's newest release and
say so when it's newer than this copy. The answer and the time are kept in DATA_DIR, so restarts don't ask again.

Nothing about the user is sent: a plain, unauthenticated request with a short timeout. Offline or a GitHub error
keeps the last known answer and waits for the next day, never an error in the UI. Turned off in Connections → Updates.
"""
import asyncio
import json
import logging
import re
import time
from pathlib import Path

import httpx

from . import __version__, changelog, settings
from .config import DATA_DIR, ROOT

REPO = "JirA44/autoclip-studio-no-claude"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=20"
TAGS = f"https://api.github.com/repos/{REPO}/tags?per_page=20"
RAW_MAIN = f"https://raw.githubusercontent.com/{REPO}/main/app/__init__.py"
ZIP_MAIN = f"https://github.com/{REPO}/archive/refs/heads/main.zip"
RELEASES = f"https://github.com/{REPO}/releases"
CACHE = DATA_DIR / "update-check.json"
STATE = DATA_DIR / "update-state.json"
SEEN = DATA_DIR / "last-seen-version.json"
PENDING = DATA_DIR / "updates"
EVERY = 24 * 3600  # seconds between checks
TIMEOUT = 5
DOWNLOAD_TIMEOUT = 60

log = logging.getLogger("autoclip.updates")
_lock = asyncio.Lock()  # two tabs opening at once ask GitHub once


def parse_version(tag) -> tuple[int, int, int] | None:
    """`v1.2.3` or `1.2.3` as numbers, so 0.10.0 sorts after 0.9.0. Anything else (pre-release suffixes too) is None."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(tag or "").strip())
    return tuple(int(n) for n in m.groups()) if m else None


def newer(version, than) -> bool:
    a, b = parse_version(version), parse_version(than)
    return bool(a and b and a > b)


def _link(url) -> str:
    """The release page, only ever a link into this repository on GitHub (the UI puts it in an <a href>)."""
    url = str(url or "")
    return url if url.startswith(RELEASES + "/") and not re.search(r'[\s"<>\']', url) else RELEASES


def pick_latest(releases) -> dict | None:
    """The highest published version among GitHub's releases: drafts, pre-releases and tags that aren't vX.Y.Z don't count."""
    best = None
    for r in releases if isinstance(releases, list) else []:
        if not isinstance(r, dict) or r.get("draft") or r.get("prerelease"):
            continue
        v = parse_version(r.get("tag_name"))
        if v and (best is None or v > best[0]):
            best = (v, r)
    if not best:
        return None
    v, r = best
    return {"version": ".".join(map(str, v)), "url": _link(r.get("html_url")),
            "points": changelog.points(r.get("body") or ""), "published_at": r.get("published_at")}


def _clean(latest) -> dict | None:
    """A cached release, if it still has the shape the UI expects (the file may be old or edited by hand)."""
    if not isinstance(latest, dict) or not parse_version(latest.get("version")):
        return None
    pts = latest.get("points")
    return {"version": str(latest["version"]).removeprefix("v"), "url": _link(latest.get("url")),
            "points": [str(p) for p in pts][:6] if isinstance(pts, list) else [], "published_at": latest.get("published_at")}


def _read_cache() -> dict:
    try:
        data = json.loads(CACHE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_cache(data: dict):
    try:
        tmp = CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1))
        tmp.replace(CACHE)
    except OSError as e:
        log.info("update check: couldn't save %s: %s", CACHE, e)


async def _fetch():
    headers = {"Accept": "application/vnd.github+json", "User-Agent": f"AutoClipStudio/{__version__} (+https://github.com/{REPO})"}
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=headers) as c:
        r = await c.get(API)
        r.raise_for_status()
        return r.json()


def _ok_at(cache: dict):
    """Last successful GitHub answer. Older cache files only stored `checked_at`."""
    ok = cache.get("ok_at")
    if isinstance(ok, (int, float)):
        return ok
    checked = cache.get("checked_at")
    if cache.get("failed"):
        return None
    return checked if isinstance(checked, (int, float)) else None


def _notice(cache: dict) -> dict:
    checked = cache.get("checked_at")
    return {
        "checked_at": checked if isinstance(checked, (int, float)) else None,
        "ok_at": _ok_at(cache),
        "failed": bool(cache.get("failed")),
        "latest": _clean(cache.get("latest")),
    }


async def check(now: float | None = None, force: bool = False) -> dict:
    """The cached answer `{checked_at, ok_at, failed, latest}`.

    GitHub is asked again when the last *attempt* is a day old, unless `force`
    (the Check now button). A failed attempt still waits a day so ACS does not
    hammer GitHub; `ok_at` stays the last successful check.
    """
    now = time.time() if now is None else now
    async with _lock:
        cache = _read_cache()
        checked = cache.get("checked_at")
        if not force and isinstance(checked, (int, float)) and 0 <= now - checked < EVERY:  # a clock set back asks again
            return _notice(cache)
        try:
            cache = {**cache, "checked_at": now, "ok_at": now, "failed": False, "latest": pick_latest(await _fetch())}
        except Exception as e:  # offline, timeout, rate limit, bad JSON: keep what we knew, try tomorrow
            log.info("update check failed: %s", e)
            cache = {**cache, "checked_at": now, "ok_at": _ok_at(cache), "failed": True, "latest": _clean(cache.get("latest"))}
        _write_cache(cache)
        return _notice(cache)


def _read_json(path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        tmp.replace(path)
    except OSError as e:
        log.info("update: couldn't save %s: %s", path, e)


def read_state() -> dict:
    data = _read_json(STATE, {})
    phase = data.get("phase") if data.get("phase") in (
        "idle", "checking", "available", "downloading", "ready", "applying", "error") else "idle"
    return {
        "phase": phase,
        "version": str(data.get("version") or ""),
        "channel": str(data.get("channel") or ""),
        "progress": int(data.get("progress") or 0),
        "error": str(data.get("error") or ""),
        "sha": str(data.get("sha") or ""),
        "zip": str(data.get("zip") or ""),
    }


def write_state(**kwargs):
    cur = read_state()
    cur.update(kwargs)
    _write_json(STATE, cur)
    return cur


def local_notes(version: str | None = None) -> list[str]:
    try:
        notes = changelog.section(changelog.PATH.read_text(encoding="utf-8"), version or __version__)
    except OSError:
        notes = None
    return changelog.points(notes or "", limit=8) if notes else []


def whats_new() -> dict | None:
    """After a version change, the CHANGELOG points for this copy. First install stays quiet."""
    seen = _read_json(SEEN, {})
    last = str(seen.get("version") or "")
    if not last:
        _write_json(SEEN, {"version": __version__})
        return None
    if last == __version__:
        if seen.get("acked"):
            return None
        # Same version, already shown? keep until the UI acks once after an upgrade.
        if not seen.get("pending_notes"):
            return None
    points = local_notes(__version__)
    return {"version": __version__, "from": last, "points": points}


def ack_whats_new():
    _write_json(SEEN, {"version": __version__, "acked": True, "pending_notes": False})


def mark_upgraded(previous: str):
    _write_json(SEEN, {"version": previous, "acked": False, "pending_notes": True})


def parse_app_version(text: str) -> str | None:
    m = re.search(r'__version__\s*=\s*["\'](\d+\.\d+\.\d+)["\']', text or "")
    return m.group(1) if m else None


def pick_tag(tags) -> dict | None:
    best = None
    for t in tags if isinstance(tags, list) else []:
        name = t.get("name") if isinstance(t, dict) else t
        v = parse_version(name)
        if v and (best is None or v > best[0]):
            best = (v, str(name))
    if not best:
        return None
    ver = ".".join(map(str, best[0]))
    return {"version": ver, "url": f"{RELEASES}/tag/v{ver}" if not str(best[1]).startswith("v") else f"{RELEASES}/tag/{best[1]}",
            "points": local_notes(ver), "channel": "github_tags", "ref": best[1]}


async def _get_json(url: str):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": f"AutoClipStudio/{__version__} (+https://github.com/{REPO})"}
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=headers, follow_redirects=True) as c:
        r = await c.get(url)
        r.raise_for_status()
        return r.json()


async def _get_text(url: str) -> str:
    headers = {"User-Agent": f"AutoClipStudio/{__version__} (+https://github.com/{REPO})"}
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=headers, follow_redirects=True) as c:
        r = await c.get(url)
        r.raise_for_status()
        return r.text


def _git_ok() -> bool:
    return (ROOT / ".git").exists()


def _run_git(args: list[str], timeout: int = 60) -> tuple[int, str]:
    import subprocess
    try:
        p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def git_remote_version() -> dict | None:
    """Fetch origin (download) and read the version on origin/main. Fail closed if git or network is missing."""
    if not _git_ok():
        return None
    code, _ = _run_git(["fetch", "origin", "--quiet"], timeout=90)
    if code != 0:
        return None
    code, sha = _run_git(["rev-parse", "origin/main"])
    if code != 0 or not sha:
        return None
    code, blob = _run_git(["show", "origin/main:app/__init__.py"])
    ver = parse_app_version(blob) if code == 0 else None
    if not ver:
        return None
    return {"version": ver, "sha": sha.splitlines()[0][:40], "channel": "git",
            "url": f"https://github.com/{REPO}", "points": local_notes(ver)}


async def find_offer() -> dict | None:
    """A newer version from GitHub releases, then tags, then origin/main. None if nothing newer or offline."""
    try:
        latest = pick_latest(await _fetch())
        if latest and newer(latest["version"], __version__):
            latest["channel"] = "github_releases"
            latest["ref"] = f"v{latest['version']}"
            return latest
    except Exception as e:
        log.info("release check failed: %s", e)
    try:
        tagged = pick_tag(await _get_json(TAGS))
        if tagged and newer(tagged["version"], __version__):
            return tagged
    except Exception as e:
        log.info("tag check failed: %s", e)
    git_offer = await asyncio.to_thread(git_remote_version)
    if git_offer and newer(git_offer["version"], __version__):
        return git_offer
    try:
        ver = parse_app_version(await _get_text(RAW_MAIN))
        if ver and newer(ver, __version__):
            return {"version": ver, "url": f"https://github.com/{REPO}", "points": local_notes(ver),
                    "channel": "github_main", "ref": "main"}
    except Exception as e:
        log.info("main version check failed: %s", e)
    return None


def _zip_url(offer: dict) -> str:
    channel = offer.get("channel")
    ver = offer.get("version")
    if channel == "github_releases" or channel == "github_tags":
        ref = offer.get("ref") or f"v{ver}"
        if not str(ref).startswith("v") and parse_version(ref):
            ref = f"v{ref}"
        return f"https://github.com/{REPO}/archive/refs/tags/{ref}.zip"
    return ZIP_MAIN


async def download_offer(offer: dict) -> dict:
    """Download the update in the background. Does not apply it."""
    write_state(phase="downloading", version=offer.get("version") or "", channel=offer.get("channel") or "",
                progress=5, error="", sha=offer.get("sha") or "", zip="")
    PENDING.mkdir(parents=True, exist_ok=True)
    if offer.get("channel") == "git" or _git_ok():
        write_state(progress=20)
        fetched = await asyncio.to_thread(git_remote_version)
        if fetched and (not offer.get("version") or fetched.get("version") == offer.get("version")
                        or newer(fetched.get("version"), __version__)):
            write_state(phase="ready", progress=100, sha=fetched.get("sha") or "", channel="git",
                        version=fetched.get("version") or offer.get("version") or "")
            return read_state()
    url = _zip_url(offer)
    dest = PENDING / f"acs-{offer.get('version') or 'next'}.zip"
    try:
        headers = {"User-Agent": f"AutoClipStudio/{__version__} (+https://github.com/{REPO})"}
        async with httpx.AsyncClient(timeout=DOWNLOAD_TIMEOUT, headers=headers, follow_redirects=True) as c:
            async with c.stream("GET", url) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length") or 0)
                done = 0
                tmp = dest.with_suffix(".part")
                with tmp.open("wb") as f:
                    async for chunk in r.aiter_bytes(64 * 1024):
                        f.write(chunk)
                        done += len(chunk)
                        if total:
                            write_state(progress=min(95, 20 + int(75 * done / total)))
                tmp.replace(dest)
        write_state(phase="ready", progress=100, zip=str(dest), channel=offer.get("channel") or "zip",
                    version=offer.get("version") or "")
    except Exception as e:
        log.info("update download failed: %s", e)
        write_state(phase="error", error="download failed", progress=0)
    return read_state()


_SKIP_APPLY = {".git", ".venv", "data", ".env", "__pycache__"}


def _apply_zip(zip_path: Path) -> bool:
    import zipfile
    from pathlib import Path as P
    zp = P(zip_path)
    if not zp.is_file():
        return False
    extract = PENDING / "extract"
    if extract.exists():
        import shutil
        shutil.rmtree(extract, ignore_errors=True)
    extract.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zp) as z:
        z.extractall(extract)
    roots = [p for p in extract.iterdir() if p.is_dir()]
    src = roots[0] if len(roots) == 1 else extract
    import shutil
    for item in src.iterdir():
        if item.name in _SKIP_APPLY or item.name.startswith(".env"):
            continue
        target = ROOT / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)
    return True


def apply_pending() -> dict:
    """Apply a downloaded update. Called at process start, before the UI loads. Fail closed."""
    st = read_state()
    if st["phase"] != "ready":
        return st
    write_state(phase="applying")
    previous = __version__
    applied = False
    if _git_ok():
        code, dirty = _run_git(["status", "--porcelain"])
        if code != 0 or dirty.strip():
            write_state(phase="ready", error="working tree is dirty; restart after saving local changes")
            return read_state()
    if st.get("channel") == "git" and _git_ok():
        sha = st.get("sha") or "origin/main"
        code, _ = _run_git(["merge", "--ff-only", sha], timeout=60)
        applied = code == 0
    elif st.get("zip"):
        try:
            applied = _apply_zip(Path(st["zip"]))
        except Exception as e:
            log.info("zip apply failed: %s", e)
            applied = False
    if applied:
        mark_upgraded(previous)
        write_state(phase="idle", progress=0, error="", zip="", sha="")
        try:
            if st.get("zip"):
                Path(st["zip"]).unlink(missing_ok=True)
        except OSError:
            pass
    else:
        write_state(phase="ready", error="couldn't apply the update")
    return read_state()


async def background_tick(force: bool = False):
    """While ACS is open: look for a newer version and download it. Applying waits for a restart.

    Automatic looks stay on the daily cap. `force` is only for Check now.
    """
    import os
    if os.environ.get("ACS_OFFLINE") == "1":
        return
    cfg = settings.get("updates")
    if not cfg.get("check"):
        return
    st = read_state()
    if st["phase"] in ("downloading", "ready", "applying"):
        return
    now = time.time()
    async with _lock:
        cache = _read_cache()
        last_tick = cache.get("tick_at")
        if not force and isinstance(last_tick, (int, float)) and 0 <= now - last_tick < EVERY:
            return
        cache["tick_at"] = now
        _write_cache(cache)
    write_state(phase="checking", error="")
    offer = await find_offer()
    if not offer:
        write_state(phase="idle", progress=0)
        return
    write_state(phase="available", version=offer["version"], channel=offer.get("channel") or "")
    await download_offer(offer)


async def background_loop():
    import os
    if os.environ.get("ACS_OFFLINE") == "1":
        return
    await asyncio.sleep(2)
    while True:
        try:
            await background_tick()
        except Exception as e:
            log.info("background update: %s", e)
            write_state(phase="error", error="check failed")
        await asyncio.sleep(EVERY)  # at most once a day; Check now still forces a look


async def status(now: float | None = None) -> dict:
    """What the UI shows: this version, whether checking is on, and a newer release if there is one."""
    cfg = settings.get("updates")
    st = read_state()
    notes = whats_new()
    out = {"current": __version__, "enabled": bool(cfg["check"]), "checked_at": None, "ok_at": None,
           "check_failed": False, "latest": None,
           "update": False, "dismissed": False, "phase": st["phase"], "progress": st["progress"],
           "restart_required": st["phase"] == "ready", "channel": st["channel"], "error": st["error"],
           "whats_new": notes}
    if not out["enabled"]:
        return out
    cache = await check(now)
    latest = cache.get("latest")
    out["checked_at"] = cache.get("checked_at")
    out["ok_at"] = cache.get("ok_at")
    out["check_failed"] = bool(cache.get("failed"))
    if latest and newer(latest["version"], __version__):
        out |= {"latest": latest, "update": True, "dismissed": cfg["dismissed"] == latest["version"]}
    elif st["phase"] in ("available", "downloading", "ready") and st.get("version") and newer(st["version"], __version__):
        points = local_notes(st["version"])
        out |= {"latest": {"version": st["version"], "url": RELEASES, "points": points, "published_at": None},
                "update": True, "dismissed": cfg["dismissed"] == st["version"]}
    return out
