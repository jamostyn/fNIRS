"""Loaded before every test module, however the tests are started. From here on

- no test, and no program a test starts, reads which folder holds study data
  (study_folder.IGNORE_ENV), so none can reach real participants;
- no test can create, change or delete anything in the project's data/ folder
  (the pilot data, its only copy) or in the app's folders in the home folder.
  Trying raises, so the test fails. Reading pilot recordings is allowed.

The second guard holds in this process only; tests that start a program point
it at a temporary folder. tests/test_study_data.py checks both.
"""

import os
import sys

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_HOME = os.path.expanduser("~")
PROTECTED = tuple(os.path.realpath(p) + os.sep for p in (
    os.path.join(PROJECT, "data"),
    os.path.join(_HOME, "fNIRS Experiment"),
    os.path.join(_HOME, "Library", "Application Support", "fNIRS Experiment")))
# Python announces these before it does them; the number is how many leading
# arguments are paths.
_CHANGES = {"os.mkdir": 1, "os.remove": 1, "os.rename": 2, "os.link": 2, "os.symlink": 2,
            "os.rmdir": 1, "os.truncate": 1, "shutil.rmtree": 1, "shutil.move": 2}

os.environ["FNIRS_IGNORE_STUDY_FOLDER"] = "1"


def _guard(event, args):
    if event == "open":
        path, mode, flags = args
        writing = any(c in mode for c in "wax+") if isinstance(mode, str) else \
            bool((flags or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        paths = (path,) if writing else ()
    elif event in _CHANGES:
        paths = args[:_CHANGES[event]]
    else:
        return
    for path in paths:
        if isinstance(path, (str, bytes, os.PathLike)):
            full = os.path.realpath(os.fsdecode(path)) + os.sep
            if full.startswith(PROTECTED):
                raise PermissionError(f"A test tried to change real data: {event} {full[:-1]}")


sys.addaudithook(_guard)
