"""Contracts for single-speed sessions, saved timings, auto-save, and quick tests.

Each of these changes what the participant is paced at, or where the record of
it goes. A slow-only session that still asks for normal calibration, a preset
paced for the wrong speed, or a quick test logged among participant sessions
would all look normal on screen.
"""

import json
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import experiment  # noqa: E402
import launcher  # noqa: E402
import main as main_mod  # noqa: E402
import presets  # noqa: E402
from dev_only import quick_test  # noqa: E402
from dev_only import quick_test_dialog as dialog  # noqa: E402
import timings  # noqa: E402
from counterbalance import build_order, speeds_in  # noqa: E402
from timings import Timings  # noqa: E402

NORMAL = Timings(1.11, 2.22, 0.33, 0.44)
SLOW = Timings(5.55, 6.66, 0.77, 0.88)


class Log:
    def __init__(self):
        self.rows = []

    def log_main(self, event_type, condition="", phase="", value=""):
        self.rows.append((event_type, condition, value))

    def log_flower(self, *a, **k):
        pass

    def events(self):
        return [r[0] for r in self.rows]


def conditions(order):
    return [t for t in order if t["type"] == "condition"]


class TestSingleSpeedOrder(unittest.TestCase):
    def test_one_speed_gives_two_conditions_of_that_speed(self):
        """Catches a single-speed session still running the other speed."""
        for speed in ("normal", "slow"):
            for rf in (False, True):
                with self.subTest(speed=speed, rest_first=rf):
                    cs = conditions(build_order(rf, False, False, speed))
                    self.assertEqual([c["speed"] for c in cs], [speed, speed])

    def test_technique_still_alternates_and_follows_ujjayi_first(self):
        self.assertEqual([c["technique"] for c in conditions(build_order(False, False, True, "slow"))],
                         ["ujjayi", "regular"])

    def test_rests_still_separate_conditions(self):
        """Catches two conditions running back to back with no washout."""
        self.assertEqual([t["type"] for t in build_order(False, False, False, "normal")],
                         ["condition", "rest", "condition"])
        self.assertEqual([t["type"] for t in build_order(True, False, False, "normal")],
                         ["rest", "condition", "rest", "condition"])

    def test_slow_first_is_ignored_with_one_speed(self):
        self.assertEqual(build_order(False, True, False, "normal"),
                         build_order(False, False, False, "normal"))

    def test_both_is_the_default_so_existing_callers_are_unchanged(self):
        self.assertEqual(build_order(False, False, False), build_order(False, False, False, "both"))

    def test_unknown_speeds_value_is_refused(self):
        with self.assertRaises(ValueError):
            build_order(False, False, False, "fast")

    def test_speeds_in_lists_normal_before_slow(self):
        """Catches calibration order following block order, which would ask for
        slow breathing before the participant has been eased in."""
        self.assertEqual(speeds_in(build_order(False, True, False)), ["normal", "slow"])
        self.assertEqual(speeds_in(build_order(False, False, False, "slow")), ["slow"])

    def test_every_technique_used_is_one_the_quick_test_knows(self):
        """Catches the order builder and the shared technique list drifting."""
        techs = {c["technique"] for c in conditions(build_order(False, False, False))}
        self.assertEqual(techs, set(timings.TECHNIQUES))


def run_session(order, calibration_type="tap", **kwargs):
    pygame.init()
    screen = pygame.display.set_mode((320, 240))
    log, calls = Log(), {"calibrated": [], "conditions": []}

    def fake_tap(s, p, l, speed, n):
        calls["calibrated"].append(speed)
        return SLOW if speed == "slow" else NORMAL

    def fake_condition(s, p, l, speed, technique, i, e, hi, ho, voice=None):
        calls["conditions"].append((speed, (i, e, hi, ho), voice))

    pygame.event.post(pygame.event.Event(pygame.QUIT))  # skip the end screen
    with mock.patch.object(experiment, "wait_for_start", lambda *a, **k: None), \
         mock.patch.object(experiment, "tap_calibrate", fake_tap), \
         mock.patch.object(experiment, "calibrate", lambda s, p, l, speed: fake_tap(s, p, l, speed, 0)), \
         mock.patch.object(experiment, "run_condition", fake_condition), \
         mock.patch.object(experiment, "run_rest", lambda *a, **k: None):
        experiment.run_experiment(screen, mock.MagicMock(), log, order, calibration_type, 5, **kwargs)
    return calls, log


class TestCalibrationScope(unittest.TestCase):
    def test_single_speed_session_calibrates_only_that_speed(self):
        """Catches a slow-only participant being made to calibrate normal breathing."""
        calls, _ = run_session(build_order(False, False, False, "slow"))
        self.assertEqual(calls["calibrated"], ["slow"])

    def test_saved_timings_skip_calibration_and_pace_from_the_preset(self):
        """Catches saved mode still calibrating, or pacing from something other
        than the loaded preset."""
        calls, log = run_session(build_order(False, False, False), "saved",
                                 saved_timings={"normal": NORMAL, "slow": SLOW})
        self.assertEqual(calls["calibrated"], [])
        for speed, params, _ in calls["conditions"]:
            self.assertEqual(params, tuple(SLOW if speed == "slow" else NORMAL))
        self.assertIn("timings_loaded", log.events())
        self.assertNotIn("calibration_complete", log.events())

    def test_saved_timings_missing_a_used_speed_refuse_to_start(self):
        with self.assertRaises(ValueError):
            run_session(build_order(False, False, False), "saved", saved_timings={"normal": NORMAL})

    def test_fresh_calibration_is_handed_to_the_save_callback(self):
        """Catches calibrated timings never reaching the auto-save, so 'load saved
        timings' would never have anything to load."""
        got = []
        run_session(build_order(False, False, False, "normal"),
                    on_calibrated=lambda params: got.append(params) or "x")
        self.assertEqual(got, [{"normal": NORMAL}])

    def test_loaded_timings_are_not_saved_again(self):
        got = []
        run_session(build_order(False, False, False, "normal"), "saved",
                    saved_timings={"normal": NORMAL}, on_calibrated=got.append)
        self.assertEqual(got, [])

    def test_voice_reaches_every_condition(self):
        """Catches cues being chosen in the menu but never passed to the pacer."""
        sentinel = object()
        calls, _ = run_session(build_order(False, False, False), voice=sentinel)
        self.assertEqual([v for _, _, v in calls["conditions"]], [sentinel] * 4)


class TestAutoSave(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(presets, "PRESET_DIR", tmp.name)
        patch.start()
        self.addCleanup(patch.stop)

    def test_calibration_is_saved_under_the_session_id(self):
        log = Log()
        name = main_mod.calibration_saver(log, "20261023140000")({"normal": NORMAL})
        self.assertEqual(name, "20261023140000")
        self.assertEqual(presets.load(name), {"normal": NORMAL})
        self.assertIn(("timings_saved", "", "20261023140000"), log.rows)

    def test_a_failed_save_is_logged_not_raised(self):
        """Catches a save failure crashing a live session -- the participant is
        already seated and calibrated when this runs."""
        log = Log()
        name = main_mod.calibration_saver(log, "20261023140000")({"normal": (0.02, 0.02, 0, 0)})
        self.assertIsNone(name)
        self.assertEqual(log.events(), ["timings_save_failed"])


class TestVoiceUnavailable(unittest.TestCase):
    def test_missing_voice_is_logged_and_the_researcher_is_told(self):
        """Catches cues the researcher chose silently not playing."""
        from dev_only.voice import VoiceCues, VoiceUnavailable

        shown, log = [], Log()
        with mock.patch.object(VoiceCues, "load", side_effect=VoiceUnavailable("no audio")), \
             mock.patch.object(main_mod, "wait_for_start", lambda s, m, subtitle: shown.append(subtitle)):
            self.assertIsNone(main_mod.load_voice(None, log))
        self.assertEqual(log.events(), ["voice_unavailable"])
        self.assertIn("no audio", shown[0])


class TestQuickTest(unittest.TestCase):
    GOOD = {"speed": "slow", "technique": "ujjayi", "timings": [3.5, 5.5, 0, 0],
            "duration_s": 20, "voice": False}

    def write(self, data):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w") as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))
        self.addCleanup(os.unlink, path)
        return path

    def test_quick_test_runs_one_condition_for_the_chosen_time(self):
        """Catches the quick test running the protocol length, or rests, or more
        than the one condition chosen."""
        pygame.init()
        screen = pygame.display.set_mode((320, 240))
        seen = []
        with mock.patch.object(experiment, "wait_for_start", lambda *a, **k: None), \
             mock.patch.object(experiment, "run_condition",
                               lambda *a, **k: seen.append((a[3:9], k))), \
             mock.patch.object(experiment, "show_end_screen", lambda *a, **k: None):
            experiment.run_quick_test(screen, mock.MagicMock(), Log(), "slow", "ujjayi",
                                      SLOW, 20.0, voice="v")
        self.assertEqual(len(seen), 1)
        args, kwargs = seen[0]
        self.assertEqual(args, ("slow", "ujjayi") + tuple(SLOW))
        self.assertEqual(kwargs, {"duration_s": 20.0, "voice": "v"})

    def test_quick_tests_log_away_from_participant_sessions(self):
        """Catches test runs landing in data/ beside real sessions, where they
        could be mistaken for participants."""
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(quick_test, "TEST_RUN_DIR", tmp), \
             mock.patch.object(quick_test, "run_quick_test"):
            self.assertEqual(quick_test.main([self.write(self.GOOD)]), 0)
            files = os.listdir(tmp)
        self.assertTrue(files and all(f.startswith("TEST-") for f in files))
        self.assertTrue([f for f in files if f.endswith("_events.tsv")])

    def test_test_run_folder_is_separate_from_sessions(self):
        """Catches TEST_RUN_DIR being pointed at the session folder itself."""
        import config
        self.assertNotEqual(os.path.normpath(config.TEST_RUN_DIR), os.path.normpath(config.OUTPUT_DIR))
        self.assertTrue(os.path.normpath(config.TEST_RUN_DIR).startswith(
            os.path.normpath(config.OUTPUT_DIR) + os.sep))

    def test_quick_test_header_says_it_was_a_test(self):
        meta = quick_test.metadata(timings.validate_quick_test(self.GOOD), "TEST-1")
        self.assertEqual(meta["mode"], "quick_test")
        self.assertEqual(meta["timings"], [3.5, 5.5, 0.0, 0.0])

    def test_bad_settings_files_stop_before_opening_a_window(self):
        for bad in ({**self.GOOD, "duration_s": 999}, "{not json"):
            with self.subTest(settings=str(bad)[:30]):
                # TEST_RUN_DIR redirected too: if validation ever fails open,
                # this test must not write a run into the real data folder.
                with tempfile.TemporaryDirectory() as tmp, \
                     mock.patch.object(quick_test, "TEST_RUN_DIR", tmp), \
                     mock.patch.object(quick_test, "open_display") as display:
                    self.assertEqual(quick_test.main([self.write(bad)]), 2)
                display.assert_not_called()

    def test_what_the_form_writes_is_what_the_quick_test_reads(self):
        """Catches the menu's settings file and quick_test.py disagreeing on its
        shape -- every quick test would fail to start."""
        settings = dialog.form_settings(
            "normal", "regular",
            {"inhale_s": "1.5", "exhale_s": "2.5", "hold_in_s": "0.5", "hold_out_s": "0"},
            "30", True)
        path = launcher.write_settings_file(settings)
        self.addCleanup(os.unlink, path)
        self.assertEqual(quick_test.load_settings(path), settings)

    def test_menu_launches_the_quick_test_script(self):
        self.assertEqual(launcher.quick_test_command("/t/s.json", python="/py"),
                         ["/py", "-m", "dev_only.quick_test", "/t/s.json"])


class TestQuickTestForm(unittest.TestCase):
    def test_form_starts_from_the_presets_timings_for_that_speed(self):
        """Catches the form loading a preset's normal timings into a slow test."""
        load = lambda name: {"normal": NORMAL, "slow": SLOW}
        self.assertEqual(dialog.starting_timings("slow", "p", load)[0], SLOW)

    def test_preset_without_that_speed_falls_back_to_defaults_and_says_so(self):
        values, note = dialog.starting_timings("slow", "p", lambda n: {"normal": NORMAL})
        self.assertEqual(values, timings.DEFAULTS["slow"])
        self.assertIn("no slow", note)

    def test_unreadable_preset_falls_back_with_the_reason(self):
        def broken(name):
            raise presets.PresetError("p.json is not a timing preset.")
        values, note = dialog.starting_timings("normal", "p", broken)
        self.assertEqual(values, timings.DEFAULTS["normal"])
        self.assertIn("not a timing preset", note)

    def test_form_refuses_bad_text_with_a_message(self):
        """Catches a typo such as an empty field launching a broken test."""
        fields = {"inhale_s": "", "exhale_s": "2.5", "hold_in_s": "0", "hold_out_s": "0"}
        with self.assertRaises(timings.InvalidTimings):
            dialog.form_settings("normal", "regular", fields, "30", False)

    def test_rate_readout_matches_the_shared_formula(self):
        fields = {"inhale_s": "1.5", "exhale_s": "2.5", "hold_in_s": "0", "hold_out_s": "0"}
        self.assertEqual(dialog.bpm_text(fields), "Rate: 15.00 breaths/min")
        self.assertIn("check", dialog.bpm_text({**fields, "inhale_s": "x"}))


if __name__ == "__main__":
    unittest.main()
