"""Fit a Quick short to the length asked in the UI.

The MP4 must land within ±3 s of the request. ACS first slows or speeds the
voice a little, then holds each fact card through a short pause. If the gap
is still too large, rendering stops and no ready MP4 is kept.
"""
from __future__ import annotations

TOLERANCE = 3.0
MIN_SPEECH_RATIO = 0.68
MAX_HOLD_PER_SCENE = 1.6
RATE_MIN = 0.82
RATE_MAX = 1.18


class DurationError(ValueError):
    """The finished short is too far from the requested length."""


def script_word_floor(duration: int) -> int:
    """Minimum spoken words for a short of `duration` seconds."""
    return max(24, int(duration * 2.0))


def fit_voice_rate(speech: float, target: float, current: float = 1.0) -> float:
    """Nudge the TTS rate so speech sits near the requested length."""
    if speech <= 0.2 or target <= 0.2:
        return max(RATE_MIN, min(RATE_MAX, float(current or 1.0)))
    # Leave a little room for card holds instead of racing the voice.
    desired = max(target - 1.2, target * 0.92)
    ratio = speech / desired
    nxt = float(current or 1.0) * ratio
    return round(max(RATE_MIN, min(RATE_MAX, nxt)), 3)


def plan_holds(spoken: list[float], target: float, bumpers: float = 0.0) -> list[float]:
    """Seconds to hold each scene after its voice line."""
    n = len(spoken)
    if n == 0:
        raise DurationError("no scenes to time")
    speech = sum(float(x) for x in spoken) + float(bumpers or 0.0)
    if speech > target + TOLERANCE:
        raise DurationError(
            f"voice is {speech:.1f}s, longer than the requested {target:.0f}s ±{TOLERANCE:.0f}s"
        )
    if sum(float(x) for x in spoken) < target * MIN_SPEECH_RATIO:
        raise DurationError(
            f"voice is {sum(spoken):.1f}s, too short for {target:.0f}s even with card pauses"
        )
    extra = max(0.0, float(target) - speech)
    cap = MAX_HOLD_PER_SCENE * n
    if extra > cap + 0.05:
        raise DurationError(
            f"need {extra:.1f}s of pauses to reach {target:.0f}s, more than {cap:.1f}s allowed"
        )
    if extra <= 0.04:
        return [0.0] * n
    hold = extra / n
    holds = [hold] * n
    # Keep the last card on screen a touch longer so the CTA can land.
    if n > 1 and hold > 0.2:
        holds[-1] = min(MAX_HOLD_PER_SCENE, hold + 0.12)
        overflow = sum(holds) - extra
        if overflow > 0:
            holds[0] = max(0.0, holds[0] - overflow)
    return [round(h, 3) for h in holds]


def assert_close(actual: float, target: float, tol: float = TOLERANCE) -> None:
    if abs(float(actual) - float(target)) > float(tol):
        raise DurationError(
            f"MP4 is {actual:.2f}s, requested {target:.0f}s (allowed ±{tol:.0f}s)"
        )
