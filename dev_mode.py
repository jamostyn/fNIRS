"""Dev mode or released mode, decided once, by the command that starts a program.

Dev mode is released mode plus the experimental parts in `dev_only/` (analysis
viewers, the quick test, the events file, spoken cues, dev tools). It is started
only by putting `--dev` on the command, e.g. `python3.11 main.py --dev` or
`python3.11 launcher.py --dev` (the start menu passes it on to what it starts):
never by a button, a setting or a file a user can reach.

The released copy leaves `dev_only/` out, so there `--dev` does nothing and IS_DEV
stays False: a part that is not there cannot be switched on. The flag is taken off
sys.argv so the programs' own argument handling never sees it.

Standard library only. Code that depends on the mode reads `dev_mode.IS_DEV` when it
runs (not when it is imported), so a test can set it.
"""

import os
import sys

FLAG = "--dev"
DEV_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dev_only")


def present():
    """Whether this copy has the dev parts at all (the released copy has not)."""
    return os.path.isdir(DEV_DIR)


def _started_with_flag():
    asked = FLAG in sys.argv
    while FLAG in sys.argv:
        sys.argv.remove(FLAG)
    return asked


IS_DEV = _started_with_flag() and present()


def pass_on(command):
    """A command for a program the start menu starts: with --dev when this one has it."""
    return [*command, FLAG] if IS_DEV else list(command)
