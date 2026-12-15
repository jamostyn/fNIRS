"""Contracts for the app releasing the machine when a session is over.

The researcher's only signal that a session is finished is the app closing and
the terminal coming back. If main() never returns, they cannot tell a finished
session from a hung one -- and may kill the process, which is survivable only
because rows are flushed as they are written.
"""

import os
import time
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
# Audio too: pygame.init() brings up the mixer, which can block when
# several pygame processes initialise at once. Caused a real hang here.
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import breathing  # noqa: E402
import config  # noqa: E402
import experiment  # noqa: E402
import flower_game  # noqa: E402
import kind_screen  # noqa: E402
import main as main_mod  # noqa: E402
import presets  # noqa: E402
from counterbalance import build_order  # noqa: E402

CHOICES = {
    "rest_first": False,
    "speeds": "both",
    "slow_first": False,
    "ujjayi_first": False,
    "calibration_type": "tap",
    "trial_count": 2,
    "timing_preset": None,
    "voice_cues": False,
}
TINY = 0.02


class RecordingLogger:
    def __init__(self):
        self.main = []

    def log_main(self, event_type, condition="", phase="", value=""):
        self.main.append(event_type)

    def log_flower(self, *a, **k):
        pass


def fresh_screen():
    pygame.init()
    pygame.event.clear()
    return pygame.display.set_mode((1280, 800))


def run_fast_experiment(screen, logger, end_screen_s=0.0):
    """run_experiment with only the interactive waits stubbed."""
    real_cond, real_rest = breathing.run_condition, flower_game.run_rest

    def fast_cond(*a, **k):
        k["duration_s"] = TINY
        return real_cond(*a, **k)

    def fast_rest(*a, **k):
        k["duration_s"] = TINY
        return real_rest(*a, **k)

    order = build_order(
        CHOICES["rest_first"], CHOICES["slow_first"], CHOICES["ujjayi_first"]
    )
    with mock.patch.object(experiment, "wait_for_start", lambda *a, **k: None), \
         mock.patch.object(experiment, "tap_calibrate",
                           lambda s, p, l, speed, n: (0.2, 0.2, 0.0, 0.0)), \
         mock.patch.object(experiment, "run_condition", fast_cond), \
         mock.patch.object(experiment, "run_rest", fast_rest):
        experiment.run_experiment(
            screen, experiment_pause(screen), logger, order,
            CHOICES["calibration_type"], CHOICES["trial_count"],
            end_screen_s=end_screen_s,
        )


def experiment_pause(screen):
    from pause import PauseManager
    return PauseManager(screen, None)


def default_is_a_config_reference(func, param_name):
    """True if `param_name`'s default is written as a name, not a literal.

    Checked structurally with the AST because comparing values cannot tell
    `end_screen_s=END_SCREEN_DURATION_S` from `end_screen_s=5` -- they are equal.
    Only the source distinguishes a reference to config from a copy of it.
    """
    import ast
    import inspect
    import textwrap

    tree = ast.parse(textwrap.dedent(inspect.getsource(func)))
    fn = tree.body[0]
    args = fn.args
    positional = args.posonlyargs + args.args
    defaults = dict(zip([a.arg for a in positional[len(positional) - len(args.defaults):]],
                        args.defaults))
    defaults.update({a.arg: d for a, d in zip(args.kwonlyargs, args.kw_defaults) if d})
    node = defaults.get(param_name)
    if node is None:
        raise AssertionError(f"{func.__name__} has no default for {param_name}")
    return isinstance(node, (ast.Name, ast.Attribute))


class TestEndScreenDuration(unittest.TestCase):
    def test_default_comes_from_config(self):
        """Catches: the end-screen hold being hardcoded back into experiment.py,
        where it would be invisible in the session CSV header -- the project rule
        is that every tunable lives in config.py."""
        import inspect
        default = inspect.signature(experiment.run_experiment).parameters["end_screen_s"].default
        self.assertEqual(default, config.END_SCREEN_DURATION_S)

    def test_default_is_written_as_a_config_reference_not_a_literal(self):
        """Catches a literal sneaking back in as the default. Comparing values
        cannot see this -- `end_screen_s=5` equals END_SCREEN_DURATION_S today, so
        the check above passes while the single source of truth is already broken
        and the next edit to config.py silently stops taking effect."""
        self.assertTrue(
            default_is_a_config_reference(experiment.run_experiment, "end_screen_s"),
            "end_screen_s default must reference the config constant, not copy it",
        )

    def test_scene_duration_defaults_are_also_config_references(self):
        """Same rule for the trial durations, for the same reason."""
        for func, param in [(flower_game.run_rest, "duration_s"),
                            (breathing.run_condition, "duration_s")]:
            with self.subTest(func=func.__name__):
                self.assertTrue(default_is_a_config_reference(func, param))

    def test_hold_is_short_enough_to_read_as_finishing(self):
        """Catches: an end screen long enough that the researcher concludes the app
        has hung and kills it, instead of waiting for a clean exit."""
        self.assertGreater(config.END_SCREEN_DURATION_S, 0)
        self.assertLessEqual(config.END_SCREEN_DURATION_S, 30)

    def test_end_screen_actually_holds_for_the_duration_given(self):
        """Catches: the hold being skipped entirely, so 'Session complete' flashes
        past before the researcher can see it."""
        screen = fresh_screen()
        started = time.monotonic()
        run_fast_experiment(screen, RecordingLogger(), end_screen_s=0.3)
        self.assertGreaterEqual(time.monotonic() - started, 0.3)


class TestRunExperimentReturns(unittest.TestCase):
    def test_run_experiment_returns_after_the_last_trial(self):
        """Catches: a trailing wait-for-keypress or `while True` added after the
        final trial, which would leave the app on screen forever with the session
        already over."""
        screen = fresh_screen()
        logger = RecordingLogger()
        started = time.monotonic()
        run_fast_experiment(screen, logger)
        self.assertLess(time.monotonic() - started, 10)
        self.assertIn("experiment_end", logger.main)

    def test_quit_event_short_circuits_the_end_screen(self):
        """Catches: loss of the early-exit path, which is what lets a researcher
        close the app immediately instead of waiting out the hold.

        The trial scenes are stubbed rather than merely shortened: a real scene
        loop consumes the QUIT itself and aborts the session (see
        TestQuitDuringTrial), so the event would never reach the end screen.
        """
        screen = fresh_screen()
        order = build_order(False, False, False)
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        started = time.monotonic()
        with mock.patch.object(experiment, "wait_for_start", lambda *a, **k: None), \
             mock.patch.object(experiment, "tap_calibrate",
                               lambda s, p, l, speed, n: (0.2, 0.2, 0.0, 0.0)), \
             mock.patch.object(experiment, "run_condition", lambda *a, **k: None), \
             mock.patch.object(experiment, "run_rest", lambda *a, **k: None):
            experiment.run_experiment(
                screen, experiment_pause(screen), RecordingLogger(), order,
                "tap", 2, end_screen_s=30.0,
            )
        self.assertLess(time.monotonic() - started, 10)


class TestQuitDuringTrial(unittest.TestCase):
    def test_window_close_during_a_trial_aborts_the_session(self):
        """Documents and pins intended behaviour discovered while testing: a QUIT
        (window close) inside a running trial raises SystemExit immediately rather
        than finishing the protocol. Catches that path being swallowed, which would
        leave a researcher unable to abort a session by closing the window."""
        screen = fresh_screen()
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        with self.assertRaises(SystemExit):
            breathing.run_condition(
                screen, experiment_pause(screen), RecordingLogger(),
                "normal", "regular", TINY, TINY, 0.0, 0.0, duration_s=5.0,
            )
        self.addCleanup(pygame.init)


class TestMainReturns(unittest.TestCase):
    def test_main_returns_on_its_own_after_a_complete_session(self):
        """Catches the headline fault: main() not terminating, so the process keeps
        owning the terminal after the session is done and the researcher cannot
        tell finished from hung."""
        real_cond, real_rest = breathing.run_condition, flower_game.run_rest
        real_run_experiment = experiment.run_experiment

        def fast_cond(*a, **k):
            k["duration_s"] = TINY
            return real_cond(*a, **k)

        def fast_rest(*a, **k):
            k["duration_s"] = TINY
            return real_rest(*a, **k)

        def fast_run_experiment(*a, **k):
            k["end_screen_s"] = 0.0
            return real_run_experiment(*a, **k)

        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            started = time.monotonic()
            with mock.patch.object(main_mod, "run_menu", lambda s, place: dict(CHOICES)), \
                 mock.patch.object(kind_screen, "choose", lambda s, pilot, *a: pilot), \
                 mock.patch.object(main_mod, "OUTPUT_DIR", tmp), \
                 mock.patch.object(presets, "PRESET_DIR", tmp), \
                 mock.patch.object(main_mod, "run_experiment", fast_run_experiment), \
                 mock.patch.object(experiment, "wait_for_start", lambda *a, **k: None), \
                 mock.patch.object(experiment, "tap_calibrate",
                                   lambda s, p, l, speed, n: (0.2, 0.2, 0.0, 0.0)), \
                 mock.patch.object(experiment, "run_condition", fast_cond), \
                 mock.patch.object(experiment, "run_rest", fast_rest):
                main_mod.main()
            self.assertLess(time.monotonic() - started, 15)
            written = os.listdir(tmp)
        csvs = [f for f in written if f.endswith(".csv")]
        self.assertEqual(len(csvs), 2, f"expected two CSVs, got {written}")
        # The calibration just run was saved as a preset named after the session.
        participant = csvs[0].split("_")[0]
        self.assertIn(f"{participant}.json", written)
        # The events file the fNIRS merge reads is written as the session closes.
        self.assertIn(f"{participant}_events.tsv", written)

    def test_pygame_is_shut_down_when_main_returns(self):
        """Catches: removal of pygame.quit() from main()'s finally block, which on
        macOS can leave a fullscreen window owning the display after the session
        ends -- the researcher is left with a dead black screen."""
        real_cond, real_rest = breathing.run_condition, flower_game.run_rest
        real_run_experiment = experiment.run_experiment

        def fast_cond(*a, **k):
            k["duration_s"] = TINY
            return real_cond(*a, **k)

        def fast_rest(*a, **k):
            k["duration_s"] = TINY
            return real_rest(*a, **k)

        def fast_run_experiment(*a, **k):
            k["end_screen_s"] = 0.0
            return real_run_experiment(*a, **k)

        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(main_mod, "run_menu", lambda s, place: dict(CHOICES)), \
                 mock.patch.object(kind_screen, "choose", lambda s, pilot, *a: pilot), \
                 mock.patch.object(main_mod, "OUTPUT_DIR", tmp), \
                 mock.patch.object(presets, "PRESET_DIR", tmp), \
                 mock.patch.object(main_mod, "run_experiment", fast_run_experiment), \
                 mock.patch.object(experiment, "wait_for_start", lambda *a, **k: None), \
                 mock.patch.object(experiment, "tap_calibrate",
                                   lambda s, p, l, speed, n: (0.2, 0.2, 0.0, 0.0)), \
                 mock.patch.object(experiment, "run_condition", fast_cond), \
                 mock.patch.object(experiment, "run_rest", fast_rest):
                main_mod.main()
        self.addCleanup(pygame.init)
        self.assertFalse(pygame.display.get_init())


DRIVER = '''
import os, sys
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, {project!r})
os.chdir({outdir!r})
from unittest import mock
import pygame
import breathing, experiment, flower_game, kind_screen, presets, main as main_mod

TINY = 0.02
CHOICES = {{"rest_first": False, "speeds": "both", "slow_first": False,
           "ujjayi_first": False, "calibration_type": "tap", "trial_count": 2,
           "timing_preset": None, "voice_cues": False}}

real_cond, real_rest = breathing.run_condition, flower_game.run_rest
real_run_experiment = experiment.run_experiment

def fast_cond(*a, **k):
    k["duration_s"] = TINY
    return real_cond(*a, **k)

def fast_rest(*a, **k):
    k["duration_s"] = TINY
    return real_rest(*a, **k)

def fast_run_experiment(*a, **k):
    k["end_screen_s"] = 0.0
    return real_run_experiment(*a, **k)

def fake_menu(screen, place):
    # Queue the researcher SPACE from HERE, not before main(). main() runs its
    # own pygame.init() + set_mode, and re-initialising the display discards
    # anything already in the event queue -- posting earlier made this test
    # flaky (passed once, then hung). run_menu is the first thing main() calls
    # after the display exists (kind_screen.choose is stubbed), so the event survives from this point on.
    #
    # Exactly one SPACE is queued: tap mode has a single wait_for_start
    # ("Calibration complete"). wait_for_start is NOT stubbed, so any extra
    # blocking wait finds no keypress and hangs -- which the timeout catches.
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    return dict(CHOICES)

# No pygame.init() here on purpose: main() runs its own, and a second init of
# the audio subsystem can block outright when several pygame processes start at
# once. fake_menu posts the keypress once main() has the display up.

with mock.patch.object(main_mod, "run_menu", fake_menu), \\
     mock.patch.object(kind_screen, "choose", lambda s, pilot, *a: pilot), \\
     mock.patch.object(main_mod, "OUTPUT_DIR", {outdir!r}), \\
     mock.patch.object(presets, "PRESET_DIR", {outdir!r}), \\
     mock.patch.object(main_mod, "run_experiment", fast_run_experiment), \\
     mock.patch.object(experiment, "tap_calibrate",
                       lambda s, p, l, speed, n: (0.2, 0.2, 0.0, 0.0)), \\
     mock.patch.object(experiment, "run_condition", fast_cond), \\
     mock.patch.object(experiment, "run_rest", fast_rest):
    main_mod.main()

print("MAIN_RETURNED")
'''


class TestNoBlockingWaitSurvivesTheSession(unittest.TestCase):
    """Process-level guard. The in-process tests above stub wait_for_start, so a
    blocking wait added to the flow would call a no-op and pass unnoticed. Here
    wait_for_start runs for real and the whole thing is under a wall-clock
    timeout, so a hang is a failure instead of an invisible pass.
    """

    def test_session_completes_without_waiting_on_a_keypress_that_never_comes(self):
        """Catches the fault this module exists for and previously missed: a
        trailing wait_for_start (or any blocking loop) added after the final
        trial. The app would sit on screen with the session over, never releasing
        the terminal -- and with the double-click launcher, never closing its
        window. Confirmed by mutation: this test fails when such a wait is added,
        where the stubbed in-process tests do not."""
        import subprocess
        import sys
        import tempfile

        project = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as outdir:
            script = os.path.join(outdir, "driver.py")
            with open(script, "w") as fh:
                fh.write(DRIVER.format(project=project, outdir=outdir))
            try:
                proc = subprocess.run(
                    [sys.executable, script],
                    capture_output=True, text=True, timeout=60,
                    env={**os.environ, "SDL_VIDEODRIVER": "dummy",
                         "SDL_AUDIODRIVER": "dummy"},
                )
            except subprocess.TimeoutExpired:
                self.fail(
                    "main() did not return within 60s -- something in the session "
                    "flow is blocking on input that never arrives"
                )
            self.assertIn("MAIN_RETURNED", proc.stdout,
                          f"main() did not complete.\nstderr:\n{proc.stderr}")
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
