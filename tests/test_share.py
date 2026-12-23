"""Share brief: export strips secrets, import rebuilds a Quick request, bad files are refused."""
from fastapi.testclient import TestClient

from app import main, share


def test_brief_strips_secrets_and_forces_quick():
    p = {
        "id": "abc",
        "status": "ready",
        "request": {
            "topic": "Honey never spoils",
            "language": "English",
            "duration": 15,
            "format": "shorts",
            "engine": "motion",
            "notes": "SFW",
            "api_key": "SHOULD_NOT_LEAK",
            "AI_API_KEY": "nope",
        },
        "timeline": {"title": "Honey facts"},
    }
    b = share.brief(p)
    assert b["format"] == "acs-share" and b["product"] == "ACS"
    assert b["request"]["topic"] == "Honey never spoils"
    assert b["request"]["engine"] == "classic"
    assert "api_key" not in b["request"] and "AI_API_KEY" not in str(b)
    assert "clipper" in b["disclaimer"].lower() or "not a long-video clipper" in b["disclaimer"]


def test_request_from_brief_roundtrip():
    b = share.brief({
        "status": "ready",
        "request": {"topic": "Bees make honey", "duration": 15, "language": "English", "format": "shorts"},
    })
    req = share.request_from_brief(b)
    assert req["topic"] == "Bees make honey" and req["engine"] == "classic" and req["duration"] == 15


def test_request_from_brief_refuses_junk():
    try:
        share.request_from_brief({"format": "something-else"})
        assert False, "expected ValueError"
    except ValueError as e:
        assert "ACS share brief" in str(e)


def test_share_endpoint_404():
    client = TestClient(main.app)
    r = client.get("/api/projects/does-not-exist/share")
    assert r.status_code == 404
