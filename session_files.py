"""Write a study session's files so that no answer is lost when the study
folder is. Standard library only.

Every row goes to the disk the moment it exists (the file is opened, added to
and closed) and is also kept in memory until the session ends. If a write fails
because the study folder has gone -- an unplugged disk, a folder moved or no
longer shared -- the WHOLE session so far is written to a new folder under the
rescue folder (app_paths.RESCUE_DIR) and the session goes on there. `check`
looks at the end whether everything really is on the disk.

logger.py decides which files there are and what their rows mean; this module
only moves text. Pilot sessions do not use it: they are written as they always
were. Own copy, as a class, of Gangs Experiment's gangs_v3/core/session_files.py.
"""

import os

NOTE_NAME = "RESCUED.txt"
# The session programs end with this code when a session went to the rescue
# folder; the start menu reads it and says where the session is.
EXIT_RESCUED = 4


class SessionFiles:
    """The files of one session in `folder`, which must exist and be its own."""

    def __init__(self, folder, rescue_root):
        self.folder = folder
        self.rescue_root = rescue_root
        self.moved_to = None
        self._only_in_memory = None   # why, once both places failed
        self._texts = {}      # file name -> every piece of text written so far

    def path(self, name):
        """Where the file is now (it changes if the session had to move)."""
        return os.path.join(self.moved_to or self.folder, name)

    def open(self, name):
        """A new file to write to; refuses one that already exists."""
        if name in self._texts or os.path.exists(self.path(name)):
            raise FileExistsError(f"{self.path(name)} is already there; it is never written over.")
        self._texts[name] = []
        self.add(name, "")
        return _File(self, name)

    def add(self, name, text):
        """Write one piece of text. Never raises for a lost folder: if even the
        rescue folder fails, the session goes on in memory and `check` tries again."""
        self._texts[name].append(text)
        if self._only_in_memory:
            return
        try:
            _write(self.path(name), "a", text)
        except OSError as err:
            try:
                self._move(err)
            except OSError:
                self._only_in_memory = err

    def check(self):
        """At the end: is everything really in the folder? A disk pulled out can
        take writes that seemed to succeed. If anything is missing or
        different, the whole session is written to the rescue folder. Raises
        OSError only if that fails too."""
        if self._only_in_memory:
            return self._move(self._only_in_memory)
        if self.moved_to:
            return
        for name, parts in self._texts.items():
            try:
                with open(self.path(name), newline="", encoding="utf-8") as fh:
                    same = fh.read() == "".join(parts)
            except (OSError, UnicodeDecodeError) as err:
                return self._move(err)
            if not same:
                return self._move(f"{name} was not saved completely")

    def _move(self, why):
        """Write the whole session into a new rescue folder and go on there. The
        folder is always new: an earlier rescue is never written into."""
        os.makedirs(self.rescue_root, exist_ok=True)
        base = os.path.join(self.rescue_root, os.path.basename(self.folder))
        n = 1
        while True:
            folder = base if n == 1 else f"{base}_{n}"
            try:
                os.mkdir(folder)
                break
            except FileExistsError:
                n += 1
        for name, parts in self._texts.items():
            _write(os.path.join(folder, name), "w", "".join(parts))
        _write(os.path.join(folder, NOTE_NAME), "w", (
            f"The study folder could not be written to during this session ({why}).\n\n"
            f"This folder holds the whole session, from its start.\n\n"
            f"First folder, which may stop early or end in half a line:\n{self.folder}\n\n"
            f"Move this whole folder into the study folder. If the first folder is there, "
            f"keep both and rename one; don't merge them.\n"))
        self.moved_to = folder


class _File:
    """What csv.writer needs of a file; nothing stays open between rows."""

    def __init__(self, files, name):
        self._files, self._name = files, name

    def write(self, text):
        self._files.add(self._name, text)

    def flush(self):
        pass                          # add() has already closed the file

    def close(self):
        pass


def _write(path, mode, text):
    with open(path, mode, newline="", encoding="utf-8") as fh:
        fh.write(text)


def moved_message(folder):
    """What the researcher is told when a session went to the rescue folder."""
    return (f"The study folder could not be written to during this session, so the whole session "
            f"was saved here instead:\n\n{folder}\n\nNothing is missing from it. Move that folder "
            f"into the study folder ({NOTE_NAME} inside says more).")


def rescued(rescue_root):
    """Names of the sessions waiting in the rescue folder, or []."""
    try:
        return sorted(n for n in os.listdir(rescue_root) if os.path.isdir(os.path.join(rescue_root, n)))
    except OSError:
        return []
