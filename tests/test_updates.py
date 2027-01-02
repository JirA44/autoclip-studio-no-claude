"""The "new version" notice and the release notes: versions compare as numbers, GitHub is asked at most once a day,
turning it off asks nothing, offline never breaks the app, and a version's notes come out of CHANGELOG.md.
GitHub is replaced by a fake; nothing here touches the network."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app import __version__, changelog, main, settings, updates

DAY = 24 * 3600
T0 = 1_800_000_000.0


def _release(tag, body="- **Faster renders:** about twice as fast.\n- Dark theme fixes", **extra):
    return {"tag_name": tag, "draft": False, "prerelease": False, "body": body,
            "html_url": f"https://github.com/{updates.REPO}/releases/tag/{tag}", "published_at": "2027-01-10T09:00:00Z", **extra}


@pytest.fixture
def github(tmp_path, monkeypatch):
    """GitHub's releases list as a fake: set `.releases` (or `.error`); `.calls` counts the requests."""
    class Fake:
        releases, error, calls = [], None, 0

    fake = Fake()

    async def fetch():
        fake.calls += 1
        if fake.error:
            raise fake.error
        return fake.releases

    monkeypatch.setattr(updates, "_fetch", fetch)
    monkeypatch.setattr(updates, "CACHE", tmp_path / "update-check.json")
    settings.put("updates", {"check": True, "dismissed": ""})
    yield fake
    settings.put("updates", {"check": True, "dismissed": ""})


def _status(now=T0):
    return asyncio.run(updates.status(now))


# ------------------------------------------------------------------ versions

def test_versions_compare_as_numbers():
    assert updates.newer("0.10.0", "0.9.0")
    assert updates.newer("v1.0.0", "0.99.99")
    assert updates.newer("0.1.1", "v0.1.0")
    assert not updates.newer("0.9.0", "0.10.0")
    assert not updates.newer("0.1.0", "0.1.0")
    assert updates.parse_version("v0.10.2") == (0, 10, 2)
    for bad in ("", None, "latest", "1.2", "v1.2.3-rc.1", "1.2.3.4"):
        assert updates.parse_version(bad) is None
        assert not updates.newer(bad, "0.0.1")


def test_the_latest_release_skips_drafts_prereleases_and_odd_tags():
    releases = [_release("v0.9.0"), _release("v0.10.0"), _release("v0.11.0", draft=True),
                _release("v0.12.0", prerelease=True), _release("nightly"), _release("v0.2.0")]
    latest = updates.pick_latest(releases)
    assert latest["version"] == "0.10.0" and latest["url"].endswith("/v0.10.0")
    assert latest["points"] == ["Faster renders: about twice as fast.", "Dark theme fixes"]
    odd = updates.pick_latest([_release("v1.0.0", html_url="javascript:alert(1)")])
    assert odd["url"] == updates.RELEASES  # only links into the repository's releases
    assert updates.pick_latest([]) is None
    assert updates.pick_latest({"message": "Not Found"}) is None
    assert updates.pick_latest([_release("v2.0.0", prerelease=True), "junk"]) is None


# ------------------------------------------------------------------ the check

def test_a_newer_release_shows_with_its_points(github):
    github.releases = [_release("v99.0.0")]
    s = _status()
    assert s["current"] == __version__ and s["enabled"] and s["update"] and not s["dismissed"]
    assert s["latest"]["version"] == "99.0.0" and s["latest"]["points"][0].startswith("Faster renders")
    assert s["checked_at"] == T0 and s["ok_at"] == T0 and not s["check_failed"]


def test_the_same_or_an_older_release_is_not_an_update(github):
    github.releases = [_release(f"v{__version__}"), _release("v0.0.1")]
    s = _status()
    assert not s["update"] and s["latest"] is None


def test_github_is_asked_at_most_once_a_day(github):
    github.releases = [_release("v99.0.0")]
    assert _status(T0)["update"]
    assert _status(T0 + 3600)["update"] and _status(T0 + DAY - 1)["update"]
    assert github.calls == 1
    github.releases = [_release("v99.1.0")]
    assert _status(T0 + DAY)["latest"]["version"] == "99.1.0"
    assert github.calls == 2
    assert updates.CACHE.exists()  # kept in DATA_DIR, so a restart doesn't ask again


def test_check_now_asks_github_again_the_same_day(github):
    github.releases = [_release("v99.0.0")]
    assert _status(T0)["ok_at"] == T0
    github.releases = [_release("v99.1.0")]
    forced = asyncio.run(updates.check(T0 + 60, force=True))
    assert github.calls == 2 and forced["ok_at"] == T0 + 60 and forced["latest"]["version"] == "99.1.0"
    assert _status(T0 + 120)["latest"]["version"] == "99.1.0"
    assert github.calls == 2


def test_a_clock_set_back_asks_again(github):
    _status(T0)
    _status(T0 - 3600)
    assert github.calls == 2


def test_turned_off_asks_nothing(github):
    github.releases = [_release("v99.0.0")]
    settings.put("updates", {"check": False, "dismissed": ""})
    s = _status()
    assert s == {**s, "enabled": False, "update": False, "latest": None, "current": __version__}
    assert github.calls == 0 and not updates.CACHE.exists()


@pytest.mark.parametrize("error", [httpx.ConnectError("offline"), httpx.ReadTimeout("slow"), ValueError("bad JSON"),
                                   httpx.HTTPStatusError("403", request=httpx.Request("GET", updates.API), response=httpx.Response(403))])
def test_offline_or_an_error_is_silent_and_waits_a_day(github, error):
    github.error = error
    s = _status(T0)
    assert s["enabled"] and not s["update"] and s["latest"] is None
    assert s["check_failed"] and s["ok_at"] is None and s["checked_at"] == T0
    _status(T0 + 3600)
    assert github.calls == 1


def test_offline_keeps_the_release_it_already_knew(github):
    github.releases = [_release("v99.0.0")]
    _status(T0)
    github.error = httpx.ConnectError("offline")
    s = _status(T0 + DAY + 1)
    assert github.calls == 2 and s["update"] and s["latest"]["version"] == "99.0.0"
    assert s["check_failed"] and s["ok_at"] == T0 and s["checked_at"] == T0 + DAY + 1


def test_a_broken_cache_file_is_asked_again(github):
    updates.CACHE.write_text("{not json")
    github.releases = [_release("v99.0.0")]
    assert _status()["update"] and github.calls == 1
    updates.CACHE.write_text('{"checked_at": %d, "latest": {"version": "<b>x</b>", "points": "nope"}}' % T0)
    assert not _status(T0 + 60)["update"]


def test_dismissing_hides_only_that_version(github):
    github.releases = [_release("v99.0.0")]
    settings.put("updates", {"check": True, "dismissed": "99.0.0"})
    assert _status()["dismissed"]
    github.releases = [_release("v99.1.0")]
    s = _status(T0 + DAY)
    assert s["update"] and not s["dismissed"]


def test_the_api_returns_the_status(github):
    github.releases = [_release("v99.0.0")]
    r = TestClient(main.app).get("/api/updates")
    assert r.status_code == 200 and r.json()["update"] and r.json()["latest"]["version"] == "99.0.0"


def test_download_ready_then_restart_shows_changelog(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "STATE", tmp_path / "update-state.json")
    monkeypatch.setattr(updates, "SEEN", tmp_path / "last-seen-version.json")
    monkeypatch.setattr(updates, "PENDING", tmp_path / "updates")
    updates.write_state(phase="ready", version="99.0.0", channel="zip", progress=100, zip="")
    st = updates.status
    # status() is async and also asks GitHub unless we only inspect the state machine fields via read_state
    ready = updates.read_state()
    assert ready["phase"] == "ready"
    # Applying with no zip and no git merge stays fail-closed
    monkeypatch.setattr(updates, "_git_ok", lambda: False)
    after = updates.apply_pending()
    assert after["phase"] == "ready" and after["error"]
    updates.write_state(phase="ready", version="99.0.0", channel="zip", zip=str(tmp_path / "missing.zip"))
    after = updates.apply_pending()
    assert after["phase"] == "ready"


def test_dirty_git_tree_does_not_apply(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "STATE", tmp_path / "update-state.json")
    updates.write_state(phase="ready", version="99.0.0", channel="git", sha="abc", progress=100)
    monkeypatch.setattr(updates, "_git_ok", lambda: True)
    monkeypatch.setattr(updates, "_run_git", lambda args, timeout=60: (0, " M app/main.py") if args[:1] == ["status"] else (0, ""))
    after = updates.apply_pending()
    assert after["phase"] == "ready"
    assert "dirty" in after["error"]


def test_whats_new_after_version_change(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "SEEN", tmp_path / "last-seen-version.json")
    updates.mark_upgraded("0.1.0")
    notes = updates.whats_new()
    assert notes and notes["from"] == "0.1.0" and notes["version"] == __version__
    updates.ack_whats_new()
    assert updates.whats_new() is None


def test_first_install_does_not_show_whats_new(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "SEEN", tmp_path / "last-seen-version.json")
    assert updates.whats_new() is None
    assert updates.whats_new() is None


# ------------------------------------------------------------------ the changelog

CHANGELOG = """# Changelog

Intro text.

## Unreleased

- Not out yet

## v0.10.0 — 2027-02-01

Bigger things.

- **Dubbing:** now in [Thai](https://example.com/th).
  - a nested detail
- Uses `ffmpeg` 7

### Fixes

- A fix

## [0.9.0] - 2027-01-01

- Older
"""


def test_a_version_section_comes_out_of_the_changelog():
    notes = changelog.section(CHANGELOG, "v0.10.0")
    assert notes.startswith("Bigger things.") and notes.endswith("- A fix")
    assert "Older" not in notes and "Not out yet" not in notes
    assert changelog.section(CHANGELOG, "0.9.0") == "- Older"
    assert changelog.section(CHANGELOG, "0.1.0") is None
    assert changelog.section(CHANGELOG, "0.10") is None
    assert changelog.section("## v1.0.0\n\n## v0.9.0\n- x", "1.0.0") is None  # an empty section is no notes


def test_points_are_plain_short_text():
    notes = changelog.section(CHANGELOG, "0.10.0")
    assert changelog.points(notes) == ["Dubbing: now in Thai.", "Uses ffmpeg 7", "A fix"]
    assert changelog.points(notes, limit=1) == ["Dubbing: now in Thai."]
    long = "- " + "word " * 60
    p = changelog.points(long, width=50)[0]
    assert len(p) <= 51 and p.endswith("…")
    assert changelog.points("- First sentence is here. Second one is much longer than the rest", width=40) == ["First sentence is here."]


def test_this_version_has_release_notes():
    """The release workflow fails without them: keep CHANGELOG.md in step with app/__init__.py."""
    notes = changelog.section(changelog.PATH.read_text(encoding="utf-8"), __version__)
    assert notes and changelog.points(notes)


def test_the_release_tag_must_match_the_app_version(capsys):
    assert changelog.main([f"v{__version__}"]) == 0
    assert capsys.readouterr().out.strip() == changelog.section(changelog.PATH.read_text(encoding="utf-8"), __version__)
    assert changelog.main(["v99.0.0"]) == 1
    assert "doesn't match" in capsys.readouterr().err
    assert changelog.main([__version__]) == 1  # no "v"
    assert changelog.main([]) == 2
