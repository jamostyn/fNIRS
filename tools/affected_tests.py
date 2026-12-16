"""Prints the command line for the tests covering what changed (affected tier): tests/<module>.py for
each changed <module>.py, plus the changed test files, with FNIRS_SKIP_SLOW=1 so tests marked @slow
(over 2 s; tests/__init__.py) are skipped. Name modules to ask for them instead. FULL = run everything.

    python3 tools/affected_tests.py            # changed since the last commit
    python3 tools/affected_tests.py launcher nback
"""

import os
import subprocess
import sys

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def changed():
    out = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=PROJECT, capture_output=True,
                         text=True, check=True).stdout
    return [line[3:].strip().strip('"') for line in out.splitlines()]


def modules(names):
    found = set()
    for name in names:
        stem = os.path.splitext(os.path.basename(name))[0]
        if not name.endswith(".py") and "/" in name:
            continue
        for dirpath, _, files in os.walk(os.path.join(PROJECT, "tests")):
            for f in files:
                if f.startswith("test_") and f.endswith(".py") and (stem in f or f[:-3] == stem):
                    rel = os.path.relpath(os.path.join(dirpath, f[:-3]), PROJECT)
                    found.add(rel.replace(os.sep, "."))
    return sorted(found)


def main(argv):
    names = argv or [os.path.basename(p) for p in changed() if p.endswith(".py")]
    mods = modules(names)
    if not mods:
        print("FULL")
        return 0
    print("FNIRS_SKIP_SLOW=1 SDL_VIDEODRIVER=dummy /usr/local/bin/python3.11 -m unittest " + " ".join(mods))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
