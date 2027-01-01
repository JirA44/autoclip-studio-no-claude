"""Fail-closed check: the Quick script must explain the brief, not describe camera shots.

If the voice-over misses the topic, reads like a shot list, or has no call to action,
the pipeline retries once, then stops. No MP4 is written for a lying script.
"""
from __future__ import annotations

import re
from typing import Any

STOP = {
    "the", "and", "for", "with", "that", "this", "from", "about", "what", "when", "your",
    "you", "are", "was", "how", "why", "can", "without", "into", "over", "than", "then",
    "les", "des", "une", "dans", "pour", "avec", "sur", "sans", "que", "qui", "pas",
    "facts", "fact", "faits", "fait", "short", "video", "shorts",
}

SHOT = re.compile(
    r"\b(the scene|this scene|filmed|close-?up|we see|shot of|camera|b-?roll|"
    r"a woman|a man|a child|la scene|gros plan|on voit)\b",
    re.I,
)
CTA = re.compile(
    r"\b(follow|subscribe|save this|save and|share|comment|like and|"
    r"try |taste |discover |call to action|learn more|"
    r"abonne|abonnez|suivez|enregistre|partage|commente|essaie|goute)\b",
    re.I,
)
EXPLAIN = re.compile(
    r"\b(because|so that|therefore|means|low|water|acid|percent|moisture|"
    r"first|second|third|parce|donc|d'abord|ensuite|enfin|humidit[eé]|sucre)\b",
    re.I,
)
FACT_N = re.compile(r"\b(\d+)\s+(facts?|faits?)\b", re.I)


class ScriptCoverageError(ValueError):
    """The script does not cover the brief after one retry."""


def topic_terms(topic: str) -> list[str]:
    words = re.findall(r"[a-zA-Zà-ÿ0-9]{3,}", (topic or "").lower())
    out, seen = [], set()
    for w in words:
        if w in STOP or w in seen:
            continue
        seen.add(w)
        out.append(w)
    return out


def _script_text(data: dict) -> str:
    scenes = data.get("scenes") or []
    return " ".join(str(s.get("text") or "") for s in scenes if isinstance(s, dict))


def check_coverage(data: dict, topic: str, language: str = "English") -> tuple[bool, list[str]]:
    """Return (ok, reasons). `language` is reserved for later locale rules."""
    del language
    reasons: list[str] = []
    scenes = [s for s in (data.get("scenes") or []) if isinstance(s, dict) and str(s.get("text") or "").strip()]
    script = _script_text({"scenes": scenes})
    low = script.lower()
    if len(scenes) < 3:
        reasons.append("need at least 3 spoken scenes")
    terms = topic_terms(topic)
    hits = [t for t in terms if t in low]
    need = 1 if len(terms) <= 2 else min(2, len(terms))
    if terms and len(hits) < need:
        reasons.append("script does not name the topic: " + ", ".join(terms[:6]))
    shot_n = sum(1 for s in scenes if SHOT.search(str(s.get("text") or "")))
    if scenes and shot_n >= max(2, (len(scenes) + 1) // 2):
        reasons.append("script describes shots instead of explaining the topic")
    if script and not EXPLAIN.search(script) and shot_n:
        reasons.append("script does not explain the subject")
    if not CTA.search(script):
        reasons.append("missing call to action")
    m = FACT_N.search(topic or "")
    if m:
        n = int(m.group(1))
        numbered = len(re.findall(r"\b(first|second|third|1|2|3|un|deux|trois|premier|deuxieme|troisieme)\b", low))
        factish = sum(1 for s in scenes if EXPLAIN.search(str(s.get("text") or "")) or (terms and any(t in str(s.get("text") or "").lower() for t in terms)))
        if len(scenes) < n:
            reasons.append(f"need at least {n} scenes for {n} facts")
        if numbered < min(n, 3) and factish < n:
            reasons.append(f"script does not deliver {n} distinct facts")
    return (not reasons, reasons)


def fill_cards(data: dict) -> dict:
    """Ensure every scene has a short on-screen card."""
    for i, sc in enumerate(data.get("scenes") or []):
        if not isinstance(sc, dict):
            continue
        raw = sc.get("card")
        if isinstance(raw, dict):
            card = str(raw.get("title") or raw.get("text") or raw.get("headline") or "").strip()
        else:
            card = str(raw or "").strip()
        if not card or len(card) > 42:
            words = (card or str(sc.get("text") or "")).split()
            card = " ".join(words[:6])
        sc["card"] = card[:48]
        if not str(sc.get("badge") or "").strip():
            sc["badge"] = "HOOK" if i == 0 else ("CTA" if i == len(data.get("scenes") or []) - 1 else f"FACT {i}")
    return data


def repair_prompt(topic: str, language: str, reasons: list[str], previous: dict[str, Any]) -> str:
    import json

    return (
        f"The previous JSON failed the brief for this topic.\n"
        f"The last scene MUST include a spoken call to action such as: Save this and follow for more.\n"
        f"Topic: {topic}\nLanguage: {language}\n"
        f"Problems:\n- " + "\n- ".join(reasons) + "\n\n"
        f"Previous JSON:\n{json.dumps(previous, ensure_ascii=False)[:2500]}\n\n"
        "Rewrite ONE JSON object. The voice-over must EXPLAIN the topic with facts. "
        "Do not describe camera shots, actors, kitchens, or filming. "
        "Each scene teaches one idea and has a short on-screen card (max 6 words). "
        "The last scene is a call to action (follow / save / share). "
        "Keys: title, scenes[{text, search, card, asset}], description, hashtags, youtube_tags, music."
    )
