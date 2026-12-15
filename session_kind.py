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


@dataclass(frozen=True)
class Place:
    kind: str
    root: str                        # pilot folder, or the study folder itself
    preset_dir: str | None = None    # None: the pilot presets (presets.PRESET_DIR)
    rescue_root: str | None = None   # None: no rescue (pilot)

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
        return rows


def pilot(output_dir):
    return Place(PILOT, output_dir)


def study():
    """(Place, None) when a study session can be saved now, else (None, why not).
    The only thing that looks at the study folder, and only when asked."""
    folder, problem = study_folder.usable()
    if problem:
        return None, problem
    return Place(STUDY, folder, os.path.join(folder, PRESET_FOLDER), app_paths.RESCUE_DIR), None
