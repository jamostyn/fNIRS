"""Where the program's data goes. Standard library only.

Run from source, everything stays in the project folder, as it always has.
Run as the packaged Mac app (tools/build_app.sh), the code lives inside the
app, which must never be written to -- that would break the app's signature
and macOS would refuse to open it -- so session data and saved timings go to
~/fNIRS Experiment instead. That folder is outside Documents and Desktop, so
macOS does not stop the first session to ask for permission to save there.
"""

import os
import sys

# PyInstaller sets sys.frozen in the packaged app; it is absent from source.
FROZEN = bool(getattr(sys, "frozen", False))
SOURCE_DIR = os.path.dirname(os.path.abspath(__file__))
APP_HOME_NAME = "fNIRS Experiment"
# A study session goes on here when the study folder disappears under it
# (session_files.py): the Mac's own place for app data, on its own disk, outside
# the code and the pilot data.
RESCUE_DIR = os.path.join(os.path.expanduser("~"), "Library", "Application Support",
                          APP_HOME_NAME, "Rescued sessions")


def home_dir(frozen=None):
    """The folder that holds data/ (sessions, test runs, saved timings)."""
    frozen = FROZEN if frozen is None else frozen
    return os.path.join(os.path.expanduser("~"), APP_HOME_NAME) if frozen else SOURCE_DIR
