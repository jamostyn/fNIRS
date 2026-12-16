"""Start menu: run the experiment (released mode); in dev mode (`launcher.py --dev`, dev_mode.py)
also the quick test and the analysis windows.

Each choice runs as its own process. pygame (experiment) and Tk/matplotlib
(this menu, the viewer) all want the macOS main thread, and sharing one process
between them is fragile; separate processes also mean the experiment runs
exactly as main.py does on its own, which is what its tests cover.
"""

import os
import subprocess
import sys
import tempfile

import app_main
import app_paths
import dev_mode
import safe_paths
import session_files
import session_kind
import share_session

PROJECT_DIR = app_paths.SOURCE_DIR
# Children run here, so the relative `data/` path in config lands in the right
# place: the project folder from source, ~/fNIRS Experiment in the packaged app.
WORK_DIR = app_paths.home_dir()
STDERR_TAIL_CHARS = 1500  # enough of a traceback to show the actual error line
POLL_MS = 300             # how often the menu checks whether a child has exited

EXPERIMENT_LABEL = "Run experiment"
NBACK_LABEL = "Run n-back + meditation"
QUICK_TEST_LABEL = "Quick test a condition..."
ANALYSIS_LABEL = "Analyse fNIRS data..."
PIPELINE_LABEL = "Process fNIRS step by step..."
SESSIONS_GROUP = "Run a session"
ANALYSIS_GROUP = "Analyse a recording"
STUDY_GROUP = "Study data"
EXPORT_FILETYPES = [("Oxysoft text export", "*.txt"), ("All files", "*")]
# Patterns must be "*" or a plain "*.ext". macOS has no file type for
# "_main.csv", and Tk 8.6 aborts the whole menu on it instead of raising.
SESSION_FILETYPES = [("Task session log (_main.csv)", "*.csv"), ("All files", "*")]


# From source, each program is its .py file run by this interpreter. In the
# packaged app there is neither, so the app runs itself with --program
# (app_main.py) -- sys.executable is then the app.

def _in_app(program, *args, python):
    return [python, app_main.PROGRAM_FLAG, program, *args]


def experiment_command(python=sys.executable, frozen=app_paths.FROZEN):
    if frozen:
        return _in_app("experiment", python=python)
    return dev_mode.pass_on([python, os.path.join(PROJECT_DIR, "main.py")])


def nback_command(python=sys.executable, frozen=app_paths.FROZEN):
    if frozen:
        return _in_app("nback", python=python)
    return dev_mode.pass_on([python, os.path.join(PROJECT_DIR, "nback_protocol.py")])


# The dev programs (dev mode only, never in the packaged app): started as modules from the project folder.

def viewer_command(export_path, python=sys.executable):
    return [python, "-m", "dev_only.analysis.viewer", export_path]


def pipeline_command(session_path, export_path, python=sys.executable, short_args=()):
    """short_args: the short-channel choice (dev_only.short_choice.command_args)."""
    return [python, "-m", "dev_only.analysis.pipeline_viewer", session_path, export_path, *short_args]


def quick_test_command(settings_path, python=sys.executable):
    return dev_mode.pass_on([python, "-m", "dev_only.quick_test", settings_path])


def write_settings_file(settings):
    """Quick-test settings to a temporary JSON file (outside the project).
    Returns its path; the caller deletes it once the test has finished."""
    import json

    from dev_only.quick_test_dialog import as_json

    fd, path = tempfile.mkstemp(prefix="quick_test_", suffix=".json")
    with os.fdopen(fd, "w") as fh:
        json.dump(as_json(settings), fh)
    return path


def pilot_folder():
    """Where the file windows open: the pilot data, never the study folder. If it
    isn't there yet, its parent: given a missing folder, macOS would open the
    last one used, which could be the study folder."""
    root, problem = session_kind.pilot_root(os.path.join(WORK_DIR, "data"))
    return root if root and os.path.isdir(root) else WORK_DIR


def waiting_text(rescue_root=app_paths.RESCUE_DIR):
    """What the menu says about study sessions saved outside the study folder."""
    names = session_files.rescued(rescue_root)
    if not names:
        return ""
    return (f"{len(names)} study session(s) must still be moved into the study folder: "
            f"{', '.join(share_session.some(names, 3))}\nThey are in {rescue_root}")


def failure_message(label, returncode, stderr_text):
    """What to tell the researcher when a child exits, or None if it was fine."""
    if returncode == 0:
        return None
    tail = stderr_text.strip()[-STDERR_TAIL_CHARS:] or "(no error output)"
    if returncode == session_files.EXIT_RESCUED:
        return tail  # session_files.moved_message: nothing failed, it is only elsewhere
    return f"{label} stopped with an error (exit code {returncode}).\n\n{tail}"


class Child:
    """A running experiment or viewer, with its error output kept in a file.

    stderr goes to a temporary file rather than a pipe: a pipe that is not read
    fills up and freezes the child, and nothing reads it while the child runs.
    """

    def __init__(self, label, command, spawn=subprocess.Popen):
        self.label = label
        self._stderr = tempfile.TemporaryFile(mode="w+")
        self.process = spawn(command, cwd=WORK_DIR, stderr=self._stderr)

    def poll(self):
        """None while running; otherwise a failure message or "" for success."""
        code = self.process.poll()
        if code is None:
            return None
        self._stderr.seek(0)
        message = failure_message(self.label, code, self._stderr.read())
        self._stderr.close()
        return message or ""


class LauncherWindow:
    """The Tk menu. Kept thin: everything decidable without a screen is above."""

    def __init__(self, root, spawn=subprocess.Popen):
        import tkinter as tk

        self.tk = tk
        self.root = root
        self.spawn = spawn
        self.children = []
        root.title("fNIRS Breathing Study")
        root.resizable(False, False)

        frame = tk.Frame(root, padx=40, pady=30)
        frame.pack()
        tk.Label(frame, text="fNIRS Breathing Study", font=("Helvetica", 20, "bold")).pack(pady=(0, 20))
        # Three groups, each about one thing: running sessions, analysing
        # recordings already made, and the study's own files. Quit stands apart.
        dev = dev_mode.IS_DEV   # the quick test and the analysis windows exist in dev mode only
        sessions = tk.LabelFrame(frame, text=SESSIONS_GROUP, padx=12, pady=6)
        sessions.pack(fill="x")
        # One text line high: with three groups, taller buttons would not fit a
        # small laptop's screen. As wide as the longest label.
        labels = (EXPERIMENT_LABEL, NBACK_LABEL, share_session.LABEL) + (
            (QUICK_TEST_LABEL, ANALYSIS_LABEL, PIPELINE_LABEL) if dev else ())
        width = max(len(label) for label in labels)

        def button(group, text, command):
            made = tk.Button(group, text=text, width=width, command=command)
            made.pack(pady=3)
            return made

        self.experiment_button = button(sessions, EXPERIMENT_LABEL, self.run_experiment)
        button(sessions, NBACK_LABEL, self.run_nback)
        if dev:
            button(sessions, QUICK_TEST_LABEL, self.open_quick_test)
            analysis = tk.LabelFrame(frame, text=ANALYSIS_GROUP, padx=12, pady=6)
            analysis.pack(fill="x", pady=(12, 0))
            button(analysis, ANALYSIS_LABEL, self.open_analysis)
            button(analysis, PIPELINE_LABEL, self.open_pipeline)
        study = tk.LabelFrame(frame, text=STUDY_GROUP, padx=12, pady=6)
        study.pack(fill="x", pady=(12, 0))
        button(study, share_session.LABEL, self.copy_study_files)
        tk.Button(frame, text="Quit", width=width, command=root.destroy).pack(pady=(18, 0))
        self.status = tk.Label(frame, text=waiting_text(), fg="gray30", wraplength=320, justify="left")
        self.status.pack(pady=(14, 0))

    def run_experiment(self):
        # Hidden while the session runs: it would otherwise sit behind the
        # fullscreen task, one stray click away from the participant.
        self.root.withdraw()
        self._start(Child("The experiment", experiment_command(), self.spawn), on_exit=self.root.deiconify)

    def run_nback(self):
        self.root.withdraw()  # out of the participant's way, as for the experiment
        self._start(Child("The n-back protocol", nback_command(), self.spawn),
                    on_exit=self.root.deiconify)

    def open_quick_test(self):
        from dev_only.quick_test_dialog import QuickTestDialog

        QuickTestDialog(self.root, on_start=self.run_quick_test)

    def run_quick_test(self, settings):
        path = write_settings_file(settings)

        def finished():
            self.root.deiconify()
            try:
                os.unlink(path)
            except OSError:
                pass  # already gone; nothing to clean up

        self.root.withdraw()  # same reason as the experiment: keep it out of the way
        self._start(Child("The quick test", quick_test_command(path), self.spawn), on_exit=finished)

    def copy_study_files(self):
        self.status.config(text=safe_paths.safe(share_session.run(self.root) or waiting_text()))

    def open_analysis(self):
        from tkinter import filedialog

        path = filedialog.askopenfilename(
            title="Choose an Oxysoft text export",
            initialdir=pilot_folder(),
            filetypes=EXPORT_FILETYPES,
        )
        if path:
            self.status.config(text=f"Viewer open: {os.path.basename(path)}")
            self._start(Child("The data viewer", viewer_command(path), self.spawn))

    def open_pipeline(self):
        """Two choices: the session, then its Oxysoft concentration export.
        The OD export is found beside the recording (analysis.oxysoft_od)."""
        from tkinter import filedialog

        session = filedialog.askopenfilename(
            title="1 of 2: choose the task session (<id>_main.csv)",
            initialdir=pilot_folder(), filetypes=SESSION_FILETYPES)
        if not session:
            return
        export = filedialog.askopenfilename(
            title="2 of 2: choose its Oxysoft concentration export (.txt)",
            initialdir=pilot_folder(), filetypes=EXPORT_FILETYPES)
        if not export:
            return
        short_args = self.ask_short_channels(export)
        if short_args is None:
            return
        self.status.config(text=f"Processing {os.path.basename(export)} (about 30 s)...")
        self._start(Child("The processing pipeline", pipeline_command(session, export, short_args=short_args),
                          self.spawn))

    def ask_short_channels(self, export):
        """The short-channel choice for this export, as viewer options; None if cancelled or unreadable."""
        from tkinter import messagebox

        from dev_only import short_choice

        try:
            channels = short_choice.export_channels(export)
        except Exception as err:   # a wrong file: say so here, not in a window that opens and closes
            messagebox.showerror("Cannot read the export", safe_paths.safe(f"{os.path.basename(export)}: {err}"))
            return None
        return short_choice.ask(self.root, channels)

    def _start(self, child, on_exit=None):
        self.children.append(child)
        self._watch(child, on_exit)

    def _watch(self, child, on_exit):
        message = child.poll()
        if message is None:
            self.root.after(POLL_MS, self._watch, child, on_exit)
            return
        self.children.remove(child)
        if on_exit:
            on_exit()
        self.status.config(text=waiting_text())
        if message:
            from tkinter import messagebox
            if child.process.poll() == session_files.EXIT_RESCUED:
                messagebox.showwarning("The session was saved in another place", safe_paths.safe(message))
            else:
                messagebox.showerror("Something went wrong", safe_paths.safe(message))


def main():
    try:
        import tkinter as tk
    except ImportError:
        print("This Python has no tkinter, which the start menu needs.\n"
              "To run the experiment directly:  python main.py", file=sys.stderr)
        return 1
    root = tk.Tk()
    LauncherWindow(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    safe_paths.install()   # the data folder never shows in an error
    sys.exit(main())
