"""Which folder holds study participants' data on THIS computer, and whether it
can be used right now. Standard library only.

Pilot data stays where it always was (the `data` folder under
app_paths.home_dir()). Study data goes to a folder outside, named by one line
in FILE_NAME. That file sits in app_paths.home_dir() -- the project folder from
source, ~/fNIRS Experiment for the built app -- and is never committed or
shipped, so a personal path stays on the computer it belongs to.

This module only looks. It never creates the folder: a disk that is not
plugged in must be noticed, not replaced by an empty folder of the same name.

The command that checks the folder without running a session (dev mode only) is
dev_only/tools/study_folder_check.py.

Own copy of Gangs Experiment's gangs_v3/core/data_folder.py (KNOWLEDGE.md says
why it is not shared). There the folder is required; here only study sessions
need it.
"""

import os
import shutil
import tempfile

import app_paths

FILE_NAME = "data_folder.local.txt"
# Set for every test (tests/__init__.py): the file is then not read at all, so
# no test can reach the folder with real participants in it.
IGNORE_ENV = "FNIRS_IGNORE_STUDY_FOLDER"

# No study session starts with less room than this. A session is a few small
# text files; half a gigabyte is far more, and little enough that only a nearly
# full disk is refused.
MIN_FREE_BYTES = 500 * 1000 * 1000


def how_to_name(home):
    """The one instruction every message about the file ends with."""
    return (f"What to do: in a text editor, open (or make) the file {FILE_NAME} in this folder:\n"
            f"{home}\n"
            f"It holds one line: the full path of the folder for study data. Then try again.")


def named(home=None):
    """(folder, problem) from the file. Exactly one of the two is None."""
    home = app_paths.home_dir() if home is None else home
    if os.environ.get(IGNORE_ENV):
        return None, "The study folder is switched off here (test run)."
    try:
        # utf-8-sig: some editors put a byte-order mark in front.
        with open(os.path.join(home, FILE_NAME), encoding="utf-8-sig") as fh:
            lines = [line.strip() for line in fh]
    except FileNotFoundError:
        return None, f"No folder for study data is named on this computer.\n{how_to_name(home)}"
    except (OSError, UnicodeDecodeError) as err:
        return None, f"The file that names the study folder can't be read ({err}).\n{how_to_name(home)}"
    paths = [line.strip("\"'") for line in lines if line.strip("\"' ")]
    if len(paths) != 1:
        what = "is empty" if not paths else "has more than one line"
        return None, f"The file that names the study folder {what}.\n{how_to_name(home)}"
    folder = os.path.expanduser(paths[0])
    if not os.path.isabs(folder):
        return None, (f"The file that names the study folder says \"{paths[0]}\", "
                      f"which is not a full path.\n{how_to_name(home)}")
    folder = os.path.normpath(folder)
    if is_inside(folder, home) or is_inside(home, folder):
        return None, (f"The study folder must be apart from the program's own folder, "
                      f"where pilot data is, but the file names\n{folder}\n{how_to_name(home)}")
    return folder, None


def is_inside(folder, parent):
    """Whether `folder` is `parent` or below it, however it is spelled (links,
    upper and lower case): asked of the disk, level by level."""
    here = os.path.realpath(folder)
    while True:
        try:
            if os.path.samefile(here, parent):
                return True
        except OSError:
            pass                      # this level does not exist (yet)
        above = os.path.dirname(here)
        if above == here:
            return False
        here = above


def folder_problem(folder, home=None):
    """None when a session can be saved in `folder` now, else what is wrong in
    plain words. Tries it with a temporary file that leaves nothing behind."""
    home = app_paths.home_dir() if home is None else home
    if not os.path.isdir(folder):
        return (f"The study folder isn't there:\n{folder}\n"
                f"If it is on an external or online disk, connect that and try again. "
                f"If it was moved or renamed, put it back, or name the new place.\n{how_to_name(home)}")
    try:
        os.listdir(folder)
        with tempfile.TemporaryFile(dir=folder) as fh:
            fh.write(b"x")
            fh.flush()
        if shutil.disk_usage(folder).free < MIN_FREE_BYTES:
            return f"The disk with the study folder is almost full:\n{folder}\nMake room on it, then try again."
    except OSError as err:
        return (f"Nothing can be saved in the study folder:\n{folder}\n({err.strerror or err})\n"
                f"Make sure the disk isn't full or locked and that you may change the folder, then try again.")
    return None


def usable(home=None):
    """(folder, None) when a study session can be saved now, else (None, why not)."""
    folder, problem = named(home)
    problem = problem or folder_problem(folder, home)
    return (None, problem) if problem else (folder, None)
