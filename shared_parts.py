"""Where the workspace's shared code comes from (the workspace's shared-code rules): parts `data_folders` and
`hide_paths`. Standard library only.

- The project folder holds a committed copy (`workspace_shared/`, kept in step by
  tools/sync_shared.py; a workspace-only test compares it with the workspace's). PyInstaller bundles
  it into the built app, and the public copy has it, so both stand alone.
- A source checkout inside the workspace uses the workspace's own `shared/python/src` instead,
  found by walking up from this file, so a shared change shows at once.

This project replaces no shared part, so parts are imported directly (no overrides folder).
"""

import importlib
import os
import sys

PACKAGE = "workspace_shared"
SHARED_SRC = os.path.join("shared", "python", "src")


def shared_src(start=None):
    """The workspace's shared source folder above `start` (default: this file), or None when this
    is not inside the workspace."""
    here = os.path.dirname(os.path.abspath(start or __file__))
    while True:
        candidate = os.path.join(here, SHARED_SRC)
        if os.path.isfile(os.path.join(candidate, PACKAGE, "__init__.py")):
            return candidate
        above = os.path.dirname(here)
        if above == here:
            return None
        here = above


def part(name):
    """The shared part `name`."""
    src = None if getattr(sys, "frozen", False) else shared_src()
    if src and src not in sys.path:
        sys.path.insert(0, src)
    return importlib.import_module(f"{PACKAGE}.{name}")
