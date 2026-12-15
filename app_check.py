"""Self-check for an installed copy of the app: does everything it needs work
on this Mac? Prints one line per check and exits non-zero if any failed.

    "/Applications/fNIRS Experiment.app/Contents/MacOS/fNIRS Experiment" --program check

Runs without opening a window or making a sound (pygame's dummy drivers), so
it checks that things load, not how they look. tools/build_app.sh runs it on
every build.
"""

import io
import os
import sys
import tempfile

import app_paths
import dev_mode
import safe_paths


def check_task_code():
    import app_main
    import importlib
    for name, module in app_main.PROGRAMS.items():
        if name != "check":
            importlib.import_module(module)
    return f"{len(app_main.PROGRAMS) - 1} programs load"


def check_display_and_fonts():
    import pygame
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((64, 64))
    width = pygame.font.SysFont(None, 40).render("Breathe in", True, (255, 255, 255)).get_width()
    if width <= 0:
        raise RuntimeError("text rendered with no width")
    return "pygame display and fonts"


def check_voice_cues():
    from dev_only.voice import VoiceCues
    cues = VoiceCues.load()
    return ", ".join(f"{phase} {sound.get_length():.2f} s" for phase, sound in cues.sounds.items())


def check_menu_toolkit():
    import tkinter
    return f"Tk {tkinter.Tcl().eval('info patchlevel')}"


def check_analysis():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy
    import pandas
    import scipy.signal  # noqa: F401
    fig = plt.figure()
    fig.add_subplot().plot(numpy.arange(3))
    fig.savefig(io.BytesIO(), format="png")
    return f"numpy {numpy.__version__}, pandas {pandas.__version__}, matplotlib {matplotlib.__version__}"


def app_bundle():
    """The .app folder this is running from, or None from source.
    The executable sits at <name>.app/Contents/MacOS/<name>."""
    if not getattr(sys, "frozen", False):
        return None
    return os.path.realpath(os.path.join(os.path.dirname(sys.executable), "..", ".."))


def check_data_folder():
    """Where pilot data goes: the data folder if one is named (never made here: a lost disk must be
    noticed), else `data` under the program's folder."""
    import session_kind
    place = session_kind.pilot_for(os.path.join(app_paths.home_dir(), "data"))
    if place.blocked:
        raise RuntimeError(place.blocked)
    folder = place.root
    bundle = app_bundle()
    if bundle and os.path.realpath(folder).startswith(bundle + os.sep):
        raise RuntimeError(f"data would be saved inside the app ({folder}), which breaks it")
    if place.preset_dir:
        folder = os.path.dirname(folder)      # the data folder itself; its pilot folder is made by the first session
    else:
        os.makedirs(folder, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder):
        pass
    return safe_paths.safe(f"can save to {folder}")


CHECKS = [
    ("Task code", check_task_code),
    ("Display and fonts", check_display_and_fonts),
    ("Start menu (Tk)", check_menu_toolkit),
    ("Data folder", check_data_folder),
]
# Dev mode only (dev_mode.py): the spoken cues and the analysis libraries are dev features.
DEV_CHECKS = [
    ("Voice cues", check_voice_cues),
    ("Analysis libraries", check_analysis),
]


def main():
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    failures = 0
    for label, check in CHECKS + (DEV_CHECKS if dev_mode.IS_DEV else []):
        try:
            print(f"ok    {label}: {check()}")
        except Exception as err:  # noqa: BLE001 -- report every failure, then carry on
            failures += 1
            print(safe_paths.safe(f"FAIL  {label}: {type(err).__name__}: {err}"))
    print("All checks passed." if not failures else f"{failures} check(s) failed.")
    sys.stdout.flush()
    return 1 if failures else 0


if __name__ == "__main__":
    safe_paths.install()   # the data folder never shows in an error
    sys.exit(main())
