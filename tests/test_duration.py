"""Duration fit: 25 s request must plan a 25±3 s timeline, else fail closed."""
import pytest

from app import duration


def test_nineteen_seconds_pads_to_twenty_five():
    spoken = [3.8, 4.1, 3.9, 3.7, 3.6]  # 19.1 s like the 01/01 honey short
    holds = duration.plan_holds(spoken, 25)
    total = sum(spoken) + sum(holds)
    assert abs(total - 25) < 0.05
    assert all(h >= 0 for h in holds)
    duration.assert_close(total, 25)


def test_already_close_needs_little_padding():
    spoken = [5.0, 5.0, 5.0, 5.0, 4.2]
    holds = duration.plan_holds(spoken, 25)
    assert abs(sum(spoken) + sum(holds) - 25) < 0.05


def test_too_short_fails_closed():
    with pytest.raises(duration.DurationError, match="too short"):
        duration.plan_holds([2.0, 2.0, 2.0], 25)


def test_too_long_fails_closed():
    with pytest.raises(duration.DurationError, match="longer"):
        duration.plan_holds([8.0, 8.0, 8.0, 8.0], 25)


def test_assert_close_rejects_gap():
    with pytest.raises(duration.DurationError, match="MP4"):
        duration.assert_close(19.17, 25)


def test_fit_voice_rate_slows_short_speech():
    rate = duration.fit_voice_rate(19.1, 25, 1.0)
    assert 0.82 <= rate < 1.0


def test_script_word_floor_for_25s():
    assert duration.script_word_floor(25) == 50
