"""Contracts for the n-back task and the n-back + meditation protocol.

The n-back score is the study's outcome measure. A sequence with the wrong
number of targets, an accidental target, a mis-scored response or a trial
timed from the wrong moment would all produce plausible-looking numbers. The
trial loop is driven with scripted keypresses through its `poll` input.
"""

import os
import random
import statistics
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import config  # noqa: E402
import experiment  # noqa: E402
import launcher  # noqa: E402
import nback  # noqa: E402
import nback_protocol as protocol  # noqa: E402
import presets  # noqa: E402
from logger import Logger  # noqa: E402
from pause import PauseManager  # noqa: E402
from timings import Timings  # noqa: E402

J = pygame.event.Event(pygame.KEYDOWN, key=config.KEY_NBACK_MATCH)
F = pygame.event.Event(pygame.KEYDOWN, key=config.KEY_NBACK_NONMATCH)
SPACE = pygame.event.Event(pygame.KEYDOWN, key=config.KEY_START)


def screen():
    pygame.init()
    return pygame.display.set_mode((320, 240))


def record(is_target, response, rt_ms=400.0, paused=False):
    return {"is_target": is_target, "response": response, "rt_ms": rt_ms if response else None,
            "paused": paused, "correct": nback.is_correct(is_target, response)}
from tests.devmode import dev_on  # noqa: E402


class TestSequences(unittest.TestCase):
    def test_protocol_gives_six_minutes_and_sixty_targets(self):
        """Catches the test silently shrinking or growing -- the 6-minute length
        is what the precision estimate (about +/-4.5 points) rests on."""
        trial_time = config.NBACK_BLOCKS * config.NBACK_TRIALS_PER_BLOCK * config.NBACK_TRIAL_S
        self.assertEqual(trial_time, 360)
        test = nback.make_test(1)
        self.assertEqual(sum(t for b in test for _, t in b), 60)

    def test_every_block_has_exactly_its_targets(self):
        for n in config.NBACK_LEVELS:
            for seed in range(50):
                for block in nback.make_test(seed, n=n):
                    self.assertEqual(sum(t for _, t in block), config.NBACK_TARGETS_PER_BLOCK)

    def test_targets_are_exactly_the_letters_repeated_n_back(self):
        """Catches an accidental target (a non-target that happens to match) or
        a target flag on a letter that does not match -- either mis-scores a
        correct response -- at every level offered."""
        for n in config.NBACK_LEVELS:
            for seed in range(50):
                for block in nback.make_test(seed, n=n):
                    for i, (letter, is_target) in enumerate(block):
                        repeats = i >= n and block[i - n][0] == letter
                        self.assertEqual(repeats, is_target, f"{n}-back seed {seed} trial {i}")

    def test_targets_can_fall_on_the_first_possible_trial(self):
        """Catches a level's earliest target position being fixed for 2-back: at
        1-back the second letter could then never match, a pattern a participant
        could learn."""
        for n in config.NBACK_LEVELS:
            earliest = min(i for seed in range(200) for block in nback.make_test(seed, n=n)
                           for i, (_, is_target) in enumerate(block) if is_target)
            self.assertEqual(earliest, n)

    def test_target_runs_stay_limited_at_one_back(self):
        """Catches 1-back blocks degenerating into one letter repeated: at
        1-back a run of targets is literally AAAA."""
        for seed in range(50):
            for block in nback.make_test(seed, n=1):
                targets = [i for i, (_, t) in enumerate(block) if t]
                self.assertLessEqual(nback.longest_run(targets), config.NBACK_MAX_TARGET_RUN)

    def test_instructions_describe_the_level_being_run(self):
        """Catches a 1-back participant being told to compare two letters back:
        they would do the wrong task for the whole session."""
        self.assertIn("the one just before it.", nback.instructions(1)[1])
        self.assertNotIn("2 letters", " ".join(nback.instructions(1)))
        self.assertIn("the one 2 letters before.", nback.instructions(2)[1])

    def test_no_more_than_two_targets_in_a_row(self):
        """Catches runs of targets turning the task into an easy ABABA pattern."""
        for seed in range(200):
            for block in nback.make_test(seed):
                run = nback.longest_run([i for i, (_, t) in enumerate(block) if t])
                self.assertLessEqual(run, config.NBACK_MAX_TARGET_RUN)

    def test_only_allowed_letters_appear(self):
        letters = {l for b in nback.make_test(3) for l, _ in b}
        self.assertTrue(letters <= set(config.NBACK_LETTERS))

    def test_same_seed_same_sequence_and_different_seeds_differ(self):
        """Catches sequences that cannot be reproduced from the logged seed, or a
        post-test that repeats the pre-test's letters (a memory confound)."""
        self.assertEqual(nback.make_test(5), nback.make_test(5))
        self.assertNotEqual(nback.make_test(5), nback.make_test(6))

    def test_impossible_target_count_is_refused(self):
        with self.assertRaises(ValueError):
            nback.make_block(random.Random(0), trials=5, targets=4)


class TestScoring(unittest.TestCase):
    def test_correctness_rule(self):
        """Catches the match/no-match keys being scored backwards."""
        self.assertTrue(nback.is_correct(True, nback.MATCH))
        self.assertTrue(nback.is_correct(False, nback.NONMATCH))
        self.assertFalse(nback.is_correct(True, nback.NONMATCH))
        self.assertFalse(nback.is_correct(False, nback.MATCH))
        self.assertFalse(nback.is_correct(True, None))

    def test_dprime_uses_the_log_linear_correction(self):
        """Catches the correction being dropped or applied wrongly. Expected value
        computed here from the textbook formula, not by the code under test."""
        z = statistics.NormalDist().inv_cdf
        expected = z((50 + 0.5) / (60 + 1)) - z((10 + 0.5) / (120 + 1))
        self.assertAlmostEqual(nback.dprime(50, 60, 10, 120), expected, places=12)

    def test_perfect_performance_gives_a_finite_dprime(self):
        """Catches an infinite or crashing d-prime for a participant at ceiling,
        which is common on 2-back in healthy adults."""
        d = nback.dprime(60, 60, 0, 120)
        self.assertTrue(0 < d < 10)

    def test_chance_performance_gives_zero_dprime(self):
        self.assertAlmostEqual(nback.dprime(30, 60, 60, 120), 0.0, places=6)

    def test_summary_counts_every_outcome(self):
        """Catches outcomes being miscounted -- e.g. a no-response on a target
        counted as a correct rejection."""
        trials = [record(True, "match"), record(True, "nonmatch"), record(True, None),
                  record(False, "match"), record(False, "nonmatch"), record(False, None)]
        s = nback.summarize(trials)
        self.assertEqual((s["hits"], s["misses"], s["false_alarms"], s["correct_rejections"],
                          s["omissions"]), (1, 2, 1, 1, 2))
        self.assertAlmostEqual(s["hit_rate"], 1 / 3)
        self.assertAlmostEqual(s["false_alarm_rate"], 1 / 3)
        self.assertAlmostEqual(s["accuracy"], 2 / 6)

    def test_paused_trials_are_excluded_entirely(self):
        """Catches a trial interrupted by a researcher pause being scored, with a
        reaction time that includes the pause."""
        trials = [record(True, "match", 400), record(True, "match", 9999, paused=True)]
        s = nback.summarize(trials)
        self.assertEqual((s["trials"], s["excluded_paused"], s["hits"]), (1, 1, 1))
        self.assertEqual(s["mean_rt_correct_ms"], 400)

    def test_mean_reaction_time_uses_correct_trials_only(self):
        trials = [record(True, "match", 400), record(False, "nonmatch", 600),
                  record(True, "nonmatch", 50)]
        self.assertEqual(nback.summarize(trials)["mean_rt_correct_ms"], 500)


class TestTrialLoop(unittest.TestCase):
    """Real trial loops, each run once (a block of 4 trials takes 0.3 s) and looked at from several sides."""
    BLOCK = [("A", False), ("B", False), ("A", True), ("C", False)]

    @classmethod
    def run_block(cls, poll, **kw):
        s = screen()
        return nback.run_block(s, PauseManager(s, None), cls.BLOCK, test="t", block_index=0,
                               poll=poll, trial_s=0.08, stimulus_s=0.02, **kw)

    @classmethod
    def setUpClass(cls):
        cls.rows = []

        class Table:
            def write(self, **fields):
                cls.rows.append(fields)
        started = time.monotonic()
        cls.j = cls.run_block(lambda: [J], table=Table())
        cls.j_took = time.monotonic() - started
        cls.f = cls.run_block(lambda: [F])
        cls.none = cls.run_block(lambda: [])
        cls.both = cls.run_block(lambda: [J, F])

    def test_j_means_match_and_f_means_no_match(self):
        """Catches the response keys being swapped -- every answer would be scored
        as its opposite."""
        self.assertEqual({r["response"] for r in self.j}, {nback.MATCH})
        self.assertEqual({r["response"] for r in self.f}, {nback.NONMATCH})

    def test_only_the_first_response_in_a_trial_counts(self):
        """Catches a participant's correction (or a double press) overwriting
        their first answer and its reaction time."""
        self.assertTrue(all(r["response"] == nback.MATCH for r in self.both))

    def test_no_key_is_an_omission_and_wrong(self):
        self.assertTrue(all(r["response"] is None and not r["correct"] for r in self.none))

    def test_scored_timed_and_written_to_the_table(self):
        """Catches wrong scoring against the block sequence, a trial ending on the
        first keypress (a fast participant would see letters at a different pace),
        a reaction time outside its trial, or a trial missing from the table."""
        self.assertEqual([r["correct"] for r in self.j], [False, False, True, False])
        self.assertGreaterEqual(self.j_took, 4 * 0.08)
        self.assertTrue(all(0 <= r["rt_ms"] < 80 for r in self.j))
        self.assertEqual(len(self.rows), 4)
        self.assertEqual(set(self.rows[0]), set(nback.TABLE_COLUMNS))

    def test_a_researcher_pause_marks_the_trial(self):
        """Catches a paused trial being kept as a normal trial."""
        calls = {"n": 0}

        def poll():
            calls["n"] += 1
            if calls["n"] == 1:
                pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=config.KEY_PAUSE))
                return [pygame.event.Event(pygame.KEYDOWN, key=config.KEY_PAUSE)]
            return [J]
        records = self.run_block(poll)
        self.assertTrue(records[0]["paused"])
        self.assertFalse(any(r["paused"] for r in records[1:]))

    def test_escape_quits(self):
        with self.assertRaises(SystemExit):
            self.run_block(lambda: [pygame.event.Event(pygame.KEYDOWN, key=config.KEY_QUIT)])


class Log:
    def __init__(self):
        self.rows = []

    def log_main(self, event_type, condition="", phase="", value=""):
        self.rows.append((event_type, condition, value))

    def events(self):
        return [r[0] for r in self.rows]


class TestRunTest(unittest.TestCase):
    def test_blocks_rests_and_summary(self):
        """Catches a missing block, a rest after the last block (dead time), or a
        test that is never scored in the log."""
        s, log, rests = screen(), Log(), []
        with mock.patch.object(nback, "show_fixation", lambda *a, **k: rests.append(1)):
            nback.run_test(s, PauseManager(s, None), log, None, "pre", 9, poll=lambda: [J],
                           blocks=3, trials=6, targets=2, trial_s=0.02, stimulus_s=0.01, rest_s=1)
        self.assertEqual(log.events().count("nback_block_start"), 3)
        self.assertEqual(len(rests), 2)
        self.assertEqual(log.events()[-2:], ["nback_summary", "nback_test_end"])
        self.assertIn("test=pre", log.rows[-2][2])


class TestRunTestLevel(unittest.TestCase):
    def test_a_1_back_test_runs_1_back_sequences_and_says_so(self):
        """Catches the level being dropped between the setup screen and the
        trials: a session labelled 1-back but running 2-back sequences, or the
        reverse, reads as plausible data."""
        s, log, rows = screen(), Log(), []
        table = mock.Mock(write=lambda **k: rows.append(k))
        nback.run_test(s, PauseManager(s, None), log, table, "pre", 9, n=1, poll=lambda: [J],
                       blocks=1, trials=6, targets=2, trial_s=0.02, stimulus_s=0.01, rest_s=0)
        self.assertEqual({r["n"] for r in rows}, {1})
        for before, row in zip(rows, rows[1:]):
            self.assertEqual(row["is_target"], row["letter"] == before["letter"])
        self.assertIn("n=1", log.rows[0][2])


class TestProtocol(unittest.TestCase):
    TIMINGS = (3.0, 4.0, 0.5, 0.0)

    def drive(self, **kw):
        s, log, calls = screen(), Log(), []
        self.levels, self.shown, self.practice = [], [], None

        def fake_calibrate(screen_, pause_, logger_, speed):
            calls.append(("calibrate", speed))
            return self.TIMINGS

        def fake_block(*a, **k):
            calls.append(("block", k["test"], k.get("feedback", False)))
            self.levels.append(k["n"])
            self.practice = a[2]
            return [record(True, "match")]

        def fake_test(screen_, pause_, logger_, table, test, seed, **k):
            calls.append(("test", test, seed))
            self.levels.append(k["n"])

        def fake_condition(screen_, pause_, logger_, speed, technique, *t, duration_s, voice):
            calls.append(("meditate", speed, technique, t, duration_s, voice))

        def fake_demographics(screen_, logger_, poll):
            calls.append(("demographics",))

        with mock.patch.object(protocol, "calibrate", fake_calibrate), \
             mock.patch.object(protocol.nback, "run_block", fake_block), \
             mock.patch.object(protocol.nback, "run_test", fake_test), \
             mock.patch.object(protocol.nback, "show_instructions",
                               lambda s_, lines, **k: self.shown.append(lines)), \
             mock.patch.object(protocol, "run_condition", fake_condition), \
             mock.patch.object(protocol.demographics, "run_questionnaire", fake_demographics), \
             mock.patch.object(experiment, "wait_for_start", lambda *a, **k: None), \
             mock.patch.object(experiment, "show_end_screen", lambda *a, **k: None):
            protocol.run_protocol(s, mock.MagicMock(), log, None, "ujjayi", 100, **kw)
        return calls, log

    @staticmethod
    def first(calls, name):
        return next(c for c in calls if c[0] == name)

    def test_phases_run_in_the_specified_order(self):
        """Catches the protocol order drifting from practice -> test 1 -> calibrate
        -> meditation -> test 2 -> demographics. Calibrating before test 1 would
        put paced breathing ahead of the baseline test."""
        calls, _ = self.drive(voice="v")
        self.assertEqual([c[0] for c in calls],
                         ["block", "test", "calibrate", "meditate", "test", "demographics"])

    def test_breath_is_calibrated_and_paced_as_the_slow_breath(self):
        calls, _ = self.drive()
        self.assertEqual(self.first(calls, "calibrate"), ("calibrate", "slow"))
        self.assertEqual(self.first(calls, "meditate")[1:4], ("slow", "ujjayi", self.TIMINGS))

    def test_meditation_lasts_ten_minutes(self):
        """Catches the meditation running the 3-minute condition length or a test
        override leaking into production."""
        calls, _ = self.drive()
        self.assertEqual(self.first(calls, "meditate")[4], 600)
        self.assertEqual(config.MEDITATION_DURATION_S, 600)

    def test_voice_cues_reach_the_meditation(self):
        calls, _ = self.drive(voice="v")
        self.assertEqual(self.first(calls, "meditate")[5], "v")

    def test_practice_gives_feedback_and_tests_use_different_sequences(self):
        """Catches feedback missing from practice, or test 2 reusing test 1's
        letters (participants could remember the sequence)."""
        calls, _ = self.drive()
        self.assertEqual(self.first(calls, "block"), ("block", "practice", True))
        tests = [c[1:] for c in calls if c[0] == "test"]
        self.assertEqual(tests, [("pre", 100), ("post", 101)])

    def test_practice_is_logged_as_a_closed_epoch(self):
        """Catches the practice end going unlogged: the events file and the fNIRS
        merge would stretch practice to the end of the session."""
        _, log = self.drive()
        events = log.events()
        self.assertLess(events.index("nback_practice_start"), events.index("nback_practice_end"))
        self.assertLess(events.index("nback_practice_end"), events.index("meditation_start"))

    def test_chosen_level_reaches_practice_and_both_tests(self):
        """Catches practising one level and testing another, or test 2 running a
        different level from test 1 (the pre/post contrast would be meaningless)."""
        self.drive(n=1)
        self.assertEqual(self.levels, [1, 1, 1])
        letters = [letter for letter, _ in self.practice]
        for i, (letter, is_target) in enumerate(self.practice):
            self.assertEqual(is_target, i >= 1 and letters[i - 1] == letter)

    def test_every_rules_screen_states_the_chosen_level(self):
        self.drive(n=1)
        rules = [lines for lines in self.shown if any("SAME" in line for line in lines)]
        self.assertEqual(len(rules), 3)
        for lines in rules:
            self.assertIn(nback.instructions(1)[1], lines)
        self.assertEqual([lines[0] for lines in rules[1:]],
                         ["1-back test - part 1", "1-back test - part 2"])

    def test_practice_can_be_turned_off(self):
        calls, _ = self.drive(practice_trials=0)
        self.assertNotIn("block", [c[0] for c in calls])

    def test_practice_keeps_the_tests_target_rate(self):
        self.assertEqual(protocol.practice_size(15), (15, config.NBACK_TARGETS_PER_BLOCK))
        self.assertEqual(protocol.practice_size(30), (30, 2 * config.NBACK_TARGETS_PER_BLOCK))

    def test_calibration_is_handed_to_the_save_callback(self):
        got = []
        self.drive(on_calibrated=got.append)
        self.assertEqual(got, [{"slow": Timings(*self.TIMINGS)}])


class TestProtocolEntry(unittest.TestCase):
    def test_a_session_writes_main_and_nback_files_and_saves_the_preset(self):
        """Catches the trial-by-trial file not being created, or the session going
        somewhere other than the data folder, or the calibration not being saved."""
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(protocol, "OUTPUT_DIR", tmp), \
             mock.patch.object(presets, "PRESET_DIR", tmp), \
             mock.patch.object(protocol.kind_screen, "choose", lambda s, pilot, *a: pilot), \
             mock.patch.object(protocol, "run_dropdown_screen",
                               lambda *a, **k: {"nback_n": 1, "technique": "regular",
                                                "voice_cues": False}), \
             mock.patch.object(protocol, "calibrate", lambda *a: (3.0, 4.0, 0.0, 0.0)), \
             mock.patch.object(experiment, "wait_for_start", lambda *a, **k: None), \
             mock.patch.object(protocol.nback, "show_instructions", lambda *a, **k: None), \
             mock.patch.object(protocol.nback, "run_block", lambda *a, **k: [record(True, "match")]), \
             mock.patch.object(protocol.nback, "run_test", lambda *a, **k: None), \
             mock.patch.object(protocol, "run_condition", lambda *a, **k: None), \
             mock.patch.object(protocol.demographics, "run_questionnaire", lambda *a, **k: {}), \
             mock.patch.object(experiment, "show_end_screen", lambda *a, **k: None):
            self.assertEqual(protocol.main(), 0)
            files = os.listdir(tmp)
            main_csv = next(f for f in files if f.endswith("_main.csv"))
            with open(os.path.join(tmp, main_csv)) as fh:
                header = fh.read()
        stems = {f.rsplit("_", 1)[-1] for f in files if f.endswith(".csv")}
        self.assertEqual(stems, {"main.csv", "flowers.csv", "nback.csv"})
        self.assertEqual(len([f for f in files if f.endswith("_events.tsv")]), 1)
        # The header says which level ran, and nothing in it claims a fixed one.
        self.assertIn("# nback_n,1\n", header)
        self.assertNotIn("# NBACK_N,", header)
        self.assertEqual(len([f for f in files if f.endswith(".json")]), 1)

    def test_header_records_the_protocol_and_seed(self):
        meta = protocol.metadata({"nback_n": 1, "technique": "ujjayi", "voice_cues": True},
                                 "2026", 42, protocol.session_kind.pilot("data"), (1440, 900))
        self.assertEqual((meta["mode"], meta["nback_seed"], meta["technique"], meta["nback_n"]),
                         ("nback_meditation", 42, "ujjayi", 1))

    def test_the_chosen_level_is_the_one_that_runs(self):
        """Catches the setup screen's choice being ignored, so every session
        silently ran the default level."""
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(protocol, "OUTPUT_DIR", tmp), \
             mock.patch.object(protocol.kind_screen, "choose", lambda s, pilot, *a: pilot), \
             mock.patch.object(protocol, "run_dropdown_screen",
                               lambda *a, **k: {"nback_n": 1, "technique": "regular",
                                                "voice_cues": False}), \
             mock.patch.object(protocol, "run_protocol") as run:
            protocol.main()
        self.assertEqual(run.call_args.kwargs["n"], 1)

    def test_setup_offers_each_level_and_starts_on_2_back(self):
        """Catches the 2-back study quietly becoming 1-back because the new
        option became the default."""
        task = next(d for d in protocol.build_dropdowns() if d.key == "nback_n")
        self.assertEqual([v for _, v in task.options], [1, 2])
        self.assertEqual([t for t, _ in task.options], ["1-back", "2-back"])
        self.assertEqual(task.value, 2)

    @dev_on   # spoken cues are a dev feature
    def test_voice_cues_are_on_by_default_for_the_meditation(self):
        """Catches the spoken breathing instructions defaulting to off, so the
        meditation would run silent unless the researcher remembered to switch
        them on."""
        choices = {d.key: d.value for d in protocol.build_dropdowns()}
        self.assertIs(choices["voice_cues"], True)

    def test_setup_offers_exactly_its_settings(self):
        released = [k for k in protocol.CHOICE_KEYS if k != "voice_cues"]
        self.assertEqual([d.key for d in protocol.build_dropdowns()], released)
        with dev_on:
            self.assertEqual([d.key for d in protocol.build_dropdowns()], protocol.CHOICE_KEYS)

    def test_start_menu_launches_the_protocol(self):
        self.assertEqual(launcher.nback_command(python="/py"),
                         ["/py", os.path.join(launcher.PROJECT_DIR, "nback_protocol.py")])


class TestExtraTable(unittest.TestCase):
    def test_table_shares_the_session_clock_and_columns(self):
        """Catches the trial file using its own clock, so its rows could not be
        lined up with the main file's events."""
        with tempfile.TemporaryDirectory() as tmp:
            log = Logger("X", {}, output_dir=tmp)
            table = log.open_table("nback", ["a", "b"])
            time.sleep(0.05)  # a real gap, so a clock stuck at zero cannot pass
            log.log_main("before")
            table.write(a=1, b=2)
            log.close()
            main_rows = open(os.path.join(tmp, "X_main.csv")).read().splitlines()
            rows = open(os.path.join(tmp, "X_nback.csv")).read().splitlines()
        self.assertEqual(rows[2], "timestamp_iso,elapsed_s,a,b")
        before = float(main_rows[-1].split(",")[1])
        self.assertGreaterEqual(before, 0.05)
        self.assertGreaterEqual(float(rows[3].split(",")[1]), before)
        self.assertTrue(rows[3].endswith(",1,2"))

    def test_unknown_column_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Logger("X", {}, output_dir=tmp)
            table = log.open_table("nback", ["a"])
            with self.assertRaises(KeyError):
                table.write(zzz=1)
            log.close()


if __name__ == "__main__":
    unittest.main()
