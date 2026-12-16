"""Loaded before every test module, however the tests are started. From here on

- no test, and no program a test starts, reads which folder holds study data
  (study_folder.IGNORE_ENV), so none can reach real participants;
- no test can open, list, create, change or delete anything in the project's
  data/ folder (where pilot recordings used to be kept) or in the app's folders
  in the home folder, and none can open the file that names the study folder
  (data_folder.local.txt). Trying raises, so the test fails: every test uses
  made-up recordings (tests/dev_only/made_up_recordings.py), whatever is on disk;
- no test reads which data folder the hidden pointer names (WORKSPACE_DATA_POINTER
  is set to a made-up, empty pointer, and the folder variable is cleared).

The guards hold in this process only; tests that start a program point it at a
temporary folder. tests/test_study_data.py checks them.
"""

import os
import sys
import unittest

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
os.environ.pop("FNIRS_DATA_FOLDER", None)
os.environ.pop("FNIRS_PILOT_FOLDER", None)
# A made-up pointer that does not exist: the real one is never opened (workspace_shared.data_folders).
os.environ["WORKSPACE_DATA_POINTER"] = os.path.join(
    os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "build", "no-such-pointer.json")
_NAMING_FILE = os.path.realpath(os.path.join(PROJECT, "data_folder.local.txt"))
# Listing a protected folder is as much a look at it as opening a file in it.
_LOOKS = {"os.listdir": 1, "os.scandir": 1}


def _guard(event, args):
    if event == "open":
        paths = (args[0],)       # reading counts too
    elif event in _CHANGES:
        paths = args[:_CHANGES[event]]
    elif event in _LOOKS:
        paths = args[:_LOOKS[event]]
    else:
        return
    for path in paths:
        if isinstance(path, (str, bytes, os.PathLike)):
            full = os.path.realpath(os.fsdecode(path))
            if full == _NAMING_FILE or (full + os.sep).startswith(PROTECTED):
                raise PermissionError(f"A test tried to use real data: {event} {full}")


sys.addaudithook(_guard)


# A test over 2 s is marked @slow. Affected runs set FNIRS_SKIP_SLOW=1 and skip them; the full run
# and GitHub run them all (the project's CLAUDE.md lists them).
slow = unittest.skipIf(bool(os.environ.get("FNIRS_SKIP_SLOW")), "slow: runs in the full run and on GitHub")
