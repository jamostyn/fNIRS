"""Which folder holds study participants' data on THIS computer, and whether it
can be used right now. Standard library only.

The folder is found in this order (2026-12-14):
  1. the environment variable ENV_NAME;
  2. the hidden pointer file outside the project, section PROJECT (shared part
     `data_folders`);
  3. one line in FILE_NAME, in app_paths.home_dir() -- the project folder from
     source, the app's own `fNIRS Experiment` folder in the home folder for the built app -- never committed or shipped: the
     app's own saved setting, kept until the pointer is set on a computer;
  4. none: pilot data stays in the `data` folder under app_paths.home_dir(), study
     sessions can't start.
The first source that names a folder wins; one that names an unusable folder is a
problem, never a reason to look further (that could save into the wrong place).

When a folder is named it holds everything the program saves: study sessions (one
folder each) beside it, and the pilot data in its `pilot` folder (session_kind.pilot_for).

Every message here is passed through safe_paths: the folder shows as "[data path]".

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
import safe_paths
import shared_parts

FILE_NAME = "data_folder.local.txt"
ENV_NAME = "FNIRS_DATA_FOLDER"
PROJECT = "fNIRS project"             # the pointer's section for this app
# Set for every test (tests/__init__.py): no source is looked at, so no test can
# reach the folder with real participants in it.
IGNORE_ENV = "FNIRS_IGNORE_STUDY_FOLDER"

# No study session starts with less room than this. A session is a few small
# text files; half a gigabyte is far more, and little enough that only a nearly
# full disk is refused.
MIN_FREE_BYTES = 500 * 1000 * 1000

POINTER_HOW = ("What to do: name the folder again with the data-folder tool, "
               "then start this program again.")


def how_to_name(home):
    """The one instruction every message about the file ends with."""
    return (f"What to do: in a text editor, open (or make) the file {FILE_NAME} in this folder:\n"
            f"{home}\n"
            f"It holds one line: the full path of the folder for study data. Then try again.")


def _checked(text, home, who, how):
    """(folder, problem) for a folder named as `text` by `who`."""
    folder = os.path.expanduser(text)
    if not os.path.isabs(folder):
        return None, (f"{who} says \"{text}\", which is not a full path.\n{how}")
    folder = os.path.normpath(folder)
    safe_paths.hide(folder)
    if is_inside(folder, home) or is_inside(home, folder):
        return None, (f"The study folder must be apart from the program's own folder, "
                      f"where pilot data is, but {who[0].lower() + who[1:]} names\n{folder}\n{how}")
    return folder, None


def _from_file(home):
    try:
        # utf-8-sig: some editors put a byte-order mark in front.
        with open(os.path.join(home, FILE_NAME), encoding="utf-8-sig") as fh:
            lines = [line.strip() for line in fh]
    except FileNotFoundError:
        return None, None
    except (OSError, UnicodeDecodeError) as err:
        return None, f"The file that names the study folder can't be read ({err}).\n{how_to_name(home)}"
    paths = [line.strip("\"'") for line in lines if line.strip("\"' ")]
    if len(paths) != 1:
        what = "is empty" if not paths else "has more than one line"
        return None, f"The file that names the study folder {what}.\n{how_to_name(home)}"
    return _checked(paths[0], home, "The file that names the study folder", how_to_name(home))


def configured(home=None, environ=None, pointer=None):
    """(folder, problem) from the first source that names a folder. (None, None): none does (also
    in a test run). `pointer`: the pointer's contents, for tests; default reads it."""
    home = app_paths.home_dir() if home is None else home
    environ = os.environ if environ is None else environ
    if environ.get(IGNORE_ENV):
        return None, None
    named = (environ.get(ENV_NAME) or "").strip()
    if named:
        found = _checked(named.strip("\"'"), home, f"The environment variable {ENV_NAME}",
                         f"What to do: correct or remove {ENV_NAME}, then try again.")
    else:
        pointers = shared_parts.part("data_folders")
        try:
            folders = pointers.project_folders(PROJECT, pointer=pointer)
        except pointers.PointerError as err:
            return None, safe_paths.safe(f"{err}\n{POINTER_HOW}")
        if folders is not None and folders.data is not None:
            found = _checked(str(folders.data), home, "The data-folder pointer", POINTER_HOW)
        else:
            found = _from_file(home)
    folder, problem = found
    return folder, safe_paths.safe(problem) if problem else None


def named(home=None):
    """(folder, problem) as `configured`, but a folder that nothing names is a problem too: exactly
    one of the two is None."""
    folder, problem = configured(home)
    if folder is None and problem is None:
        home = app_paths.home_dir() if home is None else home
        if os.environ.get(IGNORE_ENV):
            return None, "The study folder is switched off here (test run)."
        return None, f"No folder for study data is named on this computer.\n{how_to_name(home)}"
    return folder, problem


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
    safe_paths.hide(folder)
    return _safe(_folder_problem(folder, home))


def _safe(problem):
    return safe_paths.safe(problem) if problem else None


def _folder_problem(folder, home=None):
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
