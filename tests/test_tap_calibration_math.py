"""Contracts for reducing recorded taps to the pacing parameters.

These means become the breath the participant is paced to for 3 minutes per
condition. An error here is indistinguishable from a participant who simply
breathes at a different rate -- there is no downstream signal that catches it.
"""

import statistics
import unittest

from tap_calibration import summarize_taps


class TestMeans(unittest.TestCase):
    def test_mean_is_the_arithmetic_mean_of_recorded_durations(self):
        """Catches: a median, trimmed mean, or last-value-wins bug substituted for
        the mean the researcher specified."""
        inhales = [1.0, 2.0, 3.0]
        exhales = [2.0, 4.0, 6.0]
        _, _, mean_in, mean_ex, _, _, _ = summarize_taps(inhales, exhales, 3)
        self.assertAlmostEqual(mean_in, 2.0, places=9)
        self.assertAlmostEqual(mean_ex, 4.0, places=9)

    def test_inhale_and_exhale_are_not_swapped(self):
        """Catches: a transposition in the return tuple. The pacer would then
        inhale for the exhale duration -- a real risk since both are floats and
        nothing downstream type-checks them."""
        _, _, mean_in, mean_ex, _, _, _ = summarize_taps([1.0], [9.0], 1)
        self.assertAlmostEqual(mean_in, 1.0, places=9)
        self.assertAlmostEqual(mean_ex, 9.0, places=9)


class TestTruncation(unittest.TestCase):
    def test_extra_recorded_events_beyond_trial_count_are_discarded(self):
        """Catches: the final marker press being averaged in as a real breath. The
        recorder can overshoot by one event; including it would skew the mean."""
        inhales = [1.0, 1.0, 1.0, 100.0]
        exhales = [2.0, 2.0, 2.0, 100.0]
        kept_in, kept_ex, mean_in, mean_ex, _, _, _ = summarize_taps(inhales, exhales, 3)
        self.assertEqual(kept_in, [1.0, 1.0, 1.0])
        self.assertEqual(kept_ex, [2.0, 2.0, 2.0])
        self.assertAlmostEqual(mean_in, 1.0, places=9)
        self.assertAlmostEqual(mean_ex, 2.0, places=9)

    def test_returned_lists_are_what_the_results_graph_plots(self):
        """Catches: the timeline graph plotting untruncated data while the means
        use truncated data -- the researcher would see a graph that does not match
        the numbers printed under it."""
        kept_in, kept_ex, _, _, _, _, _ = summarize_taps([1.0] * 12, [2.0] * 12, 10)
        self.assertEqual(len(kept_in), 10)
        self.assertEqual(len(kept_ex), 10)

    def test_fewer_recordings_than_trial_count_are_used_as_is(self):
        """Catches: padding or truncating to a fixed length when the participant
        produced fewer usable breaths than requested."""
        kept_in, kept_ex, mean_in, _, _, _, _ = summarize_taps([2.0, 4.0], [1.0, 1.0], 10)
        self.assertEqual(len(kept_in), 2)
        self.assertEqual(len(kept_ex), 2)
        self.assertAlmostEqual(mean_in, 3.0, places=9)


class TestStandardDeviation(unittest.TestCase):
    def test_uses_population_sd_not_sample_sd(self):
        """Catches: a switch to statistics.stdev (n-1). These are all the breaths
        recorded, not a sample; the displayed SD would be inflated and a researcher
        might redo a perfectly good calibration."""
        inhales = [1.0, 2.0, 3.0]
        _, _, _, _, std_in, _, _ = summarize_taps(inhales, [1.0, 1.0, 1.0], 3)
        self.assertAlmostEqual(std_in, statistics.pstdev(inhales), places=9)
        self.assertNotAlmostEqual(std_in, statistics.stdev(inhales), places=6)

    def test_single_trial_reports_zero_sd_instead_of_raising(self):
        """Catches: statistics.pstdev on a 1-element list crashing the results
        screen after the participant already did the work."""
        _, _, _, _, std_in, std_ex, _ = summarize_taps([1.5], [2.5], 1)
        self.assertEqual(std_in, 0.0)
        self.assertEqual(std_ex, 0.0)

    def test_identical_durations_give_zero_sd(self):
        """Catches: an SD formula that returns nonzero for constant input."""
        _, _, _, _, std_in, std_ex, _ = summarize_taps([2.0] * 5, [3.0] * 5, 5)
        self.assertAlmostEqual(std_in, 0.0, places=12)
        self.assertAlmostEqual(std_ex, 0.0, places=12)


class TestDerivedBpm(unittest.TestCase):
    def test_bpm_uses_mean_inhale_plus_mean_exhale(self):
        """Catches: BPM derived from one phase only, or from the sum of all
        recorded durations instead of the means."""
        _, _, _, _, _, _, bpm = summarize_taps([1.5] * 4, [2.5] * 4, 4)
        self.assertAlmostEqual(bpm, 15.0, places=9)

    def test_tap_mode_bpm_matches_cycle_bpm_with_zero_holds(self):
        """Catches: divergence between the BPM shown on the tap results screen and
        the BPM the pacer actually runs at. Tap mode always passes holds of 0, so
        these two must agree exactly."""
        from breathing import cycle_bpm

        _, _, mean_in, mean_ex, _, _, bpm = summarize_taps(
            [1.3, 1.5, 1.4], [2.1, 2.3, 2.2], 3
        )
        self.assertAlmostEqual(bpm, cycle_bpm(mean_in, mean_ex, 0.0, 0.0), places=12)


class TestGuards(unittest.TestCase):
    def test_empty_input_raises_rather_than_dividing_by_zero(self):
        """Catches: a participant who pressed nothing producing a ZeroDivisionError
        deep in the draw loop instead of a clear failure."""
        with self.assertRaises(ValueError):
            summarize_taps([], [], 10)
        with self.assertRaises(ValueError):
            summarize_taps([1.0], [], 10)


if __name__ == "__main__":
    unittest.main()
