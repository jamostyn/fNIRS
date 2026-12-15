"""Contracts for the start menu and for keeping the analysis apart from the task.

The menu's job is to start the right program in the right folder. Starting the
experiment from the wrong folder writes session data to the wrong place,
silently, because the output path is relative.
"""

import ast
import os
import unittest
from unittest import mock

import launcher

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPERIMENT_MODULES = ["main", "config", "menu", "counterbalance", "calibration",
                      "tap_calibration", "breathing", "flower_game", "experiment",
                      "pause", "logger", "nback", "nback_protocol",
                      "demographics", "kind_screen"]
# Pure-Python modules both halves use. Standard library only.
SHARED_MODULES = ["timings", "presets", "session_log", "nback_scoring", "app_paths",
                  "study_folder", "session_files", "session_kind", "share_session", "safe_paths", "shared_parts"]
SCIENTIFIC = {"dev_only", "numpy", "scipy", "pandas", "matplotlib"}


def read(path):
    with open(path) as fh:
        return fh.read()


def imported_names(path, top_level_only=False):
    tree = ast.parse(read(path))
    names = set()
    for node in (tree.body if top_level_only else ast.walk(tree)):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


class FakeProcess:
    def __init__(self, code, stderr_file, message=""):
        self._code = code
        stderr_file.write(message)
        stderr_file.flush()

    def poll(self):
        return self._code


class TestCommands(unittest.TestCase):
    def test_experiment_runs_main_py_from_the_project(self):
        """Catches the menu starting something other than the tested entry point."""
        cmd = launcher.experiment_command(python="/py")
        self.assertEqual(cmd, ["/py", os.path.join(PROJECT, "main.py")])

    def test_viewer_runs_as_a_module_with_the_chosen_file(self):
        """Catches the chosen file being dropped or the viewer started as a loose
        script, where its `analysis` imports would fail."""
        self.assertEqual(launcher.viewer_command("/d/x.txt", python="/py"),
                         ["/py", "-m", "dev_only.analysis.viewer", "/d/x.txt"])

    def test_pipeline_runs_as_a_module_with_session_then_recording(self):
        """Catches the two chosen files swapped (the session read as Oxysoft
        data) or the pipeline started as a loose script."""
        self.assertEqual(launcher.pipeline_command("/d/s_main.csv", "/d/r.txt", python="/py"),
                         ["/py", "-m", "dev_only.analysis.pipeline_viewer", "/d/s_main.csv", "/d/r.txt"])

    def test_file_pickers_only_filter_on_plain_extensions(self):
        """Catches a pattern like "*_main.csv": macOS knows no such file type
        and Tk kills the menu when the picker opens (happened 2026-12-08)."""
        filters = [v for k, v in vars(launcher).items() if k.endswith("_FILETYPES")]
        self.assertGreaterEqual(len(filters), 2)
        for label, pattern in (pair for f in filters for pair in f):
            self.assertRegex(pattern, r"^\*(\.[A-Za-z0-9]+)?$", label)

    def test_children_start_in_the_project_folder(self):
        """Catches a child started in whatever folder the menu was launched from:
        the experiment writes to the relative path `data`, so its session files
        would land somewhere else with no warning."""
        spawn = mock.Mock(side_effect=lambda cmd, cwd, stderr: FakeProcess(0, stderr))
        launcher.Child("x", ["cmd"], spawn=spawn)
        self.assertEqual(spawn.call_args.kwargs["cwd"], PROJECT)


class TestChildOutcome(unittest.TestCase):
    def test_clean_exit_reports_nothing(self):
        child = launcher.Child("The viewer", ["c"], spawn=lambda c, cwd, stderr: FakeProcess(0, stderr))
        self.assertEqual(child.poll(), "")

    def test_running_child_reports_none(self):
        child = launcher.Child("The viewer", ["c"], spawn=lambda c, cwd, stderr: FakeProcess(None, stderr))
        self.assertIsNone(child.poll())

    def test_failure_shows_the_end_of_the_error_output(self):
        """Catches a crashed viewer vanishing without a word -- the researcher
        would click again and again with no idea why nothing opens."""
        child = launcher.Child(
            "The data viewer", ["c"],
            spawn=lambda c, cwd, stderr: FakeProcess(2, stderr, "Traceback...\nCannot analyse x.txt:\nNo Legend"),
        )
        message = child.poll()
        self.assertIn("exit code 2", message)
        self.assertIn("No Legend", message)

    def test_long_error_output_is_trimmed_to_its_end(self):
        """Catches a dialog filled with the top of a long traceback, hiding the
        line that says what actually went wrong."""
        noise = "x" * (launcher.STDERR_TAIL_CHARS * 3) + "THE REAL ERROR"
        message = launcher.failure_message("It", 1, noise)
        self.assertTrue(message.endswith("THE REAL ERROR"))
        self.assertLess(len(message), launcher.STDERR_TAIL_CHARS + 200)


class TestDoubleClickFile(unittest.TestCase):
    def test_the_double_click_file_opens_the_menu(self):
        """Catches the .command still launching main.py directly (skipping the
        menu) or pointing at a launcher that has been renamed."""
        text = read(os.path.join(PROJECT, "Run Experiment.command"))
        self.assertIn('[sys.executable, "launcher.py"]', text)
        self.assertTrue(os.path.exists(os.path.join(PROJECT, "launcher.py")))


class TestLayering(unittest.TestCase):
    def test_experiment_never_imports_the_analysis_package(self):
        """Catches the participant task picking up a dependency on numpy, scipy,
        pandas or matplotlib, or on the dev parts at start-up. The task must keep
        running when those are absent (the released copy has no dev_only/) -- a
        session cannot be rescheduled because a plotting library updated. The dev
        parts are imported only inside a function that dev mode alone calls."""
        for module in EXPERIMENT_MODULES + SHARED_MODULES + ["launcher", "app_main", "app_check"]:
            with self.subTest(module=module):
                names = imported_names(os.path.join(PROJECT, f"{module}.py"), top_level_only=True)
                self.assertFalse(names & SCIENTIFIC)

    def test_shared_timing_modules_use_only_the_standard_library(self):
        """Catches a shared module importing pygame, numpy or the experiment.
        timings and presets are imported by the start menu, which must open
        without pygame; session_log and nback_scoring are imported by the task
        at shutdown and by the analysis, so either side breaking must not take the other with it."""
        allowed_project = set(SHARED_MODULES)
        for module in SHARED_MODULES:
            with self.subTest(module=module):
                names = imported_names(os.path.join(PROJECT, f"{module}.py"))
                self.assertFalse(names & ({"pygame"} | SCIENTIFIC | set(EXPERIMENT_MODULES)))
                self.assertTrue(names <= allowed_project | {
                    "json", "math", "os", "re", "typing", "datetime", "csv", "statistics",
                    "sys", "dataclasses", "shutil", "tempfile", "filecmp", "tkinter", "importlib"}, names)

    def test_launcher_imports_neither_side_at_module_level(self):
        """Catches the menu failing to open because a library only one of its
        two choices needs is missing."""
        tree = ast.parse(read(os.path.join(PROJECT, "launcher.py")))
        top = set()
        for node in tree.body:
            if isinstance(node, ast.Import):
                top.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                top.add(node.module.split(".")[0])
        self.assertFalse(top & ({"pygame", "dev_only", "matplotlib", "numpy"} | set(EXPERIMENT_MODULES)))


if __name__ == "__main__":
    unittest.main()
