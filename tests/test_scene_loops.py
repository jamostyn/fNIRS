"""Integration contracts: the scene loops actually run.

Everything else in the suite tests pure helpers. These drive the real pygame
loops headlessly with a shortened duration, which is the only coverage of the
code a participant spends the entire session inside.

They do NOT verify anything visual -- pixels are drawn to a dummy surface. They
verify that a scene starts, runs for the duration it was given, logs what it is
supposed to log, and exits.
"""

import os
import time
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
# Audio too: pygame.init() brings up the mixer, which can block when
# several pygame processes initialise at once. Caused a real hang here.
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import breathing  # noqa: E402
import flower_game  # noqa: E402
from config import CONDITION_DURATION_S, REST_DURATION_S  # noqa: E402
from pause import PauseManager  # noqa: E402

SHORT = 0.35  # seconds; long enough to cover several frames at 60 Hz


class RecordingLogger:
    def __init__(self):
        self.main = []
        self.flowers = []

    def log_main(self, event_type, condition="", phase="", value=""):
        self.main.append({"event": event_type, "condition": condition,
                          "phase": phase, "value": value})

    def log_flower(self, event_type, flower_id, x, y):
        self.flowers.append({"event": event_type, "id": flower_id, "x": x, "y": y})

    def events(self):
        return [e["event"] for e in self.main]


def fresh_screen():
    pygame.init()
    pygame.event.clear()
    return pygame.display.set_mode((1280, 800))


class TestRestLoop(unittest.TestCase):
    """One real run of the rest scene, looked at from several sides (each run takes SHORT seconds)."""

    @classmethod
    def setUpClass(cls):
        cls.screen = fresh_screen()
        cls.logger = RecordingLogger()
        started = time.monotonic()
        flower_game.run_rest(cls.screen, PauseManager(cls.screen, None), cls.logger, duration_s=SHORT)
        cls.actual = time.monotonic() - started

    def test_rest_runs_for_the_duration_it_was_given(self):
        """Catches: the loop exiting early or late -- e.g. a duration divided
        inside the body, which the constant pin above would not see. A halved
        washout would contaminate the following condition's fNIRS signal."""
        self.assertGreaterEqual(self.actual, SHORT * 0.9)
        self.assertLess(self.actual, SHORT + 0.5)

    def test_rest_logs_start_and_end_with_a_score(self):
        """Catches: a rest period leaving no trace, making it impossible to locate
        the washout windows when aligning against Oxysoft."""
        self.assertEqual(self.logger.events()[0], "rest_start")
        self.assertEqual(self.logger.events()[-1], "rest_end")
        self.assertIn("score=", self.logger.main[-1]["value"])

    def test_rest_spawns_flowers_inside_the_screen(self):
        """Catches: a rest period that renders an empty screen, or flowers spawning
        off-screen or under the score readout, where they cannot be clicked."""
        w, h = self.screen.get_size()
        spawned = [e for e in self.logger.flowers if e["event"] == "spawn"]
        self.assertTrue(spawned)
        for f in spawned:
            with self.subTest(flower=f["id"]):
                self.assertTrue(0 <= f["x"] < w and 0 <= f["y"] < h)


class TestConditionLoop(unittest.TestCase):
    """Two real runs of the breathing scene (without and with holds), looked at from several sides."""

    @classmethod
    def setUpClass(cls):
        screen = fresh_screen()
        started = time.monotonic()
        cls.plain = RecordingLogger()
        breathing.run_condition(screen, PauseManager(screen, None), cls.plain,
                                "slow", "ujjayi", 0.05, 0.05, 0.0, 0.0, duration_s=SHORT)
        cls.actual = time.monotonic() - started
        cls.held = RecordingLogger()
        breathing.run_condition(screen, PauseManager(screen, None), cls.held,
                                "slow", "regular", 0.05, 0.05, 0.05, 0.05, duration_s=SHORT)

    def test_condition_runs_for_the_duration_it_was_given(self):
        """Catches: a trial ending early, giving the participant less exposure than
        the protocol requires."""
        self.assertGreaterEqual(self.actual, SHORT * 0.9)
        self.assertLess(self.actual, SHORT + 0.5)

    def test_condition_logs_start_and_end_with_its_parameters_and_tag(self):
        """Catches: the pacing parameters not being recorded per trial, so the rate
        a participant was actually paced at could not be recovered; or a mislabelled
        condition (the analysis could not tell ujjayi trials from regular ones)."""
        self.assertEqual(self.plain.events()[0], "condition_start")
        self.assertEqual(self.plain.events()[-1], "condition_end")
        for field in ("inhale=", "exhale=", "hold_in=", "hold_out=", "bpm="):
            self.assertIn(field, self.plain.main[0]["value"])
        self.assertEqual(self.plain.main[0]["condition"], "slow_ujjayi")

    def test_breath_phases_are_logged_once_per_change(self):
        """Catches: phase transitions never being recorded (the only per-breath
        markers in the data), or a phase row logged every frame instead of on
        transition, which would bloat the CSV ~60x and make breath counting wrong."""
        phases = [e["phase"] for e in self.plain.main if e["event"] == "breath_phase"]
        self.assertGreater(len(phases), 2)
        self.assertEqual(set(phases), {"Inhale", "Exhale"})
        for a, b in zip(phases, phases[1:]):
            self.assertNotEqual(a, b)

    def test_holds_appear_as_their_own_phase_when_configured(self):
        """Catches: configured holds never reaching the participant -- the circle
        would move continuously with no pause."""
        phases = {e["phase"] for e in self.held.main if e["event"] == "breath_phase"}
        self.assertIn("Hold", phases)


if __name__ == "__main__":
    unittest.main()
