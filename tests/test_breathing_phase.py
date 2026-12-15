"""Contracts for the breathing pacer's timing math.

compute_phase drives what the participant actually breathes to. If it drifts
from the calibrated durations, the experiment silently paces people at a rate
nobody chose, and the CSV would still record the intended values -- the error
would be invisible in the data.
"""

import unittest

from breathing import compute_phase, cycle_bpm
from config import PHASE_MIN_S

EPS = 1e-6


class TestPhaseBoundaries(unittest.TestCase):
    def test_inhale_lasts_exactly_the_calibrated_duration(self):
        """Catches: an off-by-one-phase bug or a <= / < flip that makes the inhale
        longer or shorter than what calibration measured."""
        inhale, exhale = 1.4, 2.2
        self.assertEqual(compute_phase(0.0, inhale, exhale, 0, 0)[0], "Inhale")
        self.assertEqual(compute_phase(inhale - EPS, inhale, exhale, 0, 0)[0], "Inhale")
        self.assertEqual(compute_phase(inhale, inhale, exhale, 0, 0)[0], "Exhale")

    def test_cycle_wraps_back_to_inhale(self):
        """Catches: a modulo error that stalls the pacer at the end of a cycle or
        skips the start of the next inhale."""
        inhale, exhale = 1.4, 2.2
        cycle = inhale + exhale
        self.assertEqual(compute_phase(cycle - EPS, inhale, exhale, 0, 0)[0], "Exhale")
        phase, frac = compute_phase(cycle, inhale, exhale, 0, 0)
        self.assertEqual(phase, "Inhale")
        self.assertAlmostEqual(frac, 0.0, places=9)

    def test_radius_sweeps_full_range_within_each_phase(self):
        """Catches: an inverted or clamped radius fraction, which would make the
        circle shrink while the label says Inhale -- the participant would follow
        the circle, not the text."""
        inhale, exhale = 2.0, 4.0
        self.assertAlmostEqual(compute_phase(0.0, inhale, exhale, 0, 0)[1], 0.0, places=9)
        self.assertAlmostEqual(compute_phase(1.0, inhale, exhale, 0, 0)[1], 0.5, places=9)
        self.assertAlmostEqual(compute_phase(2.0, inhale, exhale, 0, 0)[1], 1.0, places=9)
        self.assertAlmostEqual(compute_phase(4.0, inhale, exhale, 0, 0)[1], 0.5, places=9)

    def test_phase_sequence_over_a_full_cycle_is_in_out_only_when_no_holds(self):
        """Catches: a spurious Hold phase appearing when both holds are zero, which
        would add an unrequested pause to every breath."""
        inhale, exhale = 1.5, 2.5
        seen = []
        t = 0.0
        while t < inhale + exhale:
            phase = compute_phase(t, inhale, exhale, 0.0, 0.0)[0]
            if not seen or seen[-1] != phase:
                seen.append(phase)
            t += 0.01
        self.assertEqual(seen, ["Inhale", "Exhale"])


class TestHolds(unittest.TestCase):
    def test_holds_extend_the_cycle_without_shrinking_inhale_or_exhale(self):
        """Catches: the original (pre-fix) design where holds were carved OUT of
        the breath time. the researcher explicitly changed this: adding a hold must lengthen
        the cycle, never steal time from the inhale or exhale."""
        inhale, exhale, hi, ho = 1.4, 2.2, 0.5, 0.7
        self.assertEqual(compute_phase(inhale - EPS, inhale, exhale, hi, ho)[0], "Inhale")
        self.assertEqual(compute_phase(inhale, inhale, exhale, hi, ho)[0], "Hold")
        self.assertEqual(compute_phase(inhale + hi, inhale, exhale, hi, ho)[0], "Exhale")
        self.assertEqual(
            compute_phase(inhale + hi + exhale + EPS, inhale, exhale, hi, ho)[0], "Hold"
        )

    def test_post_inhale_hold_stays_at_full_radius(self):
        """Catches: the circle collapsing during the hold-in, which would cue the
        participant to exhale early."""
        _, frac = compute_phase(1.5, 1.4, 2.2, 0.5, 0.7)
        self.assertAlmostEqual(frac, 1.0, places=9)

    def test_post_exhale_hold_stays_at_empty_radius(self):
        """Catches: the circle re-expanding during hold-out, cueing an early
        inhale."""
        _, frac = compute_phase(1.4 + 0.5 + 2.2 + 0.3, 1.4, 2.2, 0.5, 0.7)
        self.assertAlmostEqual(frac, 0.0, places=9)

    def test_zero_holds_skip_the_hold_phase_entirely(self):
        """Catches: a zero-length hold still registering as a Hold phase for one
        frame, which would log a spurious breath_phase event on every cycle and
        pollute the event counts used for analysis."""
        inhale, exhale = 1.5, 2.5
        for t in [0.0, 0.5, 1.4999, 1.5, 2.0, 3.9999]:
            with self.subTest(t=t):
                self.assertIn(compute_phase(t, inhale, exhale, 0.0, 0.0)[0],
                              ("Inhale", "Exhale"))


class TestDegenerateInputs(unittest.TestCase):
    def test_durations_below_floor_are_clamped_not_divided_by_zero(self):
        """Catches: a ZeroDivisionError crashing mid-session if a duration ever
        reaches 0 -- which would lose the participant's run."""
        phase, frac = compute_phase(0.05, 0.0, 0.0, 0.0, 0.0)
        self.assertIn(phase, ("Inhale", "Exhale"))
        self.assertTrue(0.0 <= frac <= 1.0)

    def test_negative_holds_are_treated_as_zero(self):
        """Catches: a negative hold shortening the cycle below inhale+exhale, which
        would truncate the participant's breath."""
        inhale, exhale = 1.5, 2.5
        self.assertEqual(compute_phase(inhale, inhale, exhale, -5.0, -5.0)[0], "Exhale")

    def test_phase_min_floor_is_actually_applied(self):
        """Catches: removal of the PHASE_MIN_S clamp. Documents the floor so a
        future change to the constant is a deliberate decision, not an accident."""
        self.assertGreater(PHASE_MIN_S, 0.0)
        phase, _ = compute_phase(PHASE_MIN_S / 2, 0.0, 0.0, 0.0, 0.0)
        self.assertEqual(phase, "Inhale")


class TestCycleBpm(unittest.TestCase):
    def test_bpm_is_sixty_over_total_cycle(self):
        """Catches: BPM computed from inhale+exhale only, ignoring holds. The
        displayed rate would then not match what the participant actually breathes."""
        self.assertAlmostEqual(cycle_bpm(1.5, 2.5, 0.0, 0.0), 15.0, places=9)
        self.assertAlmostEqual(cycle_bpm(1.5, 2.5, 0.5, 0.5), 12.0, places=9)
        self.assertAlmostEqual(cycle_bpm(3.5, 5.5, 0.0, 0.0), 60.0 / 9.0, places=9)

    def test_bpm_agrees_with_compute_phase_cycle_length(self):
        """Catches: cycle_bpm and compute_phase disagreeing about cycle length --
        the displayed rate would describe a different breath than the one shown."""
        for inhale, exhale, hi, ho in [
            (1.5, 2.5, 0.0, 0.0),
            (1.4, 2.2, 0.5, 0.7),
            (3.5, 5.5, 0.25, 0.25),
        ]:
            with self.subTest(inhale=inhale, exhale=exhale, hi=hi, ho=ho):
                cycle_from_bpm = 60.0 / cycle_bpm(inhale, exhale, hi, ho)
                phase, frac = compute_phase(cycle_from_bpm, inhale, exhale, hi, ho)
                self.assertEqual(phase, "Inhale")
                self.assertAlmostEqual(frac, 0.0, places=6)


if __name__ == "__main__":
    unittest.main()
