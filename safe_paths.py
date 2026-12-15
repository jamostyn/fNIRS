"""The one safe-text step: any text that may hold the data folder's path goes through `safe` first,
and what comes out says "[data path]" instead (2026-12-14: nothing that can be read afterwards
shows the path). Standard library only.

Used for message boxes, text drawn on screen, the program's own messages, what the checks print and
everything uncaught (`install`). The hiding itself is the shared part `hide_paths` (every spelling of a
path, any letter case). The folders to hide are every folder in the hidden pointer plus the one this
program settled on (`hide`: study_folder registers it, wherever it came from).
"""

import sys

import shared_parts

LABEL = "[data path]"

_hide_paths = shared_parts.part("hide_paths")
_data_folders = shared_parts.part("data_folders")

_extra = []          # folders this program uses
_scrub = None        # built on first use, rebuilt when `hide` adds a folder


def hide(*folders):
    """Also hide these folders (empty ones are ignored)."""
    global _scrub
    for folder in folders:
        if folder and (str(folder), LABEL) not in _extra:
            _extra.append((str(folder), LABEL))
    _scrub = None


def _scrubber():
    global _scrub
    if _scrub is None:
        try:
            pointed = _data_folders.all_folders()
        except _data_folders.PointerError:
            pointed = []     # an unusable pointer is reported by study_folder
        _scrub = _hide_paths.make_scrubber(pointed + _extra)
    return _scrub


def safe(text):
    """`text` with the data folder (and every other pointer folder) hidden."""
    return _scrubber()(str(text))


def install():
    """Hide the folder in everything the program prints or fails with: uncaught errors (main thread,
    threads, ignored ones) and all of stdout and stderr. Call first thing in an entry point."""
    _hide_paths.install_error_filter(safe)
    if sys.stdout is not None and not isinstance(sys.stdout, _hide_paths.SafeStream):
        sys.stdout = _hide_paths.SafeStream(sys.stdout, safe)
