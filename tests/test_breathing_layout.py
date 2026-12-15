"""Where the breathing scene's parts go: the circle never touches the label or
the countdown, and screens where the full circle fitted before 2026-12-14 show
exactly what they showed then."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import breathing  # noqa: E402
import config  # noqa: E402


class TestBreathingLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()

    def rects(self, label_y, timer_y, radius, h):
        """(label, circle, countdown) as top and bottom rows, from rendered text."""
        label = pygame.font.SysFont(None, config.CONDITION_LABEL_FONT_SIZE).render(
            "Ujjayi Breathing", True, (0, 0, 0)).get_rect(center=(640, label_y))
        timer = pygame.font.SysFont(None, config.TIMER_FONT_SIZE).render(
            "03:00", True, (0, 0, 0)).get_rect(center=(640, timer_y))
        return label, (h // 2 - radius, h // 2 + radius), timer

    def test_nothing_changes_where_the_full_circle_fitted(self):
        """Catches the fix for short screens moving or resizing anything on the
        screens used until now: pilots and study would show different stimuli.
        The numbers are the ones drawn before the change."""
        for h in (840, 900, 982, 1080, 1440):
            self.assertEqual(breathing.scene_layout(h), (100, h - 80, 300), h)

    def test_the_limit_is_the_lowest_height_where_it_fitted(self):
        """Catches BREATHING_FULL_HEIGHT drifting from the label and circle sizes:
        too low and they overlap again, too high and a screen that was fine changes."""
        for h, fits in ((config.BREATHING_FULL_HEIGHT, True), (config.BREATHING_FULL_HEIGHT - 2, False)):
            label, circle, timer = self.rects(100, h - 80, 300, h)
            self.assertEqual(label.bottom <= circle[0] and circle[1] <= timer.top, fits, h)

    def test_circle_is_clear_of_label_and_countdown_on_short_screens(self):
        for h in range(560, 840, 7):
            spots = breathing.scene_layout(h)
            label, circle, timer = self.rects(*spots, h)
            self.assertGreaterEqual(circle[0] - label.bottom, config.CIRCLE_CLEARANCE - 1, h)
            self.assertGreaterEqual(timer.top - circle[1], config.CIRCLE_CLEARANCE - 1, h)
            self.assertGreaterEqual(label.top, 0, h)
            self.assertLessEqual(timer.bottom, h)
            self.assertGreater(spots.max_radius, 2 * config.CIRCLE_MIN_RADIUS, h)

    def test_the_scene_is_drawn_at_the_size_worked_out(self):
        """Catches the drawing ignoring the layout: full inhale on a 720 px screen."""
        screen = pygame.Surface((1280, 720))
        color = (255, 180, 120)
        breathing.draw_breathing_scene(screen, "Ujjayi Breathing", "Inhale", 1.0, (1, 2, 3), color, 5, 180)
        column = [y for y in range(720) if screen.get_at((800, y))[:3] == color]
        r = breathing.scene_layout(720).max_radius
        self.assertAlmostEqual(column[-1] - column[0], 2 * (r ** 2 - 160 ** 2) ** 0.5, delta=3)  # rounding at both edges


if __name__ == "__main__":
    unittest.main()
