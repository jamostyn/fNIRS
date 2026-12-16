"""Nothing on any screen of the task overlaps, is cut off or leaves the screen,
at the smallest size (1024x600) and a large one (1920x1080; screen_frames.SIZES lists all
seven up to 4K, for pictures): every screen is drawn by its real code, with
the longest texts and busiest states a session produces, and the picture's text
is checked (tests/screen_frames.py, screen_scenes.py). A new screen goes in
screen_scenes.SCENES. Also: the shared layout helper (screen_fit.py)."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import screen_fit  # noqa: E402
from tests.screen_frames import FIT_SIZES, capture  # noqa: E402
from tests.screen_scenes import SCENES  # noqa: E402
from tests import slow  # noqa: E402


class TestEveryScreenAtEverySize(unittest.TestCase):
    @slow
    def test_no_overlap_and_nothing_cut_off(self):
        """Catches a screen whose text runs into other text, a circle or a button,
        or off the edge, at the smallest size or a large one (a fit failure shows at one of them;
        all seven sizes took 14 s of a 56 s suite)."""
        found = []
        for name, run, options in SCENES:
            for size in FIT_SIZES:
                for problem in capture(size, run, **options).problems():
                    found.append(f"{name} @ {size[0]}x{size[1]}: {problem}")
        self.assertEqual(found, [], "\n" + "\n".join(found))

    def test_the_checker_sees_a_planted_overlap(self):
        """Catches the checker above going blind: a screen with two texts drawn
        on each other must be reported."""
        def bad(screen, feed):
            font = pygame.font.SysFont(None, 44)
            for _ in range(2):
                screen.blit(font.render("Overlapping words", True, (255, 255, 255)), (50, 50))
            pygame.display.flip()
        problems = capture((800, 600), bad, until="Overlapping").problems()
        self.assertTrue(any("overlaps" in p for p in problems), problems)

    def test_the_checker_sees_text_off_the_screen(self):
        def bad(screen, feed):
            screen.blit(pygame.font.SysFont(None, 44).render("Too far right", True, (255, 255, 255)), (780, 50))
            pygame.display.flip()
        problems = capture((800, 600), bad, until="Too far").problems()
        self.assertTrue(any("off the screen" in p for p in problems), problems)


class TestScreenFit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()

    def test_a_layout_that_fits_is_kept_as_it_is(self):
        """Catches the fitting touching screens that were right: lines that clear
        the circle stay at their usual places and size."""
        scale, ys, radius = screen_fit.stack_under_circle((36, 32, 26, 26), (890, 930, 990, 1020), 1920, 1080, 300)
        self.assertEqual((scale, ys, radius), (1.0, [890, 930, 990, 1020], 300))

    def test_lines_under_a_circle_close_up_before_they_shrink(self):
        scale, ys, radius = screen_fit.stack_under_circle((36, 32, 26, 26), (710, 750, 810, 840), 1440, 900, 300)
        self.assertEqual((scale, radius), (1.0, 300))
        self.assertGreater(ys[0], 450 + 300)
        self.assertLessEqual(ys[-1] + 13, 900)

    def test_the_circle_gives_way_last_and_not_below_its_floor(self):
        scale, ys, radius = screen_fit.stack_under_circle((36, 32, 26, 26), (410, 450, 510, 540), 1024, 400, 150)
        self.assertEqual(scale, 0.85)
        self.assertGreaterEqual(radius, 160)

    def test_long_text_is_wrapped_to_the_width(self):
        lines = screen_fit.fit_block([("word " * 60, 44, (255, 255, 255))], 600, 300, 500, 20)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(s.get_width() <= 600 for s, _ in lines))

    def test_text_never_goes_under_its_floor_size(self):
        lines = screen_fit.fit_block([("Hello", 32, (255, 255, 255))] * 40, 600, 300, 100, 20, min_px=24)
        self.assertGreaterEqual(lines[0][0].get_height(), pygame.font.SysFont(None, 24).get_height())


if __name__ == "__main__":
    unittest.main()
