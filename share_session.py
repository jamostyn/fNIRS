"""Copy chosen files from the study folder into the project, so they can be
worked on there. The only way study data gets in, and only the files picked.

From the start menu ("Copy study files into the project..."): a file window
opens in the study folder, the list of what will be copied is shown, and only
then are copies made in TARGET. Questionnaire files (answers about the person)
are left out unless a second question, whose default is No, is answered Yes.
Nothing is ever overwritten and the originals are only read.

Standard library only. The decisions are plain functions; run() wires the
windows to them.
"""

import filecmp
import os
import shutil
from typing import NamedTuple

import app_paths
import safe_paths
import session_files
import session_kind
import study_folder

LABEL = "Copy study files into the project..."
# With no data folder named: inside the git-ignored data/ folder, apart from the pilot sessions.
# With one named: its pilot/shared_from_study (target_folder). Files keep their STUDY- names.
TARGET = os.path.join(app_paths.home_dir(), "data", "shared_from_study")
FOLDER_NAME = "shared_from_study"
# How a questionnaire file is recognised: its name, or (renamed) its columns.
QUESTIONNAIRE_NAME = "demographics"
QUESTIONNAIRE_COLUMNS = ("question", "answer")
HEAD_LINES = 5          # its column names are on line 3

NEW, SAME, DIFFERENT = "new", "same", "different"


class Copy(NamedTuple):
    source: str
    target: str
    state: str          # NEW, SAME (already copied) or DIFFERENT (another file has that name)


def some(names, most):
    """At most `most` names and how many more there are: system messages don't scroll."""
    names = list(names)
    more = [f"and {len(names) - most} more"] if len(names) > most else []
    return names[:most] + more


def is_questionnaire(path):
    if QUESTIONNAIRE_NAME in os.path.basename(path).lower():
        return True
    with open(path, encoding="utf-8", errors="replace") as fh:
        lines = [fh.readline() for _ in range(HEAD_LINES)]
    return any(line.strip().lower().split(",")[-2:] == list(QUESTIONNAIRE_COLUMNS) for line in lines)


def split(paths):
    """(files to copy, questionnaire files) from the picked paths. The note a
    rescued session carries stays behind: it names folders on this computer."""
    picked = [p for p in paths if os.path.basename(p) != session_files.NOTE_NAME]
    personal = [p for p in picked if is_questionnaire(p)]
    return [p for p in picked if p not in personal], personal


def target_folder():
    """(folder, problem): where copies go."""
    root, problem = session_kind.pilot_root(None)
    if problem:
        return None, problem
    return (TARGET if root is None else os.path.join(root, FOLDER_NAME)), None


def plan(paths, target=None):
    """Where each file goes: a folder per session under TARGET, as in the study folder."""
    target = TARGET if target is None else target
    copies = []
    for source in paths:
        session = os.path.basename(os.path.dirname(source))
        folder = os.path.join(target, session) if session.startswith(session_kind.STUDY_PREFIX) else target
        goal = os.path.join(folder, os.path.basename(source))
        state = NEW
        if os.path.exists(goal):
            state = SAME if filecmp.cmp(source, goal, shallow=False) else DIFFERENT
        copies.append(Copy(source, goal, state))
    return copies


def describe(copies):
    """The list the person says yes to: every file and what happens to it."""
    notes = {NEW: "", SAME: "   (already there)",
             DIFFERENT: "   (NOT copied: another file with this name is there)"}
    return "\n".join(f"{os.path.basename(c.source)}{notes[c.state]}" for c in copies)


def copy(copies):
    """Copy the new ones, each compared with its original before it gets its
    name. Returns how many; raises OSError at the first that can't be copied."""
    done = 0
    for c in copies:
        if c.state != NEW:
            continue
        os.makedirs(os.path.dirname(c.target), exist_ok=True)
        part = c.target + ".part"
        try:
            shutil.copy2(c.source, part)
            if not filecmp.cmp(c.source, part, shallow=False):
                raise OSError(f"the copy of {os.path.basename(c.source)} differs from the original")
            os.link(part, c.target)   # unlike a rename, refuses to replace a file
        finally:
            if os.path.exists(part):
                os.remove(part)
        done += 1
    return done


def run(parent):
    """The whole action, from the start menu. Returns a line for its status text."""
    from tkinter import filedialog, messagebox

    title = LABEL.rstrip(".")
    folder, problem = study_folder.usable()
    if problem:
        messagebox.showerror(title, safe_paths.safe(problem), parent=parent)
        return ""
    target, problem = target_folder()
    if problem:
        messagebox.showerror(title, safe_paths.safe(problem), parent=parent)
        return ""
    paths = filedialog.askopenfilenames(
        parent=parent, initialdir=folder, title="Choose the study files to copy into the project")
    if not paths:
        return ""
    try:
        files, personal = split(paths)
        if personal and messagebox.askyesno(
                title, "These files hold a participant's answers about themselves:\n\n"
                + "\n".join(some((os.path.basename(p) for p in personal), 8))
                + "\n\nCopy them too? No leaves them in the study folder and copies only the rest.",
                default="no", icon="warning", parent=parent):
            files += personal
        copies = plan(files, target)
        if not copies:
            return "Nothing was copied."
        if not ConfirmDialog(parent, title, copies, target).confirmed:
            return "Nothing was copied."
        return safe_paths.safe(f"{copy(copies)} file(s) copied to {target}")
    except OSError as err:
        messagebox.showerror(title, safe_paths.safe(
            f"Not everything was copied: {err}\n\nThe study files are unchanged."), parent=parent)
        return ""


class ConfirmDialog:
    """Every file that will be copied, in a list that scrolls; the buttons don't."""

    def __init__(self, parent, title, copies, target=TARGET):
        import tkinter as tk

        self.confirmed = False
        self.top = top = tk.Toplevel(parent)
        top.title(title)
        top.transient(parent)
        n = sum(c.state == NEW for c in copies)
        buttons = tk.Frame(top)
        buttons.pack(side="bottom", pady=(6, 14))
        tk.Button(buttons, text="Copy", width=10, command=self._yes,
                  state="normal" if n else "disabled").pack(side="left", padx=4)
        tk.Button(buttons, text="Cancel", width=10, command=top.destroy).pack(side="left", padx=4)
        tk.Label(top, justify="left", wraplength=520, padx=16, pady=12, text=(
            f"{n} file(s) will be copied to\n{safe_paths.safe(target)}\n\n"
            "Nothing is overwritten, and the study files stay as they are.")).pack(side="top", anchor="w")
        middle = tk.Frame(top, padx=16)
        middle.pack(side="top", fill="both", expand=True)
        bar = tk.Scrollbar(middle)
        bar.pack(side="right", fill="y")
        self.list = tk.Text(middle, width=72, height=min(12, len(copies) + 1), wrap="char",
                            yscrollcommand=bar.set)
        self.list.pack(side="left", fill="both", expand=True)
        bar.config(command=self.list.yview)
        self.list.insert("1.0", describe(copies))
        self.list.config(state="disabled")
        top.update_idletasks()
        top.minsize(top.winfo_reqwidth(), top.winfo_reqheight())
        top.grab_set()
        parent.wait_window(top)

    def _yes(self):
        self.confirmed = True
        self.top.destroy()
