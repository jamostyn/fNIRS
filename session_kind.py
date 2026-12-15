"""Pilot or study: what the difference means for a session's files. Standard
library only; the screen that asks is kind_screen.py.

A pilot session is saved as every session was until 2026-12-14: in the pilot
folder (config.OUTPUT_DIR), named by its start time. A study session gets a
folder of its own in the study folder (study_folder.py), and its ID starts with
STUDY_PREFIX, so every file name, every file's first line and every preset made
from it says which it is. Each session's header also has a `session_kind` row;
files without that row are older pilots.
"""

import os
from dataclasses import dataclass

import app_paths
import study_folder

PILOT, STUDY = "pilot", "study"
KINDS = (PILOT, STUDY)
STUDY_PREFIX = "STUDY-"
PRESET_FOLDER = "timing_presets"
PILOT_FOLDER = "pilot"          # inside the named data folder (study_folder.py)


@dataclass(frozen=True)
class Place:
    kind: str
    root: str                        # pilot folder, or the study folder itself
    preset_dir: str | None = None    # None: the pilot presets (presets.PRESET_DIR)
    rescue_root: str | None = None   # None: no rescue (pilot)
    blocked: str | None = None       # why this kind can't be saved now (a named folder that is unusable)

    @property
    def title(self):
        return f"{self.kind.upper()} SESSION"

    def session_id(self, stamp):
        return (STUDY_PREFIX if self.kind == STUDY else "") + stamp

    def session_folder(self, session_id):
        """Where this session's files go. For a study session: its own new
        folder. The study folder itself is never made -- if it has gone, this
        raises, before the participant has begun."""
        if self.kind == PILOT:
            if self.preset_dir and not os.path.isdir(self.root):
                os.mkdir(self.root)   # only the pilot level, inside the data folder that was just checked
            return self.root
        folder = os.path.join(self.root, session_id)
        os.mkdir(folder)
        return folder

    def header(self):
        """Rows for the session's header. OUTPUT_DIR is replaced for a study
        session: config's value is the pilot folder, and the real path is
        personal and would travel with every shared file."""
        rows = {"session_kind": self.kind}
        if self.kind == STUDY:
            rows["OUTPUT_DIR"] = "(study folder)"
        elif self.preset_dir:
            rows["OUTPUT_DIR"] = "(pilot folder)"
        return rows


def pilot(output_dir):
    return Place(PILOT, output_dir)


def pilot_for(output_dir):
    """The pilot Place. With no data folder named: `output_dir`, the `data` folder under the program's
    folder, as always. With one named: its `pilot` folder (made at the first session, never the data
    folder itself); if the named folder can't be used the Place says why in `blocked`."""
    folder, problem = study_folder.configured()
    if folder is None and problem is None:
        return pilot(output_dir)
    problem = problem or study_folder.folder_problem(folder)
    if problem:
        return Place(PILOT, output_dir, blocked=problem)
    root = os.path.join(folder, PILOT_FOLDER)
    return Place(PILOT, root, os.path.join(root, PRESET_FOLDER))


def pilot_root(default):
    """(folder, problem): where pilot files go (also test runs and copies from the study): the named
    data folder's `pilot` folder, else `default`. Only a path; nothing is looked at or made. A named
    folder that can't be used is a problem, never a reason to use `default`."""
    folder, problem = study_folder.configured()
    if problem:
        return None, problem
    return (default if folder is None else os.path.join(folder, PILOT_FOLDER)), None


def study():
    """(Place, None) when a study session can be saved now, else (None, why not).
    The only thing that looks at the study folder, and only when asked."""
    folder, problem = study_folder.usable()
    if problem:
        return None, problem
    return Place(STUDY, folder, os.path.join(folder, PRESET_FOLDER), app_paths.RESCUE_DIR), None
