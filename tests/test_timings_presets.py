"""Contracts for breath timings and saved presets.

A preset is paced exactly as saved, possibly weeks later, so anything that
lets a bad value into one -- or out of one -- reaches a participant.
"""

import json
import os
import tempfile
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import config  # noqa: E402
import presets  # noqa: E402
import timings  # noqa: E402
from timings import InvalidTimings, Timings  # noqa: E402


class TestValidate(unittest.TestCase):
    def test_good_timings_come_back_as_named_fields(self):
        t = timings.validate(["1.5", 2.5, 0, 0.25])
        self.assertEqual(t, Timings(1.5, 2.5, 0.0, 0.25))

    def test_timings_still_unpack_positionally(self):
        """Catches Timings breaking the (inhale, exhale, hold_in, hold_out)
        positional chain the pacer has always relied on."""
        inhale, exhale, hold_in, hold_out = Timings(1, 2, 3, 4)
        self.assertEqual((inhale, exhale, hold_in, hold_out), (1, 2, 3, 4))

    def test_breath_below_the_floor_is_refused(self):
        """Catches a zero-length inhale reaching the pacer, which divides by it."""
        with self.assertRaises(InvalidTimings):
            timings.validate([0.0, 2.5, 0, 0])

    def test_holds_outside_their_range_are_refused(self):
        for bad in (-0.1, timings.HOLD_MAX_S + 0.1):
            with self.subTest(hold=bad), self.assertRaises(InvalidTimings):
                timings.validate([1.5, 2.5, bad, 0])

    def test_non_numbers_and_wrong_counts_are_refused(self):
        for bad in (["a", 1, 0, 0], [1, 2, 0], [float("nan"), 2, 0, 0], None):
            with self.subTest(values=bad), self.assertRaises(InvalidTimings):
                timings.validate(bad)


class TestOneHomeForTimingFacts(unittest.TestCase):
    def test_config_reexports_the_limits_unchanged(self):
        """Catches config growing its own copy of a limit that then drifts from
        the one the start menu validates against."""
        self.assertEqual(config.PHASE_MIN_S, timings.PHASE_MIN_S)
        self.assertEqual(config.HOLD_MIN_S, timings.HOLD_MIN_S)
        self.assertEqual(config.HOLD_MAX_S, timings.HOLD_MAX_S)

    def test_config_defaults_are_the_shared_defaults(self):
        """Catches manual calibration and the quick-test form starting from
        different timings."""
        self.assertEqual(config.INHALE_DEFAULT_NORMAL_S, timings.DEFAULTS["normal"].inhale_s)
        self.assertEqual(config.EXHALE_DEFAULT_SLOW_S, timings.DEFAULTS["slow"].exhale_s)
        self.assertEqual(config.HOLD_IN_DEFAULT_S, timings.DEFAULTS["slow"].hold_in_s)

    def test_quick_test_never_runs_longer_than_a_real_condition(self):
        """Catches the quick-test cap drifting from the protocol's condition length."""
        self.assertEqual(timings.QUICK_TEST_MAX_S, config.CONDITION_DURATION_S)


class TestQuickTestSettings(unittest.TestCase):
    GOOD = {"speed": "slow", "technique": "ujjayi", "timings": [3.5, 5.5, 0, 0],
            "duration_s": 30, "voice": True}

    def with_(self, **change):
        return {**self.GOOD, **change}

    def test_good_settings_are_normalised(self):
        s = timings.validate_quick_test(self.GOOD)
        self.assertEqual(s["timings"], Timings(3.5, 5.5, 0.0, 0.0))
        self.assertEqual(s["duration_s"], 30.0)

    def test_each_bad_field_is_refused_with_its_own_message(self):
        """Catches a bad quick test starting -- e.g. an unknown technique showing
        the wrong cue, or a 0-second test that ends before it begins."""
        cases = {
            "speed": self.with_(speed="fast"),
            "technique": self.with_(technique="box"),
            "duration": self.with_(duration_s=1),
            "duration ": self.with_(duration_s=timings.QUICK_TEST_MAX_S + 1),
            "voice": self.with_(voice="yes"),
            "inhale": self.with_(timings=[0, 5.5, 0, 0]),
        }
        for word, settings in cases.items():
            with self.subTest(field=word):
                with self.assertRaises(InvalidTimings) as ctx:
                    timings.validate_quick_test(settings)
                self.assertIn(word.strip(), str(ctx.exception).lower())


class PresetCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        patch = mock.patch.object(presets, "PRESET_DIR", self.dir)
        patch.start()
        self.addCleanup(patch.stop)


class TestPresetStorage(PresetCase):
    def test_saved_timings_load_back_exactly(self):
        """Catches a value being rounded, reordered or mislabelled on the way
        to disk -- the participant would be paced at a different breath."""
        saved = {"normal": Timings(1.4, 2.6, 0.5, 0.0), "slow": Timings(3.3, 5.7, 0.0, 1.0)}
        presets.save("p1", saved)
        self.assertEqual(presets.load("p1"), saved)

    def test_saving_one_speed_keeps_the_other(self):
        """Catches a second save overwriting the speed it did not mention, so a
        preset built from two quick tests silently loses half its timings."""
        presets.save("p1", {"normal": Timings(1.5, 2.5, 0, 0)})
        presets.save("p1", {"slow": Timings(3.5, 5.5, 0, 0)})
        self.assertEqual(set(presets.load("p1")), {"normal", "slow"})

    def test_bad_timings_are_refused_as_a_preset_error(self):
        """Catches the bug found while building this: an invalid value raising a
        different error type that the session's save callback does not catch,
        crashing a live session at the save step."""
        with self.assertRaises(presets.PresetError):
            presets.save("p1", {"normal": (0.02, 0.02, 0, 0)})
        self.assertEqual(os.listdir(self.dir), [])

    def test_unsafe_names_are_refused(self):
        """Catches a name like '../x' writing outside the preset folder."""
        for bad in ("../x", "", "a/b", " lead", "x" * 61):
            with self.subTest(name=bad), self.assertRaises(presets.PresetError):
                presets.save(bad, {"normal": Timings(1.5, 2.5, 0, 0)})

    def test_a_hand_edited_bad_value_is_refused_on_load(self):
        """Catches a corrupted or hand-edited preset being paced unchecked."""
        presets.save("p1", {"normal": Timings(1.5, 2.5, 0, 0)})
        path = os.path.join(self.dir, "p1.json")
        doc = json.load(open(path))
        doc["speeds"]["normal"]["inhale_s"] = -3
        json.dump(doc, open(path, "w"))
        with self.assertRaises(presets.PresetError):
            presets.load("p1")

    def test_unknown_format_and_junk_files_are_refused(self):
        with open(os.path.join(self.dir, "old.json"), "w") as fh:
            json.dump({"format": 99, "name": "old", "speeds": {}}, fh)
        with open(os.path.join(self.dir, "junk.json"), "w") as fh:
            fh.write("{not json")
        for name in ("old", "junk"):
            with self.subTest(name=name), self.assertRaises(presets.PresetError):
                presets.load(name)

    def test_missing_preset_says_so(self):
        with self.assertRaises(presets.PresetError):
            presets.load("never-saved")

    def test_list_is_newest_first_and_skips_unreadable_files(self):
        """Catches the menu opening on an old preset, or crashing on one bad file."""
        presets.save("older", {"normal": Timings(1.5, 2.5, 0, 0)}, now=datetime(2026, 1, 1))
        presets.save("newer", {"normal": Timings(1.5, 2.5, 0, 0)}, now=datetime(2026, 6, 1))
        with open(os.path.join(self.dir, "broken.json"), "w") as fh:
            fh.write("nope")
        self.assertEqual(presets.list_names(), ["newer", "older"])

    def test_saving_leaves_no_partial_file(self):
        presets.save("p1", {"normal": Timings(1.5, 2.5, 0, 0)})
        self.assertEqual(os.listdir(self.dir), ["p1.json"])



class TestPresetLocation(unittest.TestCase):
    def test_preset_folder_is_anchored_to_the_project(self):
        """Catches presets following the working directory, so launching from
        another folder would hide every saved preset (and save new ones
        somewhere nobody looks)."""
        project = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertEqual(presets.PRESET_DIR, os.path.join(project, "data", "timing_presets"))

if __name__ == "__main__":
    unittest.main()
