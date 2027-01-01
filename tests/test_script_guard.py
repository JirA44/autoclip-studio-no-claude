"""Script coverage: shot lists fail, explainers pass, write_script retries once then stops."""
import asyncio

import pytest

from app import claude, render, script_guard

HONEY_SHOTS = {
    "title": "Why Honey Can Last for Years",
    "scenes": [
        {"text": "A woman reads a book at night, surrounded by flowers and a candle. The scene is filmed in a cozy kitchen."},
        {"text": "A man sips a glass of honey, smiling. The scene shows the same environment, but with a different person."},
        {"text": "A child plays with a honey jar, smiling. The scene shows the same location with a different child."},
    ],
}

HONEY_FACTS = {
    "title": "3 facts about honey",
    "scenes": [
        {"text": "Three facts about honey that explain why a sealed jar can last for years.", "card": "Honey facts"},
        {"text": "First fact: honey holds very little water, so microbes cannot grow.", "card": "Low water"},
        {"text": "Second fact: honey is acidic, which makes it a hard place for bacteria.", "card": "Natural acid"},
        {"text": "Third fact: bees add enzymes that help keep honey stable in the jar.", "card": "Bee enzymes"},
        {"text": "Save this and follow for the next kitchen fact.", "card": "Save and follow"},
    ],
}


def test_shot_list_from_23_dec_fails_coverage():
    ok, reasons = script_guard.check_coverage(HONEY_SHOTS, "Why honey can last for years without spoiling")
    assert ok is False
    assert any("shot" in r or "explain" in r or "call to action" in r for r in reasons)


def test_three_honey_facts_pass_coverage():
    ok, reasons = script_guard.check_coverage(HONEY_FACTS, "3 facts about honey")
    assert ok is True, reasons


def test_try_cta_and_dict_card_are_accepted():
    data = {
        "title": "Honey",
        "scenes": [
            {"text": "Honey is a supersaturated sugar solution produced by bees.", "card": {"title": "Sugar syrup"}},
            {"text": "First fact: honey has antimicrobial properties because of low water.", "card": "Low water"},
            {"text": "Try a jar of honey today.", "card": "Try honey"},
        ],
    }
    filled = script_guard.fill_cards(data)
    assert filled["scenes"][0]["card"] == "Sugar syrup"
    ok, reasons = script_guard.check_coverage(filled, "3 facts about honey")
    assert ok is True, reasons


def test_local_repair_names_topic_and_fills_length():
    data = {
        "title": "Kernels",
        "scenes": [
            {"text": "Tiny kernels hold pressure."},
            {"text": "Moisture turns to steam rapidly."},
            {"text": "Pressure builds to explosion."},
            {"text": "Starch turns to fluffy foam."},
            {"text": "Save this and follow for more kitchen science!"},
        ],
    }
    repaired = script_guard.local_repair(data, "Why popcorn pops", 25)
    ok, reasons = script_guard.check_coverage(repaired, "Why popcorn pops", duration=25)
    assert ok is True, reasons
    assert "popcorn" in repaired["script"].lower()
    assert len(repaired["script"].split()) >= 50


def test_seed_script_popcorn_covers_brief():
    data = script_guard.seed_script("Why popcorn pops", "English", 25)
    ok, reasons = script_guard.check_coverage(data, "Why popcorn pops", duration=25)
    assert ok is True, reasons
    assert "pops" in data["script"].lower()
    assert len(data["script"].split()) >= 50


def test_local_repair_leaves_shot_lists_alone():
    repaired = script_guard.local_repair(HONEY_SHOTS, "3 facts about honey", 25)
    ok, reasons = script_guard.check_coverage(repaired, "3 facts about honey", duration=25)
    assert ok is False
    assert any("shot" in r for r in reasons)


def test_fill_cards_adds_hook_facts_cta():
    data = script_guard.fill_cards({"scenes": [{"text": "Hook line here"}, {"text": "A fact"}, {"text": "Follow now"}]})
    assert data["scenes"][0]["badge"] == "HOOK"
    assert data["scenes"][-1]["badge"] == "CTA"
    assert data["scenes"][1]["card"]


def test_write_script_retries_once_then_fail_closed(monkeypatch):
    calls = {"n": 0}

    async def fake_ask(prompt, system="", **kwargs):
        calls["n"] += 1
        return HONEY_SHOTS

    monkeypatch.setattr(claude, "ask_json", fake_ask)

    async def _run():
        with pytest.raises(script_guard.ScriptCoverageError, match="after one retry"):
            await claude.write_script("3 facts about honey", "English", 25, "", "")

    asyncio.run(_run())
    assert calls["n"] == 2


def test_write_script_accepts_repair(monkeypatch):
    calls = {"n": 0}

    async def fake_ask(prompt, system="", **kwargs):
        calls["n"] += 1
        return HONEY_SHOTS if calls["n"] == 1 else HONEY_FACTS

    monkeypatch.setattr(claude, "ask_json", fake_ask)
    data = asyncio.run(claude.write_script("3 facts about honey", "English", 25, "", ""))
    assert calls["n"] == 2
    assert "low water" in data["script"].lower() or "little water" in data["script"].lower()
    assert data["scenes"][0].get("card")


def test_build_ass_draws_fact_card():
    words = [[0.0, 0.4, "Honey"], [0.4, 0.9, "lasts"]]
    ass = render.build_ass(words, "Honey lasts", 2.0, (1080, 1920), dict(render.DEFAULT_CAPTIONS),
                           card="Low water", badge="FACT 1", card_sub="Honey holds very little water",
                           meta="2 / 5")
    assert "Style: Card," in ass and "LOW WATER" in ass
    assert "FACT 1" in ass
    assert "Style: Sub," in ass and "Honey holds very little water" in ass
    assert "2 / 5" in ass
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
