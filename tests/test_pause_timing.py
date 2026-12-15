"""Contracts for pause-aware elapsed time.

Every timed scene (calibration, condition, rest) measures its own progress with
scene_elapsed. If pause time leaks into it, a paused trial ends early and the
participant gets less than the 3 minutes the protocol requires -- and the CSV
timestamps would still span the full wall-clock interval, hiding the shortfall.
"""

import os
import time
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
# Audio too: pygame.init() brings up the mixer, which can block when
# several pygame processes initialise at once. Caused a real hang here.
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from pause import PauseManager, scene_elapsed  # noqa: E402


def make_manager():
    pygame.init()
    screen = pygame.display.set_mode((320, 240))
    return PauseManager(screen, logger=None)


class TestPauseAccounting(unittest.TestCase):
    def setUp(self):
        self.pm = make_manager()

    def test_starts_unpaused_with_no_accumulated_time(self):
        """Catches: a manager that begins life mid-pause, which would make the
        first scene's elapsed time run backwards."""
        self.assertFalse(self.pm.is_paused)
        self.assertEqual(self.pm.paused_total, 0.0)

    def test_toggle_flips_state(self):
        """Catches: a toggle that only ever pauses, trapping the session behind an
        overlay that cannot be dismissed."""
        self.pm.toggle()
        self.assertTrue(self.pm.is_paused)
        self.pm.toggle()
        self.assertFalse(self.pm.is_paused)

    def test_paused_total_accumulates_across_multiple_pauses(self):
        """Catches: paused_total being overwritten instead of summed, so only the
        most recent pause is excluded and every earlier one silently eats trial
        time."""
        for _ in range(3):
            self.pm.toggle()
            time.sleep(0.02)
            self.pm.toggle()
        self.assertGreaterEqual(self.pm.paused_total, 0.05)

    def test_paused_total_does_not_grow_while_running(self):
        """Catches: pause time accruing during normal play, which would stretch
        every trial past its intended duration."""
        before = self.pm.paused_total
        time.sleep(0.05)
        self.assertEqual(self.pm.paused_total, before)


class TestSceneElapsed(unittest.TestCase):
    def setUp(self):
        self.pm = make_manager()

    def test_pause_time_is_excluded_from_scene_elapsed(self):
        """Catches: the core bug this helper exists to prevent -- a 3-minute trial
        ending 30 seconds early because the researcher paused for 30 seconds."""
        start = time.monotonic()
        offset = self.pm.paused_total
        self.pm.toggle()
        time.sleep(0.10)
        self.pm.toggle()
        elapsed = scene_elapsed(start, offset, self.pm)
        self.assertLess(elapsed, 0.05)

    def test_unpaused_elapsed_tracks_wall_clock(self):
        """Catches: an inverted sign that makes elapsed time run backwards or stall
        when nobody has paused."""
        start = time.monotonic()
        offset = self.pm.paused_total
        time.sleep(0.05)
        elapsed = scene_elapsed(start, offset, self.pm)
        self.assertGreaterEqual(elapsed, 0.04)
        self.assertLess(elapsed, 0.20)

    def test_a_later_scene_ignores_pauses_from_earlier_scenes(self):
        """Catches: the offset snapshot being dropped, so a pause during
        calibration would subtract itself again from the first condition -- making
        that condition run long by the earlier pause's duration."""
        self.pm.toggle()
        time.sleep(0.10)
        self.pm.toggle()

        scene_start = time.monotonic()
        scene_offset = self.pm.paused_total  # snapshot AFTER the earlier pause
        time.sleep(0.05)
        elapsed = scene_elapsed(scene_start, scene_offset, self.pm)
        self.assertGreaterEqual(elapsed, 0.04)
        self.assertLess(elapsed, 0.20)

    def test_elapsed_is_never_negative_after_a_pause(self):
        """Catches: a scene that would compute negative elapsed time and render a
        phase fraction outside [0, 1], drawing a circle with negative radius."""
        scene_start = time.monotonic()
        scene_offset = self.pm.paused_total
        self.pm.toggle()
        time.sleep(0.05)
        self.pm.toggle()
        self.assertGreaterEqual(scene_elapsed(scene_start, scene_offset, self.pm), -1e-6)


if __name__ == "__main__":
    unittest.main()
