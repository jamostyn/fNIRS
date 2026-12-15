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


class TestDefaultDurations(unittest.TestCase):
    def test_rest_defaults_to_the_protocol_duration(self):
        """Catches: run_rest being wired to the wrong constant, or its duration
        being scaled inside the loop. The default is what a real session uses --
        the injectable parameter exists only for these tests."""
        import inspect
        default = inspect.signature(flower_game.run_rest).parameters["duration_s"].default
        self.assertEqual(default, REST_DURATION_S)
        self.assertEqual(default, 180)

    def test_condition_defaults_to_the_protocol_duration(self):
        """Catches: the same fault in the breathing pacer."""
        import inspect
        default = inspect.signature(breathing.run_condition).parameters["duration_s"].default
        self.assertEqual(default, CONDITION_DURATION_S)
        self.assertEqual(default, 180)


class TestRestLoop(unittest.TestCase):
    def test_rest_runs_for_the_duration_it_was_given(self):
        """Catches: the loop exiting early or late -- e.g. a duration divided
        inside the body, which the constant pin above would not see. A halved
        washout would contaminate the following condition's fNIRS signal."""
        screen = fresh_screen()
        logger = RecordingLogger()
        started = time.monotonic()
        flower_game.run_rest(screen, PauseManager(screen, None), logger, duration_s=SHORT)
        actual = time.monotonic() - started
        self.assertGreaterEqual(actual, SHORT * 0.9)
        self.assertLess(actual, SHORT + 0.5)

    def test_rest_logs_start_and_end_with_a_score(self):
        """Catches: a rest period leaving no trace, making it impossible to locate
        the washout windows when aligning against Oxysoft."""
        screen = fresh_screen()
        logger = RecordingLogger()
        flower_game.run_rest(screen, PauseManager(screen, None), logger, duration_s=SHORT)
        self.assertEqual(logger.events()[0], "rest_start")
        self.assertEqual(logger.events()[-1], "rest_end")
        self.assertIn("score=", logger.main[-1]["value"])

    def test_rest_spawns_flowers_and_logs_them(self):
        """Catches: a rest period that renders an empty screen, leaving the
        participant with nothing to do for three minutes."""
        screen = fresh_screen()
        logger = RecordingLogger()
        flower_game.run_rest(screen, PauseManager(screen, None), logger, duration_s=SHORT)
        self.assertTrue(any(f["event"] == "spawn" for f in logger.flowers))

    def test_spawned_flowers_land_inside_the_screen(self):
        """Catches: flowers spawning off-screen or under the score readout, where
        they cannot be clicked."""
        screen = fresh_screen()
        w, h = screen.get_size()
        logger = RecordingLogger()
        flower_game.run_rest(screen, PauseManager(screen, None), logger, duration_s=SHORT)
        for f in (e for e in logger.flowers if e["event"] == "spawn"):
            with self.subTest(flower=f["id"]):
                self.assertGreaterEqual(f["x"], 0)
                self.assertLess(f["x"], w)
                self.assertGreaterEqual(f["y"], 0)
                self.assertLess(f["y"], h)


class TestConditionLoop(unittest.TestCase):
    def run_short_condition(self, technique="ujjayi", inhale=0.05, exhale=0.05):
        screen = fresh_screen()
        logger = RecordingLogger()
        breathing.run_condition(
            screen, PauseManager(screen, None), logger,
            "slow", technique, inhale, exhale, 0.0, 0.0, duration_s=SHORT,
        )
        return logger

    def test_condition_runs_for_the_duration_it_was_given(self):
        """Catches: a trial ending early, giving the participant less exposure than
        the protocol requires."""
        screen = fresh_screen()
        logger = RecordingLogger()
        started = time.monotonic()
        breathing.run_condition(
            screen, PauseManager(screen, None), logger,
            "normal", "regular", 0.05, 0.05, 0.0, 0.0, duration_s=SHORT,
        )
        actual = time.monotonic() - started
        self.assertGreaterEqual(actual, SHORT * 0.9)
        self.assertLess(actual, SHORT + 0.5)

    def test_condition_logs_start_and_end_with_its_parameters(self):
        """Catches: the pacing parameters not being recorded per trial, so the rate
        a participant was actually paced at could not be recovered."""
        logger = self.run_short_condition()
        self.assertEqual(logger.events()[0], "condition_start")
        self.assertEqual(logger.events()[-1], "condition_end")
        for field in ("inhale=", "exhale=", "hold_in=", "hold_out=", "bpm="):
            self.assertIn(field, logger.main[0]["value"])

    def test_condition_tag_combines_speed_and_technique(self):
        """Catches: a mislabelled condition making trials unidentifiable in the
        CSV -- the analysis could not tell ujjayi trials from regular ones."""
        logger = self.run_short_condition(technique="ujjayi")
        self.assertEqual(logger.main[0]["condition"], "slow_ujjayi")

    def test_breath_phases_are_logged_as_they_change(self):
        """Catches: phase transitions never being recorded, which are the only
        per-breath markers in the data."""
        logger = self.run_short_condition(inhale=0.05, exhale=0.05)
        phases = [e["phase"] for e in logger.main if e["event"] == "breath_phase"]
        self.assertGreater(len(phases), 2)
        self.assertEqual(set(phases), {"Inhale", "Exhale"})

    def test_no_duplicate_consecutive_phase_rows(self):
        """Catches: a phase row logged every frame instead of on transition, which
        would bloat the CSV by ~60x and make breath counting wrong."""
        logger = self.run_short_condition(inhale=0.1, exhale=0.1)
        phases = [e["phase"] for e in logger.main if e["event"] == "breath_phase"]
        for a, b in zip(phases, phases[1:]):
            self.assertNotEqual(a, b)

    def test_holds_appear_as_their_own_phase_when_configured(self):
        """Catches: configured holds never reaching the participant -- the circle
        would move continuously with no pause."""
        screen = fresh_screen()
        logger = RecordingLogger()
        breathing.run_condition(
            screen, PauseManager(screen, None), logger,
            "slow", "regular", 0.05, 0.05, 0.05, 0.05, duration_s=SHORT,
        )
        phases = {e["phase"] for e in logger.main if e["event"] == "breath_phase"}
        self.assertIn("Hold", phases)


if __name__ == "__main__":
    unittest.main()
