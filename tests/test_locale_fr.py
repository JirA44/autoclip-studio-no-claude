"""French studio copy: composer leftovers must not stay English."""
import json
from pathlib import Path

FR = Path(__file__).resolve().parents[1] / "static" / "locales" / "fr.json"

COMPOSER = [
    "Any — ACS picks the structure",
    "ACS picks a structure that fits the topic.",
    "What is the video about? e.g. 5 surprising facts about the human brain — or “Turn the attached article into a 45-second explainer”",
    "Voice-over with captions over stock clips or animated backgrounds, editable scene by scene.",
    "Explainer, how-to, top list, myth vs fact, product launch, timeline…",
    "Quick writes it in chapters, each opening with a title card.",
    "GitHub repository",
    "Follow a video you like",
    "Style / tone",
    "No voice-over (music and captions only)",
    "Automatic: music that fits the video",
    "Myth vs fact",
    "Verify & save",
    "Listen to the free voice",
    "last successful check {when}",
    "last attempt failed {when}",
    "Ask your AI for ideas",
]


def test_french_composer_strings_are_translated():
    data = json.loads(FR.read_text(encoding="utf-8"))
    missing = [k for k in COMPOSER if k not in data]
    english = [k for k in COMPOSER if data.get(k) == k]
    assert not missing, missing
    assert not english, english
    assert "Claude" not in data["Any — ACS picks the structure"]
    assert data["Any — ACS picks the structure"].startswith("Libre")
