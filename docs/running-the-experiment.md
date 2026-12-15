# Running a session

## The Mac app (another Mac, by flash drive)

A self-contained app that needs no Python or anything else installed:

1. On this Mac, build it (about a minute and a half):

   ```bash
   "/path/to/fNIRS/tools/build_app.sh"
   ```

   It builds `dist/fNIRS Experiment.app`, runs its self-check, and packs it
   into **`dist/fNIRS Experiment.dmg`** (~77 MB).
2. Copy the **`.dmg`** (not the `.app`) to the flash drive. One file survives
   any drive format; an app copied loose onto a FAT32/exFAT drive can lose the
   internal links it needs.
3. On the study Mac, double-click the `.dmg` and drag **fNIRS Experiment** onto
   **Applications**. Eject the image.
4. Open it from Applications. It shows the same start menu as
   `Run Experiment.command`.

**Requirements:** a Mac with Apple silicon (M1 or later) running macOS 14
Sonoma or later. It was built on Apple silicon and will not open on an Intel
Mac.

**Where data goes:** `~/fNIRS Experiment/data/` in the home folder of whoever
is logged in (sessions, `test_runs/`, `timing_presets/`), never inside the
app. Back that folder up; replacing the app does not touch it.

**If macOS refuses to open it** ("cannot be verified" / "unidentified
developer"): the app is not signed with an Apple developer certificate. Open
System Settings → Privacy & Security, scroll to the message about fNIRS
Experiment, click **Open Anyway**. Once per Mac. Files copied from a flash drive
usually are not flagged at all; ones that were downloaded or AirDropped are.

**Check an installed copy** (no window, no sound, a few seconds):

```bash
"/Applications/fNIRS Experiment.app/Contents/MacOS/fNIRS Experiment" --program check
```

Each line should start with `ok`; the last says `All checks passed.` It checks
that every program loads, the display and fonts, the menu
toolkit, and that the data folder can be saved to.

**Rebuild after any change** -- code or settings in `config.py`.
The app holds a copy of both from build time.

## Launch

### Double-click (normal use)

**`Run Experiment.command`** in the project root. Double-click it in Finder.
It opens the **start menu**: *Run experiment*, *Run n-back + meditation*,
*Copy study files into the project...*, or *Quit*. (Dev mode, `launcher.py --dev`, adds the
quick test and the analysis windows.) The menu hides while a
session runs and comes back when it ends. The Terminal window closes by itself once
the menu is up; the menu's own messages go to `data/launcher.log`.

It resolves its own folder, so the project can be moved or renamed without
breaking it -- and it cannot write session files to the wrong place, which a
bare `python3.11 main.py` from the wrong directory can.

Before launching it checks that the interpreter exists, that pygame is
installed for it, and that `main.py` is beside it; each failure prints a plain
message and keeps the window open.

Two first-run frictions, both one-time:

- macOS Gatekeeper may refuse to open it ("unidentified developer"). Right-click
  the file, choose Open, then Open again. Unverified -- there is no GUI in the
  environment this was written in.
- The self-close asks for permission to control Terminal. Denying it is
  harmless: the window stays open and can be closed by hand at any time; that
  doesn't stop the menu or a session.

### From a terminal

One command, runs from anywhere, returns you to the prompt when the session
ends:

```bash
cd "/path/to/fNIRS" && /usr/local/bin/python3.11 main.py
```

To also close the terminal tab once the session finishes, replace the
interpreter call with `exec` so the shell is replaced by the app and nothing is
left behind when it exits:

```bash
cd "/path/to/fNIRS" && exec /usr/local/bin/python3.11 main.py
```

Whether the tab/window actually disappears is a terminal preference, not
something the app controls. macOS Terminal.app defaults to leaving the window
open ("Shell > When the shell exits"); iTerm2 defaults to closing it. Unverified
on the author's setup.

`python3` on this machine resolves to Homebrew Python 3.14, which does **not**
have pygame. Verified 2026-09-18: the plain `python3 main.py` command fails
with `ModuleNotFoundError: No module named 'pygame'`. Use the full path above,
or set up a virtualenv.

The `cd` is not cosmetic. `OUTPUT_DIR` is the relative path `data`, so
launching from elsewhere writes the session files elsewhere.

## How a session ends

The app closes itself. After the last trial it shows "Session complete" for
`END_SCREEN_DURATION_S` (5 s), then shuts pygame down and the process exits,
returning the terminal. Verified 2026-10-09 by driving a full session with
shortened trials: `main()` returned on its own and both CSVs were written.

`Esc` during the end screen skips the hold. `Esc` or closing the window
*during a trial* aborts the session immediately — rows already written are
flushed and kept, but no `session_end` row is logged, which is how an aborted
run is told apart from a complete one.

If the app is ever still on screen with no countdown moving, it is hung, not
finishing — the end screen never lasts more than a few seconds.

## Pre-session checks

Not covered by automated tests — no display in the test environment. Do these
by hand on the study machine:

- [ ] Window opens fullscreen on the participant's display.
- [ ] The circle at full inhale touches neither the label nor the countdown
      (it sizes itself to screens under 840 px high).
- [ ] Setup menu dropdowns respond to clicks and cycle their values.
- [ ] Calibration keys respond (tap: `Space`; manual: `Q`/`W`, `A`/`S`).
- [ ] `P` pauses and resumes.
- [ ] Mouse clicks pick flowers in the rest scene.
- [ ] `Esc` exits and returns you to the desktop.
- [ ] `data/` is writable — confirm the CSVs and `_events.tsv` appear after a short test run.
- [ ] With fNIRS: the task Mac and the Oxysoft PC show the same time (to the
      second) and time zone, and Oxysoft is recording before calibration starts.
- [ ] For the 2-back protocol: a keyboard within the participant's reach,
      with F and J identifiable; confirm both register during practice.
- [ ] Demographics: typing appears in the answer box (including capitals),
      and the mouse can click answers — text entry was tested with synthetic
      events only.
- [ ] `Run Experiment.command` launches from a Finder double-click (clear
      Gatekeeper once with right-click → Open if refused).
- [ ] Its Terminal window closes by itself once the menu is up.
- [ ] For a study: the first screen accepts "Study session" and the band on the
      setup screen names the right folder.

Run the suite first; it catches the logic faults, not the display ones:

```bash
SDL_VIDEODRIVER=dummy /usr/local/bin/python3.11 -m unittest discover -s tests -t .
```

## Pilot or study

The first screen of every session asks **Pilot session** or **Study session**;
nothing is chosen beforehand. The setup screen then shows the choice in a band
across the top, blue for pilot, red with a white line for study, with the folder
it saves in. Back returns to the question. Participants never see either screen's
band. Quick tests are always kept with the pilot data (in `test_runs/` there).

The data folder (study sessions, and the pilot sessions in its `pilot/` folder) is named once per
computer: by the owner's data-folder tool (the hidden pointer), or by the environment variable
`FNIRS_DATA_FOLDER`, or by a text file `data_folder.local.txt` in the project folder (for the
app: in its own folder `fNIRS Experiment` in the home folder) whose one line is the folder's full path; in that order. Without
one, pilot sessions go in `data/` and study sessions can't start. If it isn't there or can't be
written to, the screen says why (the path shows as `[data path]`) and neither kind starts. To check beforehand, without a session:

```bash
/usr/local/bin/python3.11 study_folder.py
"/Applications/fNIRS Experiment.app/Contents/MacOS/fNIRS Experiment" --program study_folder
```

If the folder disappears during a session, the session goes on and is kept on
this computer; the start menu says where, until it has been moved.

**Copy study files into the project...** on the start menu: pick the files; the
list of what will be copied is shown first. Questionnaire files are left out
unless you say yes to a second question. Copies go to `shared_from_study/` in the pilot folder (`data/` when no data folder is named),
nothing is overwritten, and the study files stay as they are.

## Setup menu

Eight click-to-cycle dropdowns in two columns, then Start. Settings that do
not apply to the current choices are greyed out ("n/a") and recorded as
`None`.

| Dropdown | Options | Effect |
|---|---|---|
| Rest first | No / Yes | Yes opens with a rest before every condition; No puts rests only between conditions. |
| Speeds | Both / Normal only / Slow only | Which speed blocks run. One speed = 2 conditions. |
| Slow first | No / Yes | Which speed block runs first. Only with both speeds. |
| Ujjayi first | No / Yes | Technique order inside every block. |
| Calibration | Tap / Manual / Saved timings | See `docs/calibration.md`. Saved timings skip calibration. |
| Trial count (tap) | 5 / 10 / 15 / 20 | Breaths recorded per tap calibration. Only in tap mode. |
| Saved timings | presets, newest first | Which preset to pace from. Only in Saved timings mode. |

If Start can't proceed (Saved timings with no preset, or a preset missing a
speed the session needs) the reason appears above the button.

With both speeds, Rest first, Slow first and Ujjayi first give eight
orderings. **The software does not track assignment
across participants** — keeping the counterbalance balanced is the
researcher's job. Record which cell each participant got.

## n-back + meditation protocol

**Run n-back + meditation** on the start menu. A short setup screen asks for
the task (**1-back or 2-back**, starting on 2-back; one choice for the whole
session, practice and both tests), the breathing technique used during meditation (regular or ujjayi) and voice
cues, which are **on by default**: a calm "Breathe in / Hold / Breathe out" at
each phase of the meditation. Then:

1. **Instructions and practice** — 20 trials with green/red feedback.
2. **n-back test 1** — 12 blocks of 15 letters (6 minutes of trials) with a
   15-second fixation cross between blocks: about 8¾ minutes.
3. **Calibration** — the same manual controls as the breathing study
   (`Q`/`W` inhale, `A`/`S` exhale, `[`/`]` and `;`/`'` holds, `0` no holds,
   `Enter` to lock), starting from the slow defaults. Aim for a comfortable,
   slowish breath; holds are optional. Saved automatically as a preset.
4. **Breathing and meditation** — 10 minutes following the circle at the
   calibrated breath, attention on the breath.
5. **n-back test 2** — same level and structure, new letters.
6. **Demographics** — the participant answers five questions on screen: age,
   gender, dominant hand, meditation experience, major. Click an answer,
   press its number or use the arrow keys; type in the box; Enter or Next
   moves on, Back returns.
   Every question has "Prefer not to say". `Esc` still quits — answers are
   saved only after the last question.

Each screen waits for the researcher's SPACE, which is the moment to check the
participant is ready. The participant answers **every** letter: **J** if it
matches the letter one back (1-back) or two back (2-back), **F** if not. The first key in each trial
counts. `P` pauses; a trial interrupted by a pause is excluded from the score.

Total ≈ 30 minutes plus calibration and questions. Files: `_main.csv`
(events and both tests' scores), `_nback.csv` (every trial),
`_demographics.csv` (answers; store it apart from the task data if your
ethics approval asks), `_events.tsv`, and an empty-bodied `_flowers.csv`.

## Session order

```
Setup menu
  -> Calibrate normal
  -> Calibrate slow
  -> "Calibration complete" -- researcher presses SPACE
  -> Trials: 4 conditions x 180 s, with 180 s rests
  -> "Session complete" (5 s, or Esc)
```

The wait after calibration is the point to start Oxysoft, since there is no
trigger link between the two systems.

Conditions: blue circle with `Normal Breathing` above it for regular, orange
with `Ujjayi Breathing` for ujjayi. Center label reads `Inhale` / `Hold` /
`Exhale`. Countdown at the bottom.

Rests: click flowers before they wilt. Score top-left, countdown top-right.
Performance is logged but the game exists to hold attention, not to measure it.

## During a session

| Key | Effect |
|---|---|
| `P` | Pause / resume. Freezes the trial clock — pause time does not count against the 180 s. |
| `Esc` | Quit immediately. |

In the breathing study the participant needs only the mouse, and only during
rests; all keys are the researcher's. In the 2-back protocol the participant
also uses **F** and **J** (see below).

`Esc` writes no `session_end`; whatever was logged up to that point is intact
and flushed. There is no resume — a quit session is over.

## After a session

Pilot sessions: files in `data/`, named for the launch timestamp. Study sessions:
the same files in a folder `STUDY-<timestamp>` in the study folder.

```
data/<YYYYMMDDHHMMSS>_main.csv
data/<YYYYMMDDHHMMSS>_flowers.csv
data/<YYYYMMDDHHMMSS>_events.tsv     (block timings, for the fNIRS merge)
data/<YYYYMMDDHHMMSS>_nback.csv      (2-back protocol only)
```

Check `session_end` is present in `_main.csv` — without it the run ended early.
Copy the files somewhere backed up. `data/` is gitignored, so version control
is not protecting them.

**For fNIRS:** start the blood-flow recording before the session's first block, and keep both
machines' clocks right and on the same time zone: the two records are aligned by clock time.
Hand markers in the recording software at block starts are worth adding as a check on the clocks.
The analysis is dev work (`dev_only/docs/`).

## If something goes wrong

**`ModuleNotFoundError: No module named 'pygame'`** — wrong interpreter. Use
the full path at the top of this file.

**Data written to the wrong place** — launched from outside the project root.

**Need windowed mode for development** — set `FULLSCREEN = False` in
`config.py`; it uses `WINDOW_SIZE`, default 1280x800. Change it back before
running a participant.
