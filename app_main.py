"""Entry point of the packaged Mac app (built by tools/build_app.sh).

With no arguments it opens the start menu. The start menu runs each program
as a separate process (launcher.py says why). Inside the app there is no
Python interpreter or .py file to hand to a new process, so the app runs
itself again with `--program <name>`, and this file hands over to that
program's main(). From source, nothing here is used: the menu runs the .py
files as before.
"""

import importlib
import os
import sys

import app_paths
import dev_mode
import safe_paths

PROGRAM_FLAG = "--program"
# Program name -> the module whose main() runs it. The modules are imported
# by name here, which the bundler cannot see, so tools/fnirs_experiment.spec
# reads this table for its hidden imports.
PROGRAMS = {
    "menu": "launcher",
    "experiment": "main",
    "nback": "nback_protocol",
    "check": "app_check",
}
# Dev programs: only in dev mode (dev_mode.py), never in the packaged app.
if dev_mode.IS_DEV:
    PROGRAMS.update({
        "quick_test": "dev_only.quick_test",
        "viewer": "dev_only.analysis.viewer",
        "pipeline": "dev_only.analysis.pipeline_viewer",
        "study_folder": "dev_only.tools.study_folder_check",   # is the study folder named, there and writable?
    })


def run(argv):
    """Run the program named in argv (the start menu when none is). Returns an exit code."""
    if argv[:1] != [PROGRAM_FLAG]:
        name, args = "menu", []
    elif len(argv) < 2 or argv[1] not in PROGRAMS:
        print(f"Usage: {PROGRAM_FLAG} <{'|'.join(PROGRAMS)}> [arguments]", file=sys.stderr)
        return 2
    else:
        name, args = argv[1], argv[2:]
    module = importlib.import_module(PROGRAMS[name])
    sys.argv = [sys.argv[0], *args]  # the programs read their own arguments from sys.argv
    result = module.main()
    return result if isinstance(result, int) else 0


def enter_home():
    """Work from the data folder, so every relative `data/...` path lands there."""
    home = app_paths.home_dir()
    try:
        os.makedirs(home, exist_ok=True)
        os.chdir(home)
    except OSError as err:
        print(safe_paths.safe(f"Cannot use the data folder {home}: {err.strerror}"), file=sys.stderr)
        return False
    return True


def main():
    if app_paths.FROZEN and not enter_home():
        return 1
    return run(sys.argv[1:])


if __name__ == "__main__":
    safe_paths.install()   # the data folder never shows in an error
    sys.exit(main())
