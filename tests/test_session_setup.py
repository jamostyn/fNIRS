"""Contracts for session identity and the researcher's menu selections.

Everything here happens before the participant does anything, and a fault in it
is not visible once the session is running -- the wrong settings simply become
the session, and the CSV faithfully records the wrong thing.
"""

import datetime
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
# Audio too: pygame.init() brings up the mixer, which can block when
# several pygame processes initialise at once. Caused a real hang here.
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import config  # noqa: E402
import counterbalance  # noqa: E402
import presets  # noqa: E402
import session_kind
from counterbalance import build_order  # noqa: E402
from main import (  # noqa: E402
    build_session_metadata,
    config_snapshot,
    make_participant_id,
)
from menu import (  # noqa: E402
    CHOICE_KEYS, Dropdown, build_dropdowns, collect_choices, layout, setup_problem,
)
from timings import Timings  # noqa: E402


def pick(dropdowns, key, value):
    """Select `value` in the dropdown for `key`, as repeated clicks would."""
    d = next(d for d in dropdowns if d.key == key)
    d.index = [v for _, v in d.options].index(value)
    return dropdowns


def choices_with(preset_names=(), **values):
    dropdowns = build_dropdowns(list(preset_names))
    for key, value in values.items():
        pick(dropdowns, key, value)
    return collect_choices(dropdowns)


from tests.devmode import dev_on  # noqa: E402

# These tests cover the dev-mode menu, which has the voice-cues dropdown (the released menu is in test_dev_mode.py).
def setUpModule():
    dev_on.start()


def tearDownModule():
    dev_on.stop()


class TestParticipantId(unittest.TestCase):
    def test_id_has_second_precision(self):
        """Catches: precision dropped to the minute, so two sessions started in the
        same minute would write to the same filenames and the first participant's
        data would be overwritten."""
        moment = datetime.datetime(2026, 9, 18, 14, 7, 3)
        self.assertEqual(make_participant_id(moment), "20260918140703")
        self.assertEqual(len(make_participant_id(moment)), 14)

    def test_ids_sort_chronologically_as_strings(self):
        """Catches: a format change that breaks lexicographic ordering, which is
        how sessions are ordered when listing the data directory."""
        earlier = make_participant_id(datetime.datetime(2026, 9, 18, 9, 0, 0))
        later = make_participant_id(datetime.datetime(2026, 9, 18, 10, 0, 0))
        self.assertLess(earlier, later)

    def test_id_is_filename_safe(self):
        """Catches: separators appearing in the ID, which becomes part of the
        output path."""
        pid = make_participant_id(datetime.datetime(2026, 9, 18, 14, 7, 3))
        self.assertTrue(pid.isdigit())


class TestConfigSnapshot(unittest.TestCase):
    def test_snapshot_captures_the_protocol_constants(self):
        """Catches: an empty or partial snapshot, which would leave the session's
        parameters unrecoverable from the data -- the whole reason the config is
        copied into the CSV header."""
        snap = config_snapshot()
        for name in [
            "CONDITION_DURATION_S",
            "REST_DURATION_S",
            "INHALE_DEFAULT_NORMAL_S",
            "EXHALE_DEFAULT_SLOW_S",
            "FLOWER_WILT_DURATION_S",
            "CIRCLE_MAX_RADIUS",
        ]:
            with self.subTest(constant=name):
                self.assertIn(name, snap)
                self.assertEqual(snap[name], getattr(config, name))

    def test_snapshot_includes_every_public_constant(self):
        """Catches: a filter that quietly drops newly added constants, so a
        parameter could be changed without any trace in the data."""
        expected = {n for n in dir(config) if n.isupper() and not n.startswith("_")}
        self.assertEqual(set(config_snapshot()) & expected, expected)

    def test_snapshot_excludes_imported_modules(self):
        """Catches: pygame or other imports being serialized into the CSV header
        as unreadable object reprs."""
        for value in config_snapshot().values():
            self.assertNotIn("module", str(type(value)))


class TestSessionMetadata(unittest.TestCase):
    def build(self, **values):
        choices = choices_with(**values)
        order = build_order(choices["rest_first"], bool(choices["slow_first"]),
                            choices["ujjayi_first"], choices["speeds"])
        return build_session_metadata(choices, order, "20260918140703", session_kind.pilot("data"), (1440, 900))

    def test_metadata_carries_the_full_config_snapshot(self):
        """Catches: the snapshot being dropped or emptied at the call site, which
        would write a CSV header with no parameters in it -- the session would be
        uninterpretable even though config_snapshot() itself still worked."""
        meta = self.build()
        for name in ["CONDITION_DURATION_S", "REST_DURATION_S", "FLOWER_WILT_DURATION_S",
                     "PHASE_MIN_S", "HOLD_MAX_S"]:
            with self.subTest(constant=name):
                self.assertIn(name, meta)
                self.assertEqual(meta[name], getattr(config, name))

    def test_metadata_records_every_menu_setting(self):
        """Catches: a setting missing from the header, so there would be no record
        of which counterbalance cell, speeds, calibration mode or voice setting a
        participant received."""
        meta = self.build(calibration_type="tap", speeds="slow", voice_cues=True)
        for key in CHOICE_KEYS:
            with self.subTest(key=key):
                self.assertIn(key, meta)
        self.assertEqual(meta["speeds"], "slow")
        self.assertIs(meta["voice_cues"], True)
        self.assertEqual(meta["trial_count"], 10)

    def test_metadata_records_the_resolved_trial_order(self):
        """Catches: the executed protocol not being written down. The order string
        is the authoritative record of what the participant actually did."""
        meta = self.build(slow_first=True, ujjayi_first=True)
        self.assertEqual(meta["trial_order"].split(" -> ")[0], "slow_ujjayi")

    def test_single_speed_order_is_what_gets_recorded(self):
        """Catches the header claiming a four-condition protocol for a session
        that ran one speed."""
        meta = self.build(speeds="normal")
        self.assertNotIn("slow", meta["trial_order"])
        self.assertEqual(meta["trial_order"].count("normal_"), 2)

    def test_metadata_records_the_participant_id(self):
        """Catches: the ID living only in the filename, so a renamed or copied file
        would lose its identity."""
        self.assertEqual(self.build()["participant_id"], "20260918140703")

    def test_menu_selections_are_not_shadowed_by_config_constants(self):
        """Catches: a config constant sharing a name with a menu key and silently
        overwriting the researcher's actual selection."""
        self.assertEqual(self.build(trial_count=5)["trial_count"], 5)


class TestDropdown(unittest.TestCase):
    def test_cycling_advances_then_wraps(self):
        """Catches: a cycle that runs off the end and raises, or that sticks on
        the last option so a setting cannot be changed back."""
        d = Dropdown("x", "X", [("A", 1), ("B", 2), ("C", 3)])
        seen = []
        for _ in range(4):
            seen.append(d.value)
            d.cycle()
        self.assertEqual(seen, [1, 2, 3, 1])

    def test_display_and_value_stay_paired(self):
        """Catches: the label shown to the researcher drifting from the value
        actually returned -- they would select 'Manual' and get tap mode."""
        d = Dropdown("x", "X", [("Tap", "tap"), ("Manual", "manual")])
        self.assertEqual((d.display, d.value), ("Tap", "tap"))
        d.cycle()
        self.assertEqual((d.display, d.value), ("Manual", "manual"))

    def test_long_option_text_is_shortened_not_overflowing(self):
        """Catches a long preset name spilling out of its box over the next one."""
        d = Dropdown("x", "X", [("a" * 60, "a")])
        self.assertLessEqual(len(d.display), 22)

    def test_trial_count_opens_on_its_configured_default(self):
        """Catches: the trial-count dropdown ignoring its configured default and
        opening on 5 instead of 10."""
        self.assertEqual(choices_with()["trial_count"], 10)


class TestCollectChoices(unittest.TestCase):
    def test_every_setting_comes_from_its_own_dropdown(self):
        """Catches: a hardcoded value replacing a dropdown read, or a selection
        landing under another setting's name."""
        choices = choices_with(["p1"], rest_first=True, speeds="both", slow_first=True,
                               ujjayi_first=True, calibration_type="saved",
                               timing_preset="p1", voice_cues=True)
        self.assertEqual(choices, {
            "rest_first": True, "speeds": "both", "slow_first": True, "ujjayi_first": True,
            "calibration_type": "saved", "trial_count": None, "timing_preset": "p1",
            "voice_cues": True,
        })

    def test_every_calibration_mode_is_reachable(self):
        """Catches: a mode being unselectable in practice regardless of what the
        dropdown displays."""
        seen = {choices_with(calibration_type=v)["calibration_type"]
                for _, v in config.CALIBRATION_TYPE_OPTIONS}
        self.assertEqual(seen, {"tap", "manual", "saved"})

    def test_yes_no_settings_are_not_transposed(self):
        """Catches: one yes/no setting's click landing on another. Each is set
        alone and checked alone."""
        flags = ["rest_first", "slow_first", "ujjayi_first", "voice_cues"]
        for key in flags:
            with self.subTest(key=key):
                choices = choices_with(**{key: True})
                self.assertIs(choices[key], True)
                for other in flags:
                    if other != key:
                        self.assertIs(choices[other], False)

    def test_settings_that_do_not_apply_are_recorded_as_none(self):
        """Catches the header claiming a setting that was not used -- e.g.
        'slow_first: False' for a slow-only session, or a trial count for manual
        calibration."""
        self.assertIsNone(choices_with(speeds="normal")["slow_first"])
        manual = choices_with(calibration_type="manual")
        self.assertIsNone(manual["trial_count"])
        self.assertIsNone(manual["timing_preset"])

    def test_a_missing_or_unknown_setting_raises(self):
        """Catches a dropdown added or removed without updating CHOICE_KEYS,
        which would otherwise silently drop or invent a setting."""
        dropdowns = build_dropdowns([])
        with self.assertRaises(ValueError):
            collect_choices(dropdowns[:-1])
        with self.assertRaises(ValueError):
            collect_choices(dropdowns + [Dropdown("extra", "Extra", [("x", 1)])])

    def test_speed_options_match_what_the_order_builder_accepts(self):
        """Catches the menu offering a speeds value build_order rejects (a crash
        after Start) or build_order gaining an option the menu cannot select."""
        self.assertEqual(tuple(v for _, v in config.SPEED_OPTIONS), counterbalance.SPEED_CHOICES)

    def test_choices_feed_build_order(self):
        """Catches a key rename breaking the menu-to-counterbalance handoff."""
        for speeds, n in (("both", 4), ("normal", 2), ("slow", 2)):
            with self.subTest(speeds=speeds):
                c = choices_with(speeds=speeds)
                order = build_order(c["rest_first"], bool(c["slow_first"]), c["ujjayi_first"],
                                    c["speeds"])
                self.assertEqual(len([t for t in order if t["type"] == "condition"]), n)


class TestSetupProblem(unittest.TestCase):
    NORMAL_ONLY = {"normal": Timings(1.5, 2.5, 0.0, 0.0)}

    def loader(self, saved):
        return lambda name: saved

    def test_calibrating_needs_no_preset(self):
        self.assertIsNone(setup_problem(choices_with(calibration_type="tap"), self.loader({})))

    def test_saved_mode_without_any_preset_is_blocked(self):
        """Catches Start going ahead with nothing to pace from -- a crash after the
        participant is seated."""
        msg = setup_problem(choices_with(calibration_type="saved"), self.loader({}))
        self.assertIn("No saved timings", msg)

    def test_preset_missing_a_speed_the_session_uses_is_blocked(self):
        """Catches a both-speeds session starting from a normal-only preset and
        failing at the first slow condition."""
        c = choices_with(["n"], calibration_type="saved", timing_preset="n", speeds="both")
        self.assertIn("slow", setup_problem(c, self.loader(self.NORMAL_ONLY)))

    def test_preset_covering_the_speeds_used_is_accepted(self):
        """Catches the check demanding both speeds even for a one-speed session."""
        c = choices_with(["n"], calibration_type="saved", timing_preset="n", speeds="normal")
        self.assertIsNone(setup_problem(c, self.loader(self.NORMAL_ONLY)))

    def test_unreadable_preset_reports_why(self):
        def broken(name):
            raise presets.PresetError("n.json is not a timing preset.")
        c = choices_with(["n"], calibration_type="saved", timing_preset="n")
        self.assertIn("not a timing preset", setup_problem(c, broken))


class TestLayout(unittest.TestCase):
    def test_every_dropdown_and_its_label_fit_on_the_smallest_window(self):
        """Catches a dropdown or its label drawn off screen, or two overlapping,
        on the 1280x800 windowed size -- an unclickable setting."""
        dropdowns = build_dropdowns(["p"])
        start, top = layout(dropdowns, 1280, 800)
        label_space = 240 + 16
        for d in dropdowns:
            with self.subTest(dropdown=d.key):
                self.assertGreaterEqual(d.rect.left - label_space, 0)
                self.assertLessEqual(d.rect.right, 1280)
                self.assertGreaterEqual(top - 100, 0)  # room for the header
        rects = [d.rect for d in dropdowns]
        for i, a in enumerate(rects):
            for b in rects[i + 1:]:
                self.assertFalse(a.colliderect(b))
        self.assertLessEqual(start.bottom, 800 - 60)  # above the hint line


if __name__ == "__main__":
    unittest.main()
