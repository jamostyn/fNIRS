"""Contracts for how calibrated parameters reach the pacer.

Four bare floats are handed across three function boundaries
(calibrate -> run_experiment -> run_condition -> compute_phase). Nothing
type-checks them. A transposition anywhere in that chain paces the participant
wrong while every log line still reports the intended values -- the failure is
invisible in the data and only a test can catch it.
"""

import inspect
import os
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
# Audio too: pygame.init() brings up the mixer, which can block when
# several pygame processes initialise at once. Caused a real hang here.
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import experiment  # noqa: E402
from counterbalance import build_order  # noqa: E402

NORMAL_PARAMS = (1.11, 2.22, 0.33, 0.44)
SLOW_PARAMS = (5.55, 6.66, 0.77, 0.88)


class RecordingLogger:
    def __init__(self):
        self.events = []

    def log_main(self, event_type, condition="", phase="", value=""):
        self.events.append((event_type, condition, phase, value))

    def log_flower(self, *args, **kwargs):
        pass


def run_with_doubles(order, calibration_type="tap", trial_count=10, **kwargs):
    """Drive run_experiment with every blocking scene replaced by a recorder."""
    pygame.init()
    screen = pygame.display.set_mode((320, 240))
    logger = RecordingLogger()
    calls = {"conditions": [], "rests": 0, "calibrations": []}

    def fake_calibrate(screen_, pause_, logger_, speed):
        calls["calibrations"].append(("manual", speed))
        return SLOW_PARAMS if speed == "slow" else NORMAL_PARAMS

    def fake_tap_calibrate(screen_, pause_, logger_, speed, trials):
        calls["calibrations"].append(("tap", speed, trials))
        return SLOW_PARAMS if speed == "slow" else NORMAL_PARAMS

    def fake_run_condition(screen_, pause_, logger_, speed, technique,
                           inhale_s, exhale_s, hold_in, hold_out, voice=None):
        calls["conditions"].append(
            {"speed": speed, "technique": technique,
             "params": (inhale_s, exhale_s, hold_in, hold_out), "voice": voice}
        )

    def fake_run_rest(screen_, pause_, logger_):
        calls["rests"] += 1

    # The end screen exits immediately on a QUIT event; queue one up front.
    pygame.event.post(pygame.event.Event(pygame.QUIT))

    with mock.patch.object(experiment, "wait_for_start", lambda *a, **k: None), \
         mock.patch.object(experiment, "calibrate", fake_calibrate), \
         mock.patch.object(experiment, "tap_calibrate", fake_tap_calibrate), \
         mock.patch.object(experiment, "run_condition", fake_run_condition), \
         mock.patch.object(experiment, "run_rest", fake_run_rest):
        experiment.run_experiment(
            screen, mock.MagicMock(), logger, order, calibration_type, trial_count, **kwargs
        )
    return calls, logger


class TestParameterPassing(unittest.TestCase):
    def test_each_condition_receives_the_params_for_its_own_speed(self):
        """Catches: normal and slow calibration results being swapped, which would
        pace the slow conditions at the normal rate and vice versa -- inverting the
        experiment's primary manipulation."""
        order = build_order(rest_first=False, slow_first=False, ujjayi_first=False)
        calls, _ = run_with_doubles(order)
        self.assertEqual(len(calls["conditions"]), 4)
        for c in calls["conditions"]:
            with self.subTest(speed=c["speed"], technique=c["technique"]):
                expected = SLOW_PARAMS if c["speed"] == "slow" else NORMAL_PARAMS
                self.assertEqual(c["params"], expected)

    def test_params_arrive_in_inhale_exhale_holdin_holdout_order(self):
        """Catches: a transposition in the unpack or the call. Verified with four
        distinct values so any permutation fails."""
        order = build_order(rest_first=False, slow_first=False, ujjayi_first=False)
        calls, _ = run_with_doubles(order)
        normal = next(c for c in calls["conditions"] if c["speed"] == "normal")
        inhale, exhale, hold_in, hold_out = normal["params"]
        self.assertAlmostEqual(inhale, 1.11, places=9)
        self.assertAlmostEqual(exhale, 2.22, places=9)
        self.assertAlmostEqual(hold_in, 0.33, places=9)
        self.assertAlmostEqual(hold_out, 0.44, places=9)

    def test_run_condition_signature_matches_the_positional_call_site(self):
        """Catches: a parameter being inserted into run_condition's signature
        without updating the caller -- the positional args would shift silently.
        Pinned by absolute position, since the call site passes positionally."""
        params = list(inspect.signature(experiment.run_condition).parameters)
        self.assertEqual(
            params[:9],
            ["screen", "pause_mgr", "logger", "speed", "technique",
             "inhale_s", "exhale_s", "hold_in", "hold_out"],
        )

    def test_any_extra_run_condition_parameter_has_a_default(self):
        """Catches: a new required parameter being added to run_condition, which
        would raise mid-session on the first trial rather than at startup."""
        sig = inspect.signature(experiment.run_condition)
        for name, param in list(sig.parameters.items())[9:]:
            with self.subTest(param=name):
                self.assertIsNot(param.default, inspect.Parameter.empty)

    def test_compute_phase_accepts_run_condition_parameters_in_the_same_order(self):
        """Catches: the two functions disagreeing about argument order, the exact
        seam where a transposition would be hardest to spot by reading."""
        from breathing import compute_phase

        cond = list(inspect.signature(experiment.run_condition).parameters)[5:9]
        phase = list(inspect.signature(compute_phase).parameters)[1:5]
        self.assertEqual(cond, phase)
        self.assertEqual(cond, ["inhale_s", "exhale_s", "hold_in", "hold_out"])


class TestCalibrationDispatch(unittest.TestCase):
    def test_tap_mode_calls_the_tap_calibrator_for_both_speeds(self):
        """Catches: the dropdown selection being ignored, silently running manual
        calibration when the researcher chose tap."""
        order = build_order(False, False, False)
        calls, _ = run_with_doubles(order, calibration_type="tap", trial_count=15)
        self.assertEqual(
            calls["calibrations"], [("tap", "normal", 15), ("tap", "slow", 15)]
        )

    def test_manual_mode_calls_the_manual_calibrator_for_both_speeds(self):
        """Catches: the dispatch defaulting to tap regardless of the menu choice,
        which would leave the manual path unreachable."""
        order = build_order(False, False, False)
        calls, _ = run_with_doubles(order, calibration_type="manual")
        self.assertEqual(
            calls["calibrations"], [("manual", "normal"), ("manual", "slow")]
        )

    def test_trial_count_from_the_menu_reaches_the_tap_calibrator(self):
        """Catches: a hardcoded trial count overriding the researcher's choice."""
        order = build_order(False, False, False)
        calls, _ = run_with_doubles(order, calibration_type="tap", trial_count=5)
        self.assertEqual(calls["calibrations"][0][2], 5)

    def test_normal_is_always_calibrated_before_slow(self):
        """Catches: a reordering that would ask the participant to do slow
        breathing before they have been eased in with normal."""
        order = build_order(False, True, False)  # slow block runs first
        calls, _ = run_with_doubles(order)
        speeds = [c[1] for c in calls["calibrations"]]
        self.assertEqual(speeds, ["normal", "slow"])


class TestTrialSequencing(unittest.TestCase):
    def test_every_trial_in_the_order_is_actually_run(self):
        """Catches: a loop that skips trials -- a participant would be told they
        completed the protocol when they did not."""
        for rf in (False, True):
            with self.subTest(rest_first=rf):
                order = build_order(rf, False, False)
                calls, _ = run_with_doubles(order)
                self.assertEqual(len(calls["conditions"]), 4)
                self.assertEqual(calls["rests"], 4 if rf else 3)

    def test_conditions_run_in_the_order_the_counterbalance_specified(self):
        """Catches: the executed sequence diverging from the order recorded in the
        CSV header, which is the authoritative record of what the participant did."""
        order = build_order(rest_first=False, slow_first=True, ujjayi_first=True)
        calls, _ = run_with_doubles(order)
        expected = [(t["speed"], t["technique"]) for t in order if t["type"] == "condition"]
        got = [(c["speed"], c["technique"]) for c in calls["conditions"]]
        self.assertEqual(got, expected)


class TestLoggedSummary(unittest.TestCase):
    def test_calibration_summary_records_both_speeds_before_the_experiment_starts(self):
        """Catches: the calibrated values never being written to the CSV, leaving
        no record of what rate the participant was actually paced at."""
        order = build_order(False, False, False)
        _, logger = run_with_doubles(order)
        summaries = [e for e in logger.events if e[0] == "calibration_complete"]
        self.assertEqual(len(summaries), 1)
        value = summaries[0][3]
        self.assertIn("inhale=1.11", value)
        self.assertIn("exhale=2.22", value)
        self.assertIn("inhale=5.55", value)
        self.assertIn("exhale=6.66", value)

    def test_experiment_end_is_logged(self):
        """Catches: a session that cannot be distinguished from one abandoned
        partway, which matters when deciding whether a run is analysable."""
        order = build_order(False, False, False)
        _, logger = run_with_doubles(order)
        self.assertIn("experiment_end", [e[0] for e in logger.events])


if __name__ == "__main__":
    unittest.main()
