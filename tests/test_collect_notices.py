"""tools/collect_notices.py: the build stops when a licence text of the released app is missing."""

import os
import sys
import tempfile
import unittest

from tests import PROJECT

sys.path.insert(0, os.path.join(PROJECT, "tools"))
import collect_notices  # noqa: E402

sys.path.pop(0)


def write(folder, name, text="text"):
    with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
        fh.write(text)
    return os.path.join(folder, name)


class TestCollect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.texts = os.path.join(self.tmp.name, "licenses")
        os.mkdir(self.texts)
        self.into = os.path.join(self.tmp.name, "out")
        self.python = write(self.tmp.name, "python.txt")
        self.tk = write(self.tmp.name, "tk.terms")

    def run_collect(self):
        return collect_notices.collect(into=self.into, texts=self.texts, python=lambda: self.python,
                                       tcl_tk=lambda: self.tk)

    def test_a_missing_text_stops_the_build_and_names_it(self):
        write(self.texts, "pygame-LGPL-2.1.txt")
        with self.assertRaises(SystemExit) as stop:
            self.run_collect()
        message = str(stop.exception)
        self.assertIn("SDL2", message)
        self.assertNotIn("pygame (LGPL 2.1)", message)
        self.assertFalse(os.path.exists(self.into))

    def test_python_and_tk_missing_are_named_too(self):
        for name in collect_notices.REQUIRED.values():
            write(self.texts, name)
        self.python = None
        with self.assertRaises(SystemExit) as stop:
            self.run_collect()
        self.assertIn("Python (PSF)", str(stop.exception))

    def test_every_text_is_copied_when_all_are_there(self):
        for name in collect_notices.REQUIRED.values():
            write(self.texts, name)
        copied = self.run_collect()
        self.assertEqual(sorted(os.listdir(self.into)), sorted(copied))
        self.assertIn("Python-LICENSE.txt", copied)
        self.assertIn("Tcl-Tk-license.terms", copied)

    def test_the_released_app_needs_no_analysis_library_text(self):
        self.assertFalse([label for label in collect_notices.REQUIRED if "numpy" in label.lower()])


if __name__ == "__main__":
    unittest.main()
