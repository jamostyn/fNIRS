"""Dev mode and released mode (dev_mode.py): started only by --dev on a command, the released copy leaves
dev_only/ out, and released mode runs the experiment itself, without spoken cues.

Both modes are tested here: the gates in this copy with IS_DEV set both ways, and a copy made like the
released one (no dev_only/) in a separate process.
"""

import os
import subprocess
import sys
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import app_check  # noqa: E402
import app_main  # noqa: E402
import dev_mode  # noqa: E402
import launcher  # noqa: E402
import main as main_mod  # noqa: E402
import menu  # noqa: E402
import nback_protocol as protocol  # noqa: E402
from tests import PROJECT  # noqa: E402
from tests.devmode import dev_off, dev_on  # noqa: E402

RUN = [sys.executable, "-I"]


def python(code, cwd, extra_args=()):
    """Run ``code`` in a fresh interpreter whose working folder is ``cwd``; -> (exit code, output)."""
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy", "PYTHONPATH": cwd}
    done = subprocess.run([sys.executable, "-c", code, *extra_args], cwd=cwd, env=env, capture_output=True,
                          text=True, errors="replace", timeout=120)
    return done.returncode, done.stdout + done.stderr


class TestTheSwitch(unittest.TestCase):
    def test_only_the_flag_on_the_command_turns_dev_mode_on_and_it_is_taken_off(self):
        """Catches dev mode being reachable any other way (a setting, a file, an environment variable)."""
        code, out = python("import sys, dev_mode; print(dev_mode.IS_DEV, sys.argv[1:])", PROJECT, ["--dev", "x"])
        # The released copy has no dev_only/: there the flag does nothing, and is still taken off the command.
        self.assertEqual((code, out.strip().splitlines()[-1]), (0, f"{dev_mode.present()} ['x']"))
        code, out = python("import dev_mode; print(dev_mode.IS_DEV)", PROJECT)
        self.assertEqual(out.strip().splitlines()[-1], "False")
        env_try = {**os.environ, "FNIRS_DEV": "1", "DEV": "1", "PYTHONPATH": PROJECT}
        done = subprocess.run([sys.executable, "-c", "import dev_mode; print(dev_mode.IS_DEV)"], cwd=PROJECT,
                              env=env_try, capture_output=True, text=True)
        self.assertEqual(done.stdout.strip().splitlines()[-1], "False")

    def test_no_button_or_setting_sets_it(self):
        """Catches code outside dev_mode.py assigning IS_DEV."""
        for name in os.listdir(PROJECT):
            if name.endswith(".py") and name != "dev_mode.py":
                with open(os.path.join(PROJECT, name), encoding="utf-8") as fh:
                    self.assertNotIn("IS_DEV =", fh.read(), name)

    def test_the_menu_passes_the_flag_on_only_in_dev_mode(self):
        with dev_off:
            self.assertEqual(launcher.experiment_command(python="/py", frozen=False)[-1].endswith("main.py"), True)
        with dev_on:
            self.assertEqual(launcher.experiment_command(python="/py", frozen=False)[-1], "--dev")
            self.assertEqual(launcher.quick_test_command("/t.json", python="/py")[-1], "--dev")


class TestReleasedMode(unittest.TestCase):
    def test_the_setup_screens_have_no_voice_dropdown_and_voice_is_off(self):
        """Catches spoken cues being offered, or choices lacking the voice answer the session reads."""
        with dev_off:
            keys = [d.key for d in menu.build_dropdowns([])]
            self.assertNotIn("voice_cues", keys)
            choices = menu.collect_choices(menu.build_dropdowns([]), menu.CHOICE_KEYS)
            self.assertIs(choices["voice_cues"], False)
            n_choices = menu.collect_choices(protocol.build_dropdowns(), protocol.CHOICE_KEYS)
            self.assertIs(n_choices["voice_cues"], False)

    def test_no_dev_program_and_no_dev_check(self):
        with dev_off:
            self.assertEqual(set(app_main.PROGRAMS), {"menu", "experiment", "nback", "check"})
            self.assertNotIn("Voice cues", [label for label, _ in app_check.CHECKS])

    def test_the_events_file_is_still_written(self):
        """Catches a released session losing the events file: it is data the session records (the fNIRS
        merge reads it), so released mode writes it exactly as before the dev split."""
        logger = mock.Mock(main_path="/x/_main.csv", moved_to=None)
        with dev_off, mock.patch("pygame.quit"), \
             mock.patch("session_log.export_events_quietly") as export:
            main_mod.finish(logger)
        export.assert_called_once_with("/x/_main.csv")

    def test_the_events_file_columns_are_those_of_3e76e25(self):
        import session_log
        self.assertEqual(session_log.EVENTS_COLUMNS,
                         ["onset", "duration", "trial_type", "onset_clock", "block", "complete", "detail"])


class TestDevMode(unittest.TestCase):
    def test_the_setup_screens_offer_voice_cues(self):
        with dev_on:
            self.assertIn("voice_cues", [d.key for d in menu.build_dropdowns([])])
            self.assertIn("voice_cues", [d.key for d in protocol.build_dropdowns()])
            choices = menu.collect_choices(menu.build_dropdowns([]), menu.CHOICE_KEYS)
            self.assertIs(choices["voice_cues"], False)

    def test_the_dev_programs_are_listed(self):
        code, out = python("import app_main; print(sorted(app_main.PROGRAMS))", PROJECT, ["--dev"])
        for name in ("quick_test", "viewer", "pipeline", "study_folder"):
            # In the released copy (no dev_only/) --dev adds none of them.
            (self.assertIn if dev_mode.present() else self.assertNotIn)(name, out)


if __name__ == "__main__":
    unittest.main()
