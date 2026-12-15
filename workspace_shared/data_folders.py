"""Where a project's personal data and settings folders are, kept out of the code.

The folders are named in one small pointer file at a fixed place outside
the workspace (`DEFAULT_POINTER`), one section per project:

    {"projects": {"<project>": {"data": "<folder>", "settings": "<folder>",
                                "dev": {"data": "<folder>", "settings": "<folder>"}}}}

- No pointer file, or no section for the project: `project_folders` returns
  None and the app works as it did before (its own default).
- The "dev" part is read only in dev mode, and dev mode never falls back to
  the real folders.
- The environment variable `POINTER_ENV` names another pointer file. Tests
  must set it (to a made-up pointer); under a test without it, reading and
  writing refuse. In an agent's shell without it, the real pointer is never
  opened: reading behaves as "no pointer", writing refuses.

`safe_text` replaces every pointer folder, in every spelling the computer
may print, with "[data path]" or "[settings path]". `install_safe_errors`
puts all uncaught-error output through it.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from workspace_shared import hide_paths

POINTER_ENV = "WORKSPACE_DATA_POINTER"
AGENT_ENV = "CLAUDECODE"  # set in every shell an agent runs
POINTER_NAME = "pointer.json"
VERSION = 1  # newest pointer layout this code understands
POINTER_DIR_NAME = "Workspace Data Pointer"
DATA_LABEL = "[data path]"
SETTINGS_LABEL = "[settings path]"
KINDS = {"data": DATA_LABEL, "settings": SETTINGS_LABEL}


class PointerError(Exception):
    """The pointer can't be used here (under a test without a made-up one, or
    unreadable). Messages never contain a folder path."""


@dataclass(frozen=True)
class Folders:
    data: Path | None
    settings: Path | None


# ---------------------------------------------------------------- where it is

def default_pointer(home: Path | None = None, platform: str | None = None,
                    environ: dict | None = None) -> Path:
    """The fixed pointer place for this system (computed, never opened here)."""
    home = Path.home() if home is None else home
    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    if platform == "darwin":
        base = home / "Library" / "Application Support"
    elif platform.startswith("win"):
        base = Path(environ.get("APPDATA") or home / "AppData" / "Roaming")
    else:
        base = Path(environ.get("XDG_CONFIG_HOME") or home / ".config")
    return base / POINTER_DIR_NAME / POINTER_NAME


def _same_file(a: Path, b: Path) -> bool:
    """Same place, whatever the spelling (symlinks, "..", letter case)."""
    a = os.path.realpath(a)  # the made-up one: may be resolved
    b = os.path.normpath(os.path.abspath(b))  # the real one: never touched
    return os.path.normcase(a).casefold() == os.path.normcase(b).casefold()


def under_test() -> bool:
    """True while a test runs or loads: pytest loaded, or unittest code on the stack."""
    if "pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    frame = sys._getframe(1)
    while frame is not None:
        if str(frame.f_globals.get("__name__")).startswith("unittest"):
            return True
        frame = frame.f_back
    return False


def pointer_path(for_writing: bool = False) -> Path | None:
    """The pointer file to use, or None when it must not be opened (agent shell, reading)."""
    override = os.environ.get(POINTER_ENV)
    if override:
        path = Path(override).expanduser()
        if _same_file(path, default_pointer()):
            raise PointerError(f"{POINTER_ENV} must name a made-up pointer, not the real one.")
        return path
    if under_test():
        raise PointerError(f"Tests must set {POINTER_ENV} to a made-up pointer file.")
    if os.environ.get(AGENT_ENV):
        if for_writing:
            raise PointerError("Agents never write the real pointer.")
        return None
    return default_pointer()


# ---------------------------------------------------------------- read

def read_pointer() -> dict:
    """The whole pointer ({} when there is none or it must not be opened)."""
    path = pointer_path()
    if path is None:
        return {}
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as err:
        raise PointerError(f"The data-folder pointer can't be read ({type(err).__name__}).") from None
    try:
        data = json.loads(text)
    except ValueError:
        raise PointerError("The data-folder pointer is damaged (not valid JSON).") from None
    if not isinstance(data, dict) or not isinstance(data.get("projects", {}), dict):
        raise PointerError("The data-folder pointer has an unknown layout.")
    if not isinstance(data.get("version", 1), int) or data.get("version", 1) > VERSION:
        raise PointerError("The data-folder pointer was written by a newer version; update this app.")
    return data


def _folders(section) -> Folders | None:
    if not isinstance(section, dict):
        return None
    found = {k: Path(section[k]).expanduser() if isinstance(section.get(k), str) and section[k]
             else None for k in KINDS}
    if not any(found.values()):
        return None
    return Folders(**found)


def project_folders(project: str, dev: bool = False, pointer: dict | None = None) -> Folders | None:
    """The project's folders, or None (no pointer, no section: app works as today).

    dev=True reads only the project's "dev" part. A folder named here that is
    missing (disk unplugged, moved) is the caller's error to report (its
    folder_problem check), never a reason to fall back to the old default.
    Order in a project: its own env variable, then this pointer, then its own
    saved setting, then its OS default.
    """
    pointer = read_pointer() if pointer is None else pointer
    section = pointer.get("projects", {}).get(project)
    if dev:
        section = section.get("dev") if isinstance(section, dict) else None
    return _folders(section)


def all_folders(pointer: dict | None = None) -> list[tuple[Path, str]]:
    """Every folder in the pointer (all projects, dev too) with its label."""
    pointer = read_pointer() if pointer is None else pointer
    out = []
    for section in pointer.get("projects", {}).values():
        for part in (section, section.get("dev") if isinstance(section, dict) else None):
            found = _folders(part)
            if found:
                out += [(getattr(found, k), KINDS[k]) for k in KINDS if getattr(found, k)]
    return out


# ---------------------------------------------------------------- write (the owner's tool)

def save_project_folders(project: str, data: Path | None = None, settings: Path | None = None,
                         dev: bool = False) -> Path:
    """Set the project's folders (None leaves one unchanged); returns the pointer file.

    Written beside the old file and renamed, so a cut-off never leaves half a pointer.
    """
    path = pointer_path(for_writing=True)
    pointer = read_pointer() if path.exists() else {}
    pointer.setdefault("version", VERSION)
    section = pointer.setdefault("projects", {}).setdefault(project, {})
    if dev:
        section = section.setdefault("dev", {})
    for kind, folder in (("data", data), ("settings", settings)):
        if folder is not None:
            section[kind] = str(Path(folder).expanduser().resolve())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".new")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(pointer, indent=2, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o600)  # in case an old .new file was left with other rights
    os.replace(tmp, path)
    return path


# ---------------------------------------------------------------- safe text

_scrubbers: dict = {}


def safe_text(text: str, folders=None, home: Path | None = None) -> str:
    """Text with every pointer folder replaced by "[data path]" / "[settings path]".

    folders: (folder, label) pairs; default is every folder in the pointer,
    read once per process. home stands in for the home folder (tests).
    """
    if folders is not None:
        return hide_paths.make_scrubber(folders, home)(text)
    key = str(pointer_path())
    if key not in _scrubbers:
        _scrubbers[key] = hide_paths.make_scrubber(all_folders())
    return _scrubbers[key](text)


def install_safe_errors(folders=None, wrap_stderr: bool = True):
    """Send all uncaught-error output through safe_text. Returns the scrub function.

    Folders are read once, now (default: every folder in the pointer). A
    damaged or unusable pointer must not stop the app here: one warning, and
    the app goes on with nothing to hide (its own folder check reports it).
    Tk apps also route `report_callback_exception` through
    `hide_paths.safe_traceback(..., scrub)`.
    """
    if folders is None:
        try:
            folders = all_folders()
        except PointerError as err:
            print(f"Warning: {err}", file=sys.stderr)
            folders = []
    return hide_paths.install_error_filter(hide_paths.make_scrubber(folders), wrap_stderr)
