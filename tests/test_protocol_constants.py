"""Pins on the values that define the protocol and the participant's cues.

These are not testing logic -- they are making a protocol change impossible to
do by accident. A study whose trial length or technique cue changed silently
partway through is not analysable, and nothing else in the suite would notice.

If a value here is changed deliberately, update the test in the same commit.
That is the point: the change becomes a decision with a paper trail.
"""

import unittest

import config
from breathing import condition_visuals, radius_for_fraction


class TestTrialDurations(unittest.TestCase):
    def test_condition_is_three_minutes(self):
        """Catches: a shortened breathing trial. 180 s per condition is the
        protocol the researcher specified."""
        self.assertEqual(config.CONDITION_DURATION_S, 180)

    def test_rest_is_three_minutes(self):
        """Catches: a shortened washout between conditions, which would let the
        haemodynamic response from one condition bleed into the next."""
        self.assertEqual(config.REST_DURATION_S, 180)


class TestParticipantCues(unittest.TestCase):
    def test_ujjayi_shows_the_ujjayi_label(self):
        """Catches: the participant being told to use the wrong technique -- the
        single most damaging silent failure in this software, since the data
        would look completely normal."""
        label, _ = condition_visuals("ujjayi")
        self.assertEqual(label, "Ujjayi Breathing")

    def test_regular_shows_the_normal_label(self):
        """Catches: the same failure in the other direction."""
        label, _ = condition_visuals("regular")
        self.assertEqual(label, "Normal Breathing")

    def test_each_technique_gets_its_own_color(self):
        """Catches: both conditions rendering identically, removing the visual cue
        that distinguishes them."""
        _, ujjayi_color = condition_visuals("ujjayi")
        _, regular_color = condition_visuals("regular")
        self.assertNotEqual(ujjayi_color, regular_color)
        self.assertEqual(ujjayi_color, config.CIRCLE_COLOR_UJJAYI)
        self.assertEqual(regular_color, config.CIRCLE_COLOR_NORMAL)

    def test_unknown_technique_falls_back_to_regular(self):
        """Catches: a typo in a technique string rendering a blank or crashing
        mid-condition."""
        label, color = condition_visuals("nonsense")
        self.assertEqual(label, "Normal Breathing")
        self.assertEqual(color, config.CIRCLE_COLOR_NORMAL)


class TestCircleMapping(unittest.TestCase):
    def test_full_inhale_is_the_largest_circle(self):
        """Catches: an inverted radius mapping, which would shrink the circle on
        the inhale and pace every participant backwards."""
        self.assertEqual(radius_for_fraction(1.0), config.CIRCLE_MAX_RADIUS)
        self.assertEqual(radius_for_fraction(0.0), config.CIRCLE_MIN_RADIUS)

    def test_radius_increases_monotonically_with_the_fraction(self):
        """Catches: a non-monotonic mapping causing the circle to stutter or
        reverse mid-breath."""
        radii = [radius_for_fraction(i / 20) for i in range(21)]
        self.assertEqual(radii, sorted(radii))

    def test_midpoint_is_halfway_between_the_extremes(self):
        """Catches: a non-linear mapping, which would make the circle's motion
        stop matching the breath's constant pace."""
        expected = (config.CIRCLE_MIN_RADIUS + config.CIRCLE_MAX_RADIUS) // 2
        self.assertAlmostEqual(radius_for_fraction(0.5), expected, delta=1)

    def test_out_of_range_fractions_are_clamped(self):
        """Catches: a negative radius from float drift crashing pygame.draw."""
        self.assertEqual(radius_for_fraction(-0.5), config.CIRCLE_MIN_RADIUS)
        self.assertEqual(radius_for_fraction(1.5), config.CIRCLE_MAX_RADIUS)


class TestMenuOptions(unittest.TestCase):
    def test_both_calibration_modes_remain_selectable(self):
        """Catches: a mode being dropped from the menu, making it unreachable
        without editing source."""
        values = [v for _, v in config.CALIBRATION_TYPE_OPTIONS]
        self.assertIn("tap", values)
        self.assertIn("manual", values)

    def test_default_trial_count_is_ten(self):
        """Catches: a change to how many breaths tap calibration records by
        default, which changes the precision of every calibration."""
        self.assertEqual(
            config.TRIAL_COUNT_OPTIONS[config.DEFAULT_TRIAL_COUNT_INDEX], 10
        )

    def test_default_trial_count_index_is_in_range(self):
        """Catches: an IndexError crashing the setup menu at launch."""
        self.assertLess(config.DEFAULT_TRIAL_COUNT_INDEX, len(config.TRIAL_COUNT_OPTIONS))


class TestKeyBindings(unittest.TestCase):
    def test_shared_keys_are_the_expected_pairs_only(self):
        """Catches: a new binding colliding with an existing one. Space is shared
        by KEY_TAP/KEY_START and Enter by KEY_ACCEPT/KEY_CONFIRM, which is safe
        because no screen listens for both members of a pair. Any OTHER collision
        is a bug."""
        keys = {
            name: getattr(config, name)
            for name in dir(config)
            if name.startswith("KEY_")
        }
        by_code = {}
        for name, code in keys.items():
            by_code.setdefault(code, []).append(name)
        collisions = {
            code: sorted(names) for code, names in by_code.items() if len(names) > 1
        }
        self.assertEqual(
            sorted(collisions.values()),
            [["KEY_ACCEPT", "KEY_CONFIRM"], ["KEY_START", "KEY_TAP"]],
        )

    def test_quit_and_pause_are_distinct(self):
        """Catches: pause and quit bound to the same key, so a pause would end
        the session and lose the participant's run."""
        self.assertNotEqual(config.KEY_PAUSE, config.KEY_QUIT)


class TestSuggestedRanges(unittest.TestCase):
    def test_slow_range_is_below_normal_range(self):
        """Catches: the two guidance bands being swapped, steering researchers to
        calibrate slow breathing at the normal rate."""
        self.assertLess(config.SLOW_BPM_RANGE[1], config.NORMAL_BPM_RANGE[0])

    def test_default_durations_land_inside_their_suggested_bands(self):
        """Catches: manual calibration opening on a red out-of-range value, which
        would train researchers to ignore the warning."""
        from breathing import cycle_bpm

        normal = cycle_bpm(
            config.INHALE_DEFAULT_NORMAL_S, config.EXHALE_DEFAULT_NORMAL_S,
            config.HOLD_IN_DEFAULT_S, config.HOLD_OUT_DEFAULT_S,
        )
        slow = cycle_bpm(
            config.INHALE_DEFAULT_SLOW_S, config.EXHALE_DEFAULT_SLOW_S,
            config.HOLD_IN_DEFAULT_S, config.HOLD_OUT_DEFAULT_S,
        )
        self.assertGreaterEqual(normal, config.NORMAL_BPM_RANGE[0])
        self.assertLessEqual(normal, config.NORMAL_BPM_RANGE[1])
        self.assertGreaterEqual(slow, config.SLOW_BPM_RANGE[0])
        self.assertLessEqual(slow, config.SLOW_BPM_RANGE[1])


if __name__ == "__main__":
    unittest.main()
