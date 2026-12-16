#!/bin/bash
# Double-click launcher for the fNIRS breathing study. Opens the start menu
# (launcher.py), from which the experiment or the data viewer is chosen.
#
# Finds its own folder, so the project can be moved or renamed and this keeps
# working. That also fixes the output-path trap: the experiment writes to the
# relative path `data`, so it must run with the project root as the working
# directory or session CSVs land somewhere else.
#
# The menu is started on its own, so this Terminal window closes as soon as the
# menu is up and closing it can't stop a session. If the menu can't start, the
# window stays with the reason: one that vanishes takes the error with it.

set -u

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="/usr/local/bin/python3.11"

fail() {
    echo
    echo "$1"
    echo
    echo "Press Return to close this window."
    read -r _
    exit 1
}

cd "$PROJECT_DIR" || fail "Could not enter the project folder: $PROJECT_DIR"

[ -f "launcher.py" ] && [ -f "main.py" ] || fail "launcher.py or main.py is missing from $PROJECT_DIR.
This file must stay in the same folder as them."

[ -x "$PYTHON" ] || fail "No Python interpreter at: $PYTHON

The experiment needs the interpreter that has pygame installed. If Python
moved, update the PYTHON line near the top of this file.
See docs/running-the-experiment.md."

"$PYTHON" -c "import pygame" >/dev/null 2>&1 || fail "pygame is not installed for: $PYTHON

Install it with:
    $PYTHON -m pip install pygame"

"$PYTHON" -c "import tkinter" >/dev/null 2>&1 || fail "tkinter is missing for: $PYTHON
The start menu needs it. To run the experiment without the menu:
    cd \"$PROJECT_DIR\" && $PYTHON main.py"

echo "Opening the fNIRS study menu from: $PROJECT_DIR"
echo "Pilot session files: $PROJECT_DIR/data"
echo "Study session files: the study folder, chosen on a session's first screen"

# The menu's output goes here (git-ignored, with the pilot data).
LOG="$PROJECT_DIR/data/launcher.log"
mkdir -p "$PROJECT_DIR/data"
# --dev opens the dev version (analysis windows); a copy without dev_only/
# (the released one) ignores it and opens the released menu.
"$PYTHON" -c 'import os, sys; os.setsid(); os.execv(sys.executable, [sys.executable, "launcher.py"] + sys.argv[1:])' --dev \
    </dev/null >"$LOG" 2>&1 &
MENU=$!

# A menu that can't start ends within a second; say why instead of closing.
sleep 1
if ! kill -0 "$MENU" 2>/dev/null; then
    wait "$MENU"
    STATUS=$?
    [ "$STATUS" -ne 0 ] && fail "The study menu could not start (status $STATUS):
$(tail -n 15 "$LOG")"
fi

# Close this window, found by its tty (never "the front window"), from a process
# of its own so Terminal doesn't ask whether to stop it. If macOS refuses, the
# window just stays open.
"$PYTHON" -c 'import os, sys, time; os.setsid(); time.sleep(0.5); os.execv("/usr/bin/osascript", ["osascript", "-e", sys.argv[1]])' \
    "tell application \"Terminal\"
        repeat with w in windows
            repeat with t in tabs of w
                if tty of t is \"$(tty)\" then
                    close w
                    return
                end if
            end repeat
        end repeat
    end tell" </dev/null >/dev/null 2>&1 &

exit 0
