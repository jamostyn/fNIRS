"""Contracts for running as the packaged Mac app (tools/build_app.sh).

The app cannot be built in the suite (it takes over a minute), so these pin
the parts that decide whether a built app works: which program each menu
button starts, where data is written, and what the build recipe bundles.
The build script itself runs app_check on every build.
"""

import importlib
import io
import os
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest import mock

import app_check
import app_main
import app_paths
import launcher
import presets

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = "/Applications/fNIRS Experiment.app/Contents/MacOS/fNIRS Experiment"


class TestMenuInsideTheApp(unittest.TestCase):
    def test_each_button_runs_the_app_itself_with_its_program(self):
        """Catches the packaged menu trying to run a .py file with an
        interpreter: neither exists inside the app, so every button would fail."""
        self.assertEqual(launcher.experiment_command(python=APP, frozen=True),
                         [APP, "--program", "experiment"])
        self.assertEqual(launcher.nback_command(python=APP, frozen=True),
                         [APP, "--program", "nback"])

    def test_every_program_the_menu_can_start_exists_and_is_the_right_one(self):
        """Catches a menu button naming a program the app does not know, or
        one mapped to the wrong code (the n-back button opening the breathing
        study)."""
        expected = {"experiment": "main", "nback": "nback_protocol"}
        commands = [launcher.experiment_command(python=APP, frozen=True),
                    launcher.nback_command(python=APP, frozen=True)]
        for command in commands:
            self.assertEqual(app_main.PROGRAMS[command[2]], expected[command[2]])

    def test_the_released_app_has_no_dev_program(self):
        """Catches a dev program (viewer, quick test...) in the app: released mode
        is the experiment itself (dev_mode.py)."""
        self.assertEqual(set(app_main.PROGRAMS), {"menu", "experiment", "nback", "check"})

    def test_children_run_in_the_data_folder(self):
        """Catches children started in the code's folder: inside the app that
        is the app itself, which cannot be written to."""
        spawn = mock.Mock(return_value=mock.Mock(poll=lambda: None))
        with mock.patch.object(launcher, "WORK_DIR", "/data/home"):
            launcher.Child("x", ["cmd"], spawn=spawn)
        self.assertEqual(spawn.call_args.kwargs["cwd"], "/data/home")


class TestDispatch(unittest.TestCase):
    def run_program(self, argv):
        called = {}

        def fake_import(name):
            def fake_main():
                called.update(module=name, argv=list(sys.argv[1:]))
                return None
            return mock.Mock(main=fake_main)
        with mock.patch.object(app_main.importlib, "import_module", fake_import), \
             mock.patch.object(sys, "argv", ["app"]):
            code = app_main.run(argv)
        return code, called

    def test_no_arguments_opens_the_start_menu(self):
        self.assertEqual(self.run_program([]), (0, {"module": "launcher", "argv": []}))

    def test_a_program_gets_its_own_arguments(self):
        """Catches the settings file or recording path not reaching the program
        (it reads them from sys.argv, as when run from source)."""
        self.assertEqual(self.run_program(["--program", "nback", "/d/x.txt"]),
                         (0, {"module": "nback_protocol", "argv": ["/d/x.txt"]}))

    def test_an_unknown_program_is_refused_with_usage(self):
        with redirect_stderr(io.StringIO()) as err:
            code, called = self.run_program(["--program", "nope"])
        self.assertEqual((code, called), (2, {}))
        self.assertIn("Usage", err.getvalue())

    def test_a_programs_exit_code_is_passed_on(self):
        with mock.patch.object(app_main.importlib, "import_module",
                               lambda name: mock.Mock(main=lambda: 3)):
            self.assertEqual(app_main.run(["--program", "check"]), 3)


class TestDataLocation(unittest.TestCase):
    def test_from_source_data_stays_in_the_project(self):
        self.assertEqual(app_paths.home_dir(frozen=False), PROJECT)
        self.assertEqual(presets.PRESET_DIR, os.path.join(PROJECT, "data", "timing_presets"))
        self.assertEqual(launcher.WORK_DIR, PROJECT)

    def test_in_the_app_data_goes_to_a_folder_in_home(self):
        """Catches the app saving inside itself, or somewhere (Documents,
        Desktop) where macOS stops the first save to ask permission."""
        with mock.patch.dict(os.environ, {"HOME": "/Users/someone"}):
            self.assertEqual(app_paths.home_dir(frozen=True), "/Users/someone/fNIRS Experiment")

    def test_the_app_knows_it_is_the_app(self):
        """Catches the packaged app failing to recognise itself: it would then
        treat its own insides as the project folder and save data there."""
        self.addCleanup(importlib.reload, app_paths)
        with mock.patch.object(sys, "frozen", True, create=True):
            importlib.reload(app_paths)
            self.assertTrue(app_paths.FROZEN)
        importlib.reload(app_paths)
        self.assertFalse(app_paths.FROZEN)

    def test_saved_timings_follow_the_data_folder(self):
        """Catches saved timings being kept beside the code, which inside the
        app means writing into the app."""
        self.addCleanup(importlib.reload, presets)
        with mock.patch.object(app_paths, "home_dir", lambda frozen=None: "/Users/someone/fNIRS Experiment"):
            importlib.reload(presets)
            self.assertEqual(presets.PRESET_DIR, "/Users/someone/fNIRS Experiment/data/timing_presets")

    def test_the_app_starts_in_its_data_folder(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"HOME": tmp}):
            here = os.getcwd()
            self.addCleanup(os.chdir, here)
            with mock.patch.object(app_paths, "FROZEN", True):
                self.assertTrue(app_main.enter_home())
            self.assertEqual(os.path.realpath(os.getcwd()),
                             os.path.realpath(os.path.join(tmp, "fNIRS Experiment")))

    def test_an_unusable_data_folder_is_reported_not_crashed(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"HOME": tmp}):
            open(os.path.join(tmp, "fNIRS Experiment"), "w").close()  # a file where the folder goes
            with mock.patch.object(app_paths, "FROZEN", True), \
                 redirect_stderr(io.StringIO()) as err:
                self.assertFalse(app_main.enter_home())
        self.assertIn("Cannot use the data folder", err.getvalue())


class TestBuildRecipe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        captured = {}

        def keep(kind):
            def build(*args, **kwargs):
                captured[kind] = (args, kwargs)
                return mock.Mock(name=kind)
            return build
        names = ("Analysis", "PYZ", "EXE", "COLLECT", "BUNDLE")
        cls.spec = runpy.run_path(
            os.path.join(PROJECT, "tools", "fnirs_experiment.spec"),
            init_globals={"SPECPATH": os.path.join(PROJECT, "tools"),
                          **{n: keep(n) for n in names}})
        cls.captured = captured

    def test_every_program_is_bundled(self):
        """Catches a program the app can be asked to run being left out of the
        app: its menu button would fail only on the study machine."""
        hidden = self.captured["Analysis"][1]["hiddenimports"]
        for module in app_main.PROGRAMS.values():
            self.assertIn(module, hidden)

    def test_the_app_holds_no_dev_part_and_no_analysis_library(self):
        """Catches the dev parts (dev_only/: analysis, voice clips, quick test) or the libraries
        they need getting into the released app (dev_mode.py)."""
        kwargs = self.captured["Analysis"][1]
        for name in ("dev_only", "numpy", "scipy", "pandas", "matplotlib"):
            self.assertIn(name, kwargs["excludes"])
        # only the licence notices travel as data
        self.assertEqual([dest for _, dest in kwargs["datas"] if not dest.startswith("notices")], [])
        for module in kwargs["hiddenimports"]:
            self.assertFalse(module.startswith("dev_only"), module)

    def test_the_app_starts_at_app_main(self):
        self.assertEqual(self.captured["Analysis"][0][0],
                         [os.path.join(PROJECT, "app_main.py")])


class TestSelfCheck(unittest.TestCase):
    def test_passes_from_source(self):
        """Catches the self-check itself being broken, which would fail every
        build -- or worse, pass one that is broken."""
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(app_paths, "home_dir", lambda frozen=None: tmp), \
             mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            code = app_check.main()
            saved_to = os.listdir(tmp)
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("All checks passed.", out.getvalue())
        self.assertEqual(saved_to, ["data"])  # the test save went to the data folder, then was removed

    def test_covers_everything_a_session_needs(self):
        """Catches a check being dropped, so a broken part ships unnoticed."""
        self.assertEqual([label for label, _ in app_check.CHECKS],
                         ["Task code", "Display and fonts", "Start menu (Tk)", "Data folder"])
        self.assertEqual([label for label, _ in app_check.DEV_CHECKS], ["Voice cues", "Analysis libraries"])

    def test_refuses_a_data_folder_inside_the_app(self):
        """Catches the last line of defence missing: if the app ever pointed its
        data at its own insides, the self-check run by every build must fail."""
        exe = "/Applications/X.app/Contents/MacOS/X"
        with mock.patch.object(sys, "frozen", True, create=True), \
             mock.patch.object(sys, "executable", exe), \
             mock.patch.object(app_paths, "home_dir", lambda frozen=None: "/Applications/X.app/Contents/Frameworks"), \
             self.assertRaisesRegex(RuntimeError, "inside the app"):
            app_check.check_data_folder()

    def test_a_failing_check_fails_the_run(self):
        def broken():
            raise RuntimeError("no clips")
        with mock.patch.object(app_check, "CHECKS", [("Voice cues", broken)]), \
             mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(app_check.main(), 1)
        self.assertIn("FAIL  Voice cues: RuntimeError: no clips", out.getvalue())


if __name__ == "__main__":
    unittest.main()
