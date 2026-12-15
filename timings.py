"""Breath timings: the one home for their limits, validation and rate formula.

Standard library only, on purpose. Both halves of the project need these
facts -- the pygame experiment (pacing, calibration) and the Tk start menu
(the quick-test form) -- and the layer rule forbids the menu importing pygame.
config.py re-exports the limits so they still appear in every session's CSV
header.
"""

import math
from typing import NamedTuple

# Floor on inhale/exhale. Prevents a division by zero in the pacer; there is
# deliberately no ceiling (see docs/parameters.md).
PHASE_MIN_S = 0.1

# Holds may be zero (the phase is then skipped entirely) up to this long.
HOLD_MIN_S = 0.0
HOLD_MAX_S = 10.0

SPEEDS = ("normal", "slow")  # canonical order: normal is always calibrated first


class Timings(NamedTuple):
    """One speed's breath. A tuple, so it unpacks positionally exactly like the
    plain (inhale, exhale, hold_in, hold_out) tuples the pacer has always used."""
    inhale_s: float
    exhale_s: float
    hold_in_s: float
    hold_out_s: float


# Starting timings for manual calibration and the quick-test form, per speed.
# 1.5 + 2.5 s = 15 bpm and 3.5 + 5.5 s = 6.7 bpm before holds: inside the
# suggested normal (12-20) and slow (5-8) ranges. config.py re-exports these as
# INHALE_DEFAULT_NORMAL_S etc.
DEFAULTS = {
    "normal": Timings(1.5, 2.5, 0.25, 0.25),
    "slow": Timings(3.5, 5.5, 0.25, 0.25),
}


class InvalidTimings(ValueError):
    """A set of timings that the pacer must not be given."""


def cycle_bpm(inhale_s, exhale_s, hold_in_s, hold_out_s):
    """Breaths per minute for one full cycle, with the same floors the pacer applies."""
    cycle_s = (max(PHASE_MIN_S, inhale_s) + max(PHASE_MIN_S, exhale_s)
               + max(0.0, hold_in_s) + max(0.0, hold_out_s))
    return 60.0 / cycle_s


def validate(values):
    """Return Timings for four numbers, or raise InvalidTimings saying which is wrong."""
    try:
        values = [float(v) for v in values]
    except (TypeError, ValueError):
        raise InvalidTimings("Timings must be four numbers (seconds).") from None
    if len(values) != 4:
        raise InvalidTimings("Timings need exactly four values: inhale, exhale, hold in, hold out.")
    labels = ("Inhale", "Exhale", "Hold after inhale", "Hold after exhale")
    for label, v in zip(labels, values):
        if not math.isfinite(v):
            raise InvalidTimings(f"{label} is not a number.")
    inhale, exhale, hold_in, hold_out = values
    for label, v in (("Inhale", inhale), ("Exhale", exhale)):
        if v < PHASE_MIN_S:
            raise InvalidTimings(f"{label} must be at least {PHASE_MIN_S:g} s (got {v:g}).")
    for label, v in (("Hold after inhale", hold_in), ("Hold after exhale", hold_out)):
        if not HOLD_MIN_S <= v <= HOLD_MAX_S:
            raise InvalidTimings(
                f"{label} must be between {HOLD_MIN_S:g} and {HOLD_MAX_S:g} s (got {v:g})."
            )
    return Timings(inhale, exhale, hold_in, hold_out)


def describe(timings):
    """Short human-readable summary, as used in log rows."""
    t = Timings(*timings)
    return (f"inhale={t.inhale_s:.2f},exhale={t.exhale_s:.2f},"
            f"hold_in={t.hold_in_s:.2f},hold_out={t.hold_out_s:.2f}")


# --- Quick tests (start menu) ---------------------------------------------

TECHNIQUES = ("regular", "ujjayi")

# Quick tests are for checking pacing and cues, so they can be short. The cap
# equals the protocol's condition length (config.CONDITION_DURATION_S; a test
# checks they agree): a quick test never runs longer than a real condition.
QUICK_TEST_MIN_S = 5.0
QUICK_TEST_MAX_S = 180.0
QUICK_TEST_DEFAULT_S = 60.0


def validate_quick_test(settings):
    """Normalised quick-test settings, or InvalidTimings saying what is wrong.

    settings: {"speed", "technique", "timings": [4 numbers], "duration_s", "voice"}.
    Checked in the Tk form before launching and again by quick_test.py on
    load, so a hand-written settings file is held to the same rules.
    """
    if not isinstance(settings, dict):
        raise InvalidTimings("Quick-test settings must be a mapping.")
    speed, technique = settings.get("speed"), settings.get("technique")
    if speed not in SPEEDS:
        raise InvalidTimings(f"Speed must be one of {', '.join(SPEEDS)}.")
    if technique not in TECHNIQUES:
        raise InvalidTimings(f"Technique must be one of {', '.join(TECHNIQUES)}.")
    try:
        duration = float(settings.get("duration_s"))
    except (TypeError, ValueError):
        raise InvalidTimings("Duration must be a number of seconds.") from None
    if not (math.isfinite(duration) and QUICK_TEST_MIN_S <= duration <= QUICK_TEST_MAX_S):
        raise InvalidTimings(
            f"Duration must be between {QUICK_TEST_MIN_S:g} and {QUICK_TEST_MAX_S:g} s."
        )
    voice = settings.get("voice", False)
    if not isinstance(voice, bool):
        raise InvalidTimings("Voice must be on or off.")
    return {
        "speed": speed,
        "technique": technique,
        "timings": validate(settings.get("timings") or []),
        "duration_s": duration,
        "voice": voice,
    }
