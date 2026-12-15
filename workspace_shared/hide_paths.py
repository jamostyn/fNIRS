"""Hide folder paths in text: the one list of the ways a path can be printed.

Two jobs, one home:
- Named folders (a project's data and settings folders): `make_scrubber`
  replaces every spelling of each folder with its label, and
  `install_error_filter` sends all uncaught-error output through it.
- Any folder outside a workspace (home folders, external disks, `~/`):
  `outside_paths` finds them (the commit check) and `hide_outside_paths`
  replaces them (the logging hooks).
Standard library only.
"""
from __future__ import annotations

import os
import re
import sys
import threading
import traceback
import unicodedata
from pathlib import Path
from urllib.parse import quote

HIDDEN = "An error happened; its details are hidden because they could not be made safe.\n"
OUTSIDE_LABEL = "[outside path]"

# ---------------------------------------------------------------- named folders

# Cloud-drive folders that the same files show up under (home-relative, macOS).
_CLOUD_ALIASES = [
    ("Library/Mobile Documents/com~apple~CloudDocs", "iCloud Drive"),
    ("Library/Mobile Documents/com~apple~CloudDocs/Desktop", "Desktop"),
    ("Library/Mobile Documents/com~apple~CloudDocs/Documents", "Documents"),
]
_CLOUD_STORAGE = re.compile(r"^Library/CloudStorage/([^/]+)(/.*)?$")
_PRIVATE_DIRS = ("/var", "/tmp", "/etc")


def _home_variants(rel: str) -> set[str]:
    """Other home-relative spellings of the same place (cloud drives)."""
    out = {rel}
    for real, alias in _CLOUD_ALIASES:
        for a, b in ((real, alias), (alias, real)):
            if rel == a or rel.startswith(a + "/"):
                out.add(b + rel[len(a):])
    m = _CLOUD_STORAGE.match(rel)
    if m:
        name, rest = m.group(1), m.group(2) or ""
        provider = name.split("-", 1)[0]
        out |= {name + rest, provider + rest}
        if provider == "GoogleDrive":
            out.add("Google Drive" + rest)
    return out


def spellings(folder, home: Path | None = None) -> set[str]:
    """Every way the computer may print this folder: as given, symlinks
    resolved, with or without /private, under ~ or $HOME, cloud-drive
    aliases, both Unicode forms, and %-encoded (file addresses)."""
    home = Path.home() if home is None else Path(home)
    home_s = str(home).rstrip("/")
    raw = os.path.expanduser(str(folder)).rstrip("/\\") or "/"
    bases = {raw, os.path.normpath(raw)}
    try:
        bases.add(os.path.realpath(raw))
    except OSError:
        pass
    for b in list(bases):
        for d in _PRIVATE_DIRS:
            if b == d or b.startswith(d + "/"):
                bases.add("/private" + b)
            if b == "/private" + d or b.startswith("/private" + d + "/"):
                bases.add(b[len("/private"):])
    out = set()
    for b in bases:
        if b.casefold() == home_s.casefold() or b.casefold().startswith(home_s.casefold() + "/"):
            for rel in _home_variants(b[len(home_s) + 1:]):
                rel_part = ("/" + rel) if rel else ""
                out |= {home_s + rel_part, "~" + rel_part, "$HOME" + rel_part}
        else:
            out.add(b)
    out |= {unicodedata.normalize(f, s) for s in list(out) for f in ("NFC", "NFD")}
    out |= {quote(s, safe="/~$") for s in list(out)}
    return {s for s in out if len(s) > 1}


def _pattern(spelling: str) -> str:
    """Either slash between the parts (one or more inside, exactly one in front)."""
    parts = re.split(r"[/\\]+", spelling)
    lead = r"[/\\]" if parts[0] == "" else ""
    return lead + r"[/\\]+".join(re.escape(p) for p in parts[1 if lead else 0:])


# A match must end where the folder's name ends: not "Study" inside "Study2",
# "Study-old", "Study_x" or "Study.bak" (a different folder). Anything else may
# follow: space, end of text, any punctuation (a sentence's . ? ! included),
# quotes, brackets, a slash and more path.
_NAME_CHAR = r"[\w\-~%+̀-ͯ]"
_END = rf"(?!{_NAME_CHAR}|\.+{_NAME_CHAR})"


def make_scrubber(folders, home: Path | None = None):
    """A function that hides the given (folder, label) pairs in text, in any
    spelling and any letter case; nested folders: the longer one wins."""
    pairs = sorted({(s, label) for folder, label in folders for s in spellings(folder, home)},
                   key=lambda p: (-len(p[0]), p[0]))
    if not pairs:
        return lambda text: text
    labels = {f"p{i}": label for i, (_, label) in enumerate(pairs)}
    rx = re.compile("|".join(f"(?P<p{i}>{_pattern(s)}){_END}" for i, (s, _) in enumerate(pairs)),
                    re.IGNORECASE)
    return lambda text: rx.sub(lambda m: labels[m.lastgroup], text)


# ---------------------------------------------------------------- catch-all for errors

def _safe(scrub, text):
    try:
        return scrub(text)
    except Exception:
        return HIDDEN


class SafeStream:
    """Wraps stderr so everything written to it goes through the scrub."""

    def __init__(self, stream, scrub):
        self._stream, self._scrub = stream, scrub

    def write(self, text):
        return self._stream.write(_safe(self._scrub, text))

    def __getattr__(self, name):
        return getattr(self._stream, name)


def safe_traceback(exc_type, exc, tb, scrub) -> str:
    """One error's report, made safe (for apps that show errors in a window,
    e.g. a Tk app's report_callback_exception)."""
    return _safe(scrub, "".join(traceback.format_exception(exc_type, exc, tb)))


def install_error_filter(scrub, wrap_stderr: bool = True):
    """Send uncaught errors (main and threads), errors Python can't raise,
    and (wrap_stderr) everything else written to stderr through `scrub`."""

    def write(text):
        try:
            stream = sys.stderr
            stream.write(text if isinstance(stream, SafeStream) else _safe(scrub, text))
            stream.flush()
        except Exception:
            pass

    def excepthook(exc_type, exc, tb):
        write(safe_traceback(exc_type, exc, tb, scrub))

    def thread_hook(args):
        if args.exc_type is SystemExit:
            return
        write(f"Error in thread {getattr(args.thread, 'name', '?')}:\n"
              + safe_traceback(args.exc_type, args.exc_value, args.exc_traceback, scrub))

    def unraisable_hook(u):
        write(_safe(scrub, f"{u.err_msg or 'Exception ignored in'}: {u.object!r}\n")
              + safe_traceback(u.exc_type, u.exc_value, u.exc_traceback, scrub))

    sys.excepthook = excepthook
    threading.excepthook = thread_hook
    sys.unraisablehook = unraisable_hook
    if wrap_stderr and sys.stderr is not None and not isinstance(sys.stderr, SafeStream):
        sys.stderr = SafeStream(sys.stderr, scrub)
    return scrub


# ---------------------------------------------------------------- any outside folder

# Generic places that name no person or study (allowed in the home folder).
ALLOWED_HOME_PLACES = ("Library/Application Support", "Library/Preferences", "Library/Caches",
                       "Library/Logs", ".config", ".local/share", ".cache", "AppData", ".claude")
# Made-up or machine users that are allowed in home paths.
ALLOWED_USERS = ("someone", "Shared", "runner", "runneradmin")

_NAME = r"[^\s/\\'\"`<>|]"
# Rest of a path: inner parts may hold spaces (when another / follows straight
# after a non-space), the last part may not.
_REST = (r"(?:[/\\]+(?:[^\n/\\'\"`<>|,;()\[\]{}]*[^\s/\\'\"`<>|,;()\[\]{}](?=[/\\])"
         r"|[^\s/\\'\"`<>|,;()\[\]{}]*))*")
_KINDS = [
    ("home folder", re.compile(
        r"(?<![\w.~-])(?:/(?:Users|home)|[A-Za-z]:[/\\]+Users)[/\\]+(?P<user>" + _NAME + "+)" + _REST,
        re.IGNORECASE)),
    ("external disk", re.compile(
        r"(?<![\w.~-])/(?:Volumes|media|mnt|run/media)/" + _NAME + "+" + _REST)),
    ("~/ path", re.compile(
        r"(?<![\w.~/$%-])(?:~|\$HOME|\$\{HOME\}|%USERPROFILE%)(?P<rest>" + _REST + ")")),
]


def _allowed(kind, m, text, workspace):
    if kind == "home folder":
        if workspace and text[m.start():].casefold().startswith(str(workspace).casefold()):
            end = m.start() + len(str(workspace))
            return end == len(text) or not re.match(_NAME, text[end])
        return m.group("user").casefold() in {u.casefold() for u in ALLOWED_USERS}
    if kind == "~/ path":
        rest = m.group("rest").lstrip("/\\")
        return rest == "" or any(rest == p or rest.startswith(p + "/") for p in ALLOWED_HOME_PLACES)
    return False


def outside_paths(text: str, workspace=None) -> list[tuple[str, int, int]]:
    """(kind, start, end) of every path outside the workspace in text;
    allowed generic places and made-up users are left out."""
    found = []
    for kind, rx in _KINDS:
        for m in rx.finditer(text):
            if m.group(0) and m.group(0) not in ("~", "$HOME") and not _allowed(kind, m, text, workspace):
                found.append((kind, m.start(), m.end()))
    return sorted(found, key=lambda f: f[1])


def hide_outside_paths(text: str, workspace=None) -> str:
    """Text with every outside path replaced by "[outside path]"."""
    if not isinstance(text, str):
        return text
    out, pos = [], 0
    for _, start, end in outside_paths(text, workspace):
        if start < pos:
            continue
        out += [text[pos:start], OUTSIDE_LABEL]
        pos = end
    return "".join(out) + text[pos:]
