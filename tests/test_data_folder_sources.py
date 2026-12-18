"""Where the data folder comes from (study_folder.py) and that its path never shows (safe_paths.py).

Everything is made up: a made-up pointer given as a value, made-up folders in a temporary folder.
Order: environment variable, hidden pointer, data_folder.local.txt, none. Pilot data goes in the
named folder's `pilot` folder, else in `data` under the program's folder as always.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import safe_paths
import session_kind
import shared_parts
import study_folder
from tests import PROJECT

POINTER_SECTION = study_folder.PROJECT


def pointer_naming(folder):
    return {"projects": {POINTER_SECTION: {"data": folder}}}


class Sources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.join(tmp.name, "home")
        self.from_env, self.from_pointer, self.from_file = (
            os.path.join(tmp.name, n) for n in ("from_env", "from_pointer", "from_file"))
        for folder in (self.home, self.from_env, self.from_pointer, self.from_file):
            os.mkdir(folder)
        self.tmp = tmp.name

    def write_file(self, folder):
        with open(os.path.join(self.home, study_folder.FILE_NAME), "w", encoding="utf-8") as fh:
            fh.write(folder)

    def configured(self, env=None, pointer=None):
        return study_folder.configured(self.home, environ=env or {}, pointer=pointer or {})


class TestOrder(Sources):
    def test_the_environment_variable_beats_the_pointer_and_the_file(self):
        """Catches a source being read ahead of the one set for a single run."""
        self.write_file(self.from_file)
        got = self.configured({study_folder.ENV_NAME: self.from_env}, pointer_naming(self.from_pointer))
        self.assertEqual(got, (self.from_env, None))

    def test_the_pointer_beats_the_file(self):
        self.write_file(self.from_file)
        self.assertEqual(self.configured(pointer=pointer_naming(self.from_pointer)), (self.from_pointer, None))

    def test_the_file_is_the_last_one_and_none_is_none(self):
        self.assertEqual(self.configured(), (None, None))
        self.write_file(self.from_file)
        self.assertEqual(self.configured(), (self.from_file, None))

    def test_a_test_run_looks_at_nothing(self):
        self.write_file(self.from_file)
        env = {study_folder.IGNORE_ENV: "1", study_folder.ENV_NAME: self.from_env}
        self.assertEqual(self.configured(env, pointer_naming(self.from_pointer)), (None, None))

    def test_a_source_that_names_something_unusable_is_a_problem_not_a_reason_to_look_further(self):
        """Catches a session saved to the old place because the new one was misspelled."""
        self.write_file(self.from_file)
        folder, problem = self.configured({study_folder.ENV_NAME: "relative/place"}, pointer_naming(self.from_pointer))
        self.assertIsNone(folder)
        self.assertIn(study_folder.ENV_NAME, problem)
        folder, problem = self.configured(pointer=pointer_naming(self.home))   # inside the program's own folder
        self.assertIsNone(folder)
        self.assertIn("apart from", problem)

    def test_a_damaged_pointer_is_a_problem_without_a_path(self):
        pointers = shared_parts.part("data_folders")
        with mock.patch.object(pointers, "project_folders", side_effect=pointers.PointerError("damaged")):
            folder, problem = study_folder.configured(self.home, environ={})
        self.assertIsNone(folder)
        self.assertIn("damaged", problem)


class TestPathNeverShows(Sources):
    def test_every_message_says_data_path_instead_of_the_folder(self):
        """Catches a message, log line or window text that prints the data folder."""
        gone = os.path.join(self.tmp, "unplugged", "Participants")
        messages = [
            self.configured({study_folder.ENV_NAME: self.from_env + "/../from_env"}, {})[1] or "",
            study_folder.folder_problem(gone, self.home),
            self.configured({study_folder.ENV_NAME: self.from_env + "/../from_env"}, {})[1] or "",
            study_folder.folder_problem(self.from_env, self.home) or "",
            self.configured({study_folder.ENV_NAME: self.home})[1],        # inside the program's own folder
        ]
        for text in messages:
            self.assertNotIn(gone, text)
            self.assertNotIn(self.from_env, text)
        self.assertIn(safe_paths.LABEL, messages[1])
        self.assertIn(safe_paths.LABEL, messages[4])

    def test_safe_hides_the_folder_in_any_spelling(self):
        safe_paths.hide(self.from_env)
        for spelling in (self.from_env, self.from_env.upper(), self.from_env + "/x/y.csv", self.from_env + "."):
            self.assertNotIn(self.from_env.lower(), safe_paths.safe(f"saved in {spelling}").lower())
        self.assertEqual(safe_paths.safe(f"in {self.from_env}/a"), f"in {safe_paths.LABEL}/a")

    def test_an_uncaught_error_is_hidden_too(self):
        """Catches a traceback that shows the folder, which an agent reading a log could then see."""
        code = ("import safe_paths\nsafe_paths.install()\nsafe_paths.hide({0!r})\n"
                "raise RuntimeError('cannot open ' + {0!r} + '/a_main.csv')\n").format(self.from_env)
        done = subprocess.run([sys.executable, "-c", code], cwd=PROJECT, capture_output=True, text=True,
                              env={**os.environ, "PYTHONPATH": PROJECT})
        self.assertIn("cannot open [data path]/a_main.csv", done.stderr)
        self.assertNotIn(self.from_env, done.stderr)


class TestPilotPlace(Sources):
    def pilot_for(self, env=None, pointer=None):
        real = study_folder.configured
        given = (env or {}, pointer or {})
        with mock.patch.object(study_folder, "configured",
                               lambda home=None, environ=None, pointer=None: real(self.home, *given)):
            return session_kind.pilot_for("data")

    def test_nothing_named_keeps_the_pilot_data_where_it_was(self):
        place = self.pilot_for()
        self.assertEqual((place.root, place.preset_dir, place.blocked), ("data", None, None))
        self.assertEqual(place.header(), {"session_kind": "pilot"})

    def test_a_named_folder_holds_the_pilot_data_in_its_pilot_folder(self):
        place = self.pilot_for(pointer=pointer_naming(self.from_pointer))
        pilot = os.path.join(self.from_pointer, "pilot")
        self.assertEqual((place.root, place.preset_dir), (pilot, os.path.join(pilot, "timing_presets")))
        self.assertEqual(place.header()["OUTPUT_DIR"], "(pilot folder)")
        self.assertFalse(os.path.exists(pilot))          # made by the first session, not by looking
        self.assertEqual(place.session_folder("x"), pilot)
        self.assertTrue(os.path.isdir(pilot))

    def test_a_named_folder_that_is_gone_blocks_pilot_sessions_and_is_not_made(self):
        """Catches an unplugged disk coming back as an empty look-alike (or pilot data going to the old place)."""
        gone = os.path.join(self.tmp, "unplugged")
        place = self.pilot_for(pointer=pointer_naming(gone))
        self.assertIn("isn't there", place.blocked)
        self.assertFalse(os.path.exists(gone))

    def test_pilot_root_says_where_without_looking(self):
        with mock.patch.object(study_folder, "configured", lambda home=None, environ=None, pointer=None: (None, None)):
            self.assertEqual(session_kind.pilot_root("data"), ("data", None))
        with mock.patch.object(study_folder, "configured", lambda home=None, environ=None, pointer=None: (self.from_env, None)):
            self.assertEqual(session_kind.pilot_root("data"), (os.path.join(self.from_env, "pilot"), None))
        with mock.patch.object(study_folder, "configured", lambda home=None, environ=None, pointer=None: (None, "bad")):
            self.assertEqual(session_kind.pilot_root("data"), (None, "bad"))


class TestTestsNeverReadTheRealPointer(unittest.TestCase):
    def test_no_test_reads_the_hidden_pointer(self):
        """Catches a test run that could reach the real data-folder pointer."""
        data_folders = shared_parts.part("data_folders")
        self.assertEqual(data_folders.read_pointer(), {})
        self.assertTrue(os.environ[data_folders.POINTER_ENV].startswith(PROJECT))


if __name__ == "__main__":
    unittest.main()
