"""Contracts for the rest-period mini-game.

The game exists to hold attention during the 3-minute washout, and its logged
performance is the only evidence the participant stayed engaged. Changes to its
difficulty are invisible in the data unless something pins them.
"""

import unittest

from config import (
    FLOWER_MAX_CONCURRENT,
    FLOWER_RADIUS,
    FLOWER_SPAWN_INTERVAL_S,
    FLOWER_WILT_DURATION_S,
    FLOWER_WILT_FADE_START_FRAC,
)
from flower_game import Flower, flower_at, live_flowers, should_spawn


class TestLifetime(unittest.TestCase):
    def test_flower_survives_until_the_configured_lifetime(self):
        """Catches: a lifetime change that silently makes the rest task easier or
        harder, altering engagement between participants run before and after."""
        f = Flower(100, 100, 0.0)
        self.assertFalse(f.is_expired(FLOWER_WILT_DURATION_S - 0.01))
        self.assertTrue(f.is_expired(FLOWER_WILT_DURATION_S))

    def test_lifetime_is_measured_from_spawn_not_from_zero(self):
        """Catches: age computed against the scene clock instead of the flower's
        own spawn time, which would kill later flowers almost instantly."""
        f = Flower(100, 100, 50.0)
        self.assertFalse(f.is_expired(50.0 + FLOWER_WILT_DURATION_S - 0.01))
        self.assertTrue(f.is_expired(50.0 + FLOWER_WILT_DURATION_S))

    def test_color_holds_then_fades_toward_the_wilt_color(self):
        """Catches: loss of the fade warning, which is the only cue that a flower
        is about to disappear."""
        f = Flower(100, 100, 0.0)
        fresh = f.current_color(0.0)
        self.assertEqual(fresh, f.color)
        still_fresh = f.current_color(
            FLOWER_WILT_DURATION_S * FLOWER_WILT_FADE_START_FRAC * 0.9
        )
        self.assertEqual(still_fresh, f.color)
        fading = f.current_color(FLOWER_WILT_DURATION_S * 0.95)
        self.assertNotEqual(fading, f.color)


class TestHitDetection(unittest.TestCase):
    def test_click_at_the_center_picks_the_flower(self):
        """Catches: a broken hit test that makes the game unplayable."""
        f = Flower(200, 200, 0.0)
        self.assertIs(flower_at([f], 200, 200), f)

    def test_hit_radius_matches_the_drawn_radius(self):
        """Catches: a hit area smaller or larger than the visible flower --
        participants would click what they see and miss, or pick empty space."""
        f = Flower(200, 200, 0.0)
        self.assertIsNotNone(flower_at([f], 200 + FLOWER_RADIUS - 1, 200))
        self.assertIsNone(flower_at([f], 200 + FLOWER_RADIUS + 1, 200))

    def test_click_outside_every_flower_returns_none(self):
        """Catches: a miss being counted as a pick, inflating the engagement
        score."""
        self.assertIsNone(flower_at([Flower(10, 10, 0.0)], 900, 900))

    def test_already_picked_flowers_are_not_pickable_again(self):
        """Catches: one flower scoring repeatedly on repeated clicks."""
        f = Flower(200, 200, 0.0)
        f.picked = True
        self.assertIsNone(flower_at([f], 200, 200))

    def test_topmost_flower_wins_when_two_overlap(self):
        """Catches: the click picking the flower drawn underneath, which looks to
        the participant like the click did nothing."""
        older = Flower(200, 200, 0.0)
        newer = Flower(205, 205, 1.0)
        self.assertIs(flower_at([older, newer], 202, 202), newer)

    def test_only_one_flower_is_returned_per_click(self):
        """Catches: a single click scoring multiple overlapping flowers."""
        a, b = Flower(200, 200, 0.0), Flower(203, 203, 0.0)
        self.assertIn(flower_at([a, b], 201, 201), (a, b))


class TestLiveFlowers(unittest.TestCase):
    def test_picked_and_expired_flowers_are_excluded(self):
        """Catches: dead flowers counting toward the on-screen cap, which would
        throttle spawning until the rest period went empty."""
        alive = Flower(1, 1, 0.0)
        picked = Flower(2, 2, 0.0)
        picked.picked = True
        expired = Flower(3, 3, 0.0)
        expired.spawn_elapsed = -FLOWER_WILT_DURATION_S
        got = live_flowers([alive, picked, expired], 0.01)
        self.assertEqual(got, [alive])

    def test_expired_flower_is_dropped_once_past_its_lifetime(self):
        """Catches: wilted flowers lingering in the live set forever."""
        f = Flower(1, 1, 0.0)
        self.assertEqual(live_flowers([f], FLOWER_WILT_DURATION_S + 0.01), [])


class TestSpawnGate(unittest.TestCase):
    def test_spawn_waits_for_the_configured_interval(self):
        """Catches: an interval change altering the rest task's pace."""
        self.assertFalse(should_spawn(FLOWER_SPAWN_INTERVAL_S - 0.01, 0.0, 0))
        self.assertTrue(should_spawn(FLOWER_SPAWN_INTERVAL_S, 0.0, 0))

    def test_spawning_stops_at_the_concurrency_cap(self):
        """Catches: removal of the cap, flooding the screen and turning a gentle
        attention task into a stress task mid-study."""
        t = FLOWER_SPAWN_INTERVAL_S * 10
        self.assertTrue(should_spawn(t, 0.0, FLOWER_MAX_CONCURRENT - 1))
        self.assertFalse(should_spawn(t, 0.0, FLOWER_MAX_CONCURRENT))

    def test_interval_is_measured_from_the_last_spawn(self):
        """Catches: the gate using absolute elapsed time, which would spawn a
        flower on every frame after the first interval passed."""
        self.assertFalse(should_spawn(10.0, 10.0 - FLOWER_SPAWN_INTERVAL_S + 0.01, 0))
        self.assertTrue(should_spawn(10.0, 10.0 - FLOWER_SPAWN_INTERVAL_S, 0))


class TestFlowerIdentity(unittest.TestCase):
    def test_ids_are_unique(self):
        """Catches: id collisions making spawn/pick/wilt rows in the flower CSV
        impossible to pair up."""
        ids = [Flower(0, 0, 0.0).id for _ in range(50)]
        self.assertEqual(len(set(ids)), 50)

    def test_spawn_position_is_retained_for_later_logging(self):
        """Catches: coordinates being lost between spawn and pick, so the pick row
        records the wrong location."""
        f = Flower(123, 456, 0.0)
        self.assertEqual((f.x, f.y), (123, 456))


if __name__ == "__main__":
    unittest.main()
