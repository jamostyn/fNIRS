"""Collect the licence texts of everything the released app contains into notices/libraries/, so the
build puts them inside the app (tools/fnirs_experiment.spec). The build STOPS, naming each one, when a
text is missing.

The released app is the experiment itself, so it holds: pygame and the libraries inside its wheel
(SDL2 and the libraries SDL2 uses for text, sound and pictures), Python, and Tcl/Tk (the start menu).
The analysis libraries (numpy, scipy, pandas, matplotlib) belong to the dev part and are not in the app.

- Python and Tcl/Tk: the texts the installed Python carries, found on the building machine.
- pygame and the libraries inside its wheel carry no text in the package: the texts are kept in the
  project's `licenses/` folder (REQUIRED below says which files). Each file says where it came from.

Usage (from the project folder, before PyInstaller):  python tools/collect_notices.py
"""
import os
import shutil
import sys
import sysconfig

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXTS = os.path.join(ROOT, "licenses")
LIBRARIES = os.path.join(ROOT, "notices", "libraries")
# label -> file in licenses/ (kept in the project; each says where it came from)
REQUIRED = {
    "pygame (LGPL 2.1)": "pygame-LGPL-2.1.txt",
    "SDL2, SDL2_ttf, SDL2_mixer, SDL2_image (zlib)": "SDL2-zlib.txt",
    "libraries inside the pygame wheel (FreeType, libpng, libjpeg, libtiff, libwebp, libogg, libvorbis, "
    "libopus, libFLAC, libmpg123, libsndfile, zlib, and the others the wheel lists)": "pygame-wheel-libraries.txt",
    "pygame's default font (FreeSansBold, GNU FreeFont)": "freefont-GPL-3-font-exception.txt",
}


def python_text(stdlib=None, prefix=None):
    """Python's own licence text (in the library folder, or in the install folder), or None."""
    stdlib = stdlib or sysconfig.get_paths()["stdlib"]
    for folder in (stdlib, prefix or sys.base_prefix):
        path = os.path.join(folder, "LICENSE.txt")
        if os.path.isfile(path):
            return path
    return None


def tcl_tk_text(libraries=None):
    """The Tcl/Tk licence text (license.terms in Tk's or Tcl's library folder), or None. ``libraries``: the
    folders to look in (the running Tk's by default)."""
    if libraries is None:
        import tkinter
        tcl = tkinter.Tcl()
        library = tcl.eval("info library")
        libraries = [library, os.path.join(os.path.dirname(library), "tk" + tcl.eval("set tcl_version"))]
    for folder in libraries:
        for sub in ("", "demos"):
            path = os.path.join(folder, sub, "license.terms")
            if folder and os.path.isfile(path):
                return path
    return None


def sources(texts=TEXTS, python=python_text, tcl_tk=tcl_tk_text):
    """([(label, source file, name inside notices/libraries)], [labels with no text])."""
    found, missing = [], []
    for label, name in REQUIRED.items():
        path = os.path.join(texts, name)
        if os.path.isfile(path):
            found.append((label, path, name))
        else:
            missing.append(label)
    for label, finder, name in (("Python (PSF)", python, "Python-LICENSE.txt"),
                                ("Tcl/Tk", tcl_tk, "Tcl-Tk-license.terms")):
        path = finder()
        if path:
            found.append((label, path, name))
        else:
            missing.append(label)
    return found, missing


def collect(into=LIBRARIES, **where):
    """Copy every text into ``into``. Raises SystemExit naming each missing one (nothing is half built)."""
    found, missing = sources(**where)
    if missing:
        raise SystemExit("Licence texts missing for the released app (the build stops):\n  " + "\n  ".join(missing)
                         + f"\nPut the missing files of REQUIRED in {os.path.relpath(TEXTS, ROOT)}/ "
                           "(tools/collect_notices.py); Python and Tcl/Tk come from the installed Python.")
    if os.path.isdir(into):
        shutil.rmtree(into)
    os.makedirs(into)
    for _label, path, name in found:
        shutil.copyfile(path, os.path.join(into, name))
    return [name for _l, _p, name in found]


def main() -> int:
    for name in collect():
        print(f"collected {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
