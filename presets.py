"""Saved breath timings: one JSON file per preset in data/timing_presets/.

A preset holds timings for one or both speeds. Every completed calibration is
saved automatically under the participant ID; the quick-test form can save
named presets too. Loading always re-validates, so a hand-edited or corrupted
file is refused rather than paced.

Standard library only, like timings.py: both the experiment and the Tk start
menu read presets. The folder is anchored to this file, not the working
directory, so where the program was launched from never changes where presets
are read or written.
"""

import json
import os
import re
from datetime import datetime

import app_paths
import timings

# Beside the session data: the project folder from source, ~/fNIRS Experiment
# in the packaged app (never inside the app itself).
PRESET_DIR = os.path.join(app_paths.home_dir(), "data", "timing_presets")
FORMAT_VERSION = 1
# Names become file names, so only characters safe on every filesystem.
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,59}$")


class PresetError(ValueError):
    """A preset that cannot be saved or loaded, with a reason a person can act on."""


def _folder(folder):
    # Looked up at call time (not as a default argument) so tests can point
    # PRESET_DIR at a temporary folder and never touch real presets.
    return PRESET_DIR if folder is None else folder


def _path(name, folder):
    check_name(name)
    return os.path.join(_folder(folder), f"{name}.json")


def check_name(name):
    if not isinstance(name, str) or not NAME_PATTERN.match(name):
        raise PresetError(
            "Preset names may use letters, numbers, spaces, '-', '_' and '.', "
            "start with a letter or number, and be at most 60 characters."
        )
    return name


def save(name, timings_by_speed, folder=None, now=None):
    """Write a preset, merging into an existing one of the same name.

    Merging means saving normal timings from one quick test and slow timings
    from another builds one complete preset, instead of the second save
    silently discarding the first speed.

    folder: the study presets (session_kind.Place.preset_dir); None: the pilot ones.
    """
    if not timings_by_speed:
        raise PresetError("Nothing to save: no timings given.")
    clean = {}
    for speed, values in timings_by_speed.items():
        if speed not in timings.SPEEDS:
            raise PresetError(f"Unknown speed {speed!r}; expected one of {', '.join(timings.SPEEDS)}.")
        try:
            clean[speed] = timings.validate(values)
        except timings.InvalidTimings as err:
            # One error type for callers: a session's save callback catches
            # PresetError and must never be stopped by an unexpected one.
            raise PresetError(f"Not saved ({speed}): {err}") from None

    path = _path(name, folder)
    existing = _read(path)["speeds"] if os.path.exists(path) else {}
    merged = {**existing, **{s: t._asdict() for s, t in clean.items()}}
    document = {
        "format": FORMAT_VERSION,
        "name": name,
        "saved_at": (now or datetime.now()).isoformat(timespec="seconds"),
        "speeds": merged,
    }
    try:
        if folder is None:
            os.makedirs(_folder(folder), exist_ok=True)
        elif not os.path.isdir(folder):
            os.mkdir(folder)  # only the last level: a lost study folder is never made again
        temporary = path + ".tmp"
        with open(temporary, "w") as fh:
            json.dump(document, fh, indent=2)
        os.replace(temporary, path)  # never leave a half-written preset behind
    except OSError as err:
        raise PresetError(f"Could not save preset {name!r}: {err.strerror}") from err
    return path


def load(name, folder=None):
    """Timings by speed, each validated. Raises PresetError on any problem."""
    path = _path(name, folder)
    if not os.path.exists(path):
        raise PresetError(f"No saved timings called {name!r}.")
    speeds = _read(path)["speeds"]
    result = {}
    for speed, values in speeds.items():
        if speed not in timings.SPEEDS:
            raise PresetError(f"Preset {name!r} has an unknown speed {speed!r}.")
        try:
            result[speed] = timings.validate(
                [values[f] for f in timings.Timings._fields]
            )
        except (KeyError, TypeError):
            raise PresetError(f"Preset {name!r} is missing a timing for {speed}.") from None
        except timings.InvalidTimings as err:
            raise PresetError(f"Preset {name!r}, {speed}: {err}") from None
    if not result:
        raise PresetError(f"Preset {name!r} holds no timings.")
    return result


def list_names(folder=None):
    """Preset names, most recently saved first. Unreadable files are skipped."""
    folder = _folder(folder)
    if not os.path.isdir(folder):
        return []
    found = []
    for entry in os.listdir(folder):
        if not entry.endswith(".json"):
            continue
        try:
            document = _read(os.path.join(folder, entry))
            found.append((document.get("saved_at", ""), document["name"]))
        except (PresetError, KeyError):
            continue
    return [name for _, name in sorted(found, reverse=True)]


def _read(path):
    try:
        with open(path) as fh:
            document = json.load(fh)
    except (OSError, json.JSONDecodeError) as err:
        raise PresetError(f"Could not read {os.path.basename(path)}: {err}") from None
    if not isinstance(document, dict) or not isinstance(document.get("speeds"), dict):
        raise PresetError(f"{os.path.basename(path)} is not a timing preset.")
    if document.get("format") != FORMAT_VERSION:
        raise PresetError(
            f"{os.path.basename(path)} uses preset format {document.get('format')!r}; "
            f"this version reads format {FORMAT_VERSION}."
        )
    return document
