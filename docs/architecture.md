# Architecture

Participant-facing task software for an fNIRS study on how breathing style
affects cerebral blood flow. It paces the participant's breathing, keeps them
engaged during rest, and writes a timestamped record of everything that
happened.

It does **not** talk to the blood-flow recording. That runs independently;
the two records are aligned offline by wall-clock timestamp.

## Released mode and dev mode

The released program is the experiment itself: sessions, calibration, tasks, questionnaires. Everything
else (the analysis windows, the quick test, spoken cues, dev tools) is **dev** and lives in
`dev_only/`, which the released copy and the packaged app leave out. Dev mode is started only by putting
`--dev` on a command (`python3.11 launcher.py --dev`, `python3.11 main.py --dev`); the start menu passes
it on. `dev_mode.IS_DEV` is read when code runs. `tests/test_dev_mode.py` runs both modes.
Dev parts are described in `dev_only/docs/`.

## The menu

```
Run Experiment.command
  └─ launcher.py            start menu (Tk)
       ├─ Run experiment             -> new process: main.py         (pygame)
       ├─ Run n-back + meditation    -> new process: nback_protocol.py (pygame)
       └─ Copy study files into the project... -> share_session.py (in the menu)
```

In dev mode the menu also has the quick test and the two analysis windows.

Each choice runs as its own process, started in the data folder's parent
(`app_paths.home_dir()`: the project folder from source).
pygame and Tk both want the macOS main thread; sharing one process
between them is fragile. Separate processes also mean the experiment runs
exactly as `main.py` does alone, which is what its tests cover. The menu hides
while the experiment runs (so a stray click cannot bring it in front of the
participant) and reappears when the session ends. A child that exits with an
error has the end of its error output shown in a dialog.

**Layer rule, tested in `tests/test_launcher_and_layers.py`:** experiment
modules never import `dev_only` or numpy/scipy/pandas/matplotlib at module level (dev parts are
imported inside a function that only dev mode calls); `launcher.py` imports neither side at module level.
`timings.py` and `presets.py` are the **shared layer**: standard library only,
used by both the pygame experiment and the Tk menu. Breath-timing facts both
sides need (limits, defaults, the rate formula, quick-test bounds) live there;
`config.py` re-exports them so they still appear in session headers. The task therefore keeps running even if a scientific
library is missing or broken. `app_paths.py` (where data goes), `study_folder.py`,
`session_files.py`, `session_kind.py` and `share_session.py` are shared too.

## Pilot and study data

```
main.py / nback_protocol.py
  kind_screen.set_up()      first screen: pilot or study? then the setup screen (Back/Forward)
    session_kind.pilot()    Place: data/, as always
    session_kind.study()    Place: the study folder, looked at only when "Study" is clicked
      study_folder.usable()   named? there? writable? room?
  main.open_logger(place)   Logger; for a study session writing through session_files
  main.finish(logger)       close, events file, check; exit code 4 if the session had to move
```

A `Place` is the one answer to "where does this session's data go": folder, saved
paces, ID prefix, header rows, rescue folder. Nothing else decides by kind. No
list, file window, analysis or test opens the study folder by itself; analysis
windows start in the pilot folder, and a person can go to a study file from there
(results are then saved beside that file). `share_session.py` is the only code
that copies from the study folder into the project. What is stored where:
`docs/data-formats.md`, "Pilot and study".

## The packaged Mac app

`tools/build_app.sh` bundles Python, pygame, Tk and the released code (nothing from `dev_only/`) into `dist/fNIRS Experiment.app` with PyInstaller
(recipe: `tools/fnirs_experiment.spec`), checks it, and packs a `.dmg`.

```
fNIRS Experiment.app  -> app_main.py
  no arguments                 -> launcher.main()       (start menu)
  --program experiment|nback|check [args]
                               -> that module's main()
```

Inside the app there is no interpreter or `.py` file for the menu to start, so
the menu's command builders (`launcher.experiment_command` etc.) start the app
itself with `--program <name>` when `app_paths.FROZEN` is set; from source they
are unchanged. `app_main.PROGRAMS` is the one table of program names, and the
spec reads it for its hidden imports. In the app, `app_main` first moves into
`~/fNIRS Experiment` so the relative `data/` paths land there; the app's own
folder is never written to (that would break its signature). `app_check.py` is
the self-check the build runs and a researcher can run on the study Mac.

## n-back + meditation protocol

A second protocol, `nback_protocol.py`, separate from the breathing study:

```
setup screen (1- or 2-back, technique; voice in dev mode)  menu.run_dropdown_screen
instructions + 20-trial practice with feedback nback.run_block(feedback=True)
n-back test 1: 12 blocks x 15 trials x 2 s     nback.run_test("pre")   ~8.75 min incl. 15 s rests
calibration: comfortable slowish breath       calibration.calibrate(speed="slow"), auto-saved preset
10 min breathing + meditation                 breathing.run_condition(duration_s=MEDITATION_DURATION_S)
n-back test 2: same level, fresh letters      nback.run_test("post")
demographics (participant answers)            demographics.run_questionnaire
end screen
```

About 30 minutes plus calibration. `nback.py` owns sequences (exact target
count per block, no accidental targets, at most 2 targets in a row, seeded),
scoring (hits, false alarms, omissions, d′ with the log-linear correction,
mean reaction time on correct trials, paused trials excluded) and the trial
loop. The loop reads input through a `poll` function so tests can feed it
keypresses. Every trial is written to `<id>_nback.csv` via
`Logger.open_table`, which shares the main file's clock.

The level (`NBACK_LEVELS`) is one choice per session, passed as `n` to the
practice and both tests: a pre/post comparison needs the same task twice.
Scoring does not depend on it, because each trial's target flag already says
what was correct.

Calibration comes after test 1 (changed 2026-10-30) so the baseline test is
not preceded by paced breathing. `demographics.py` asks the questions in
`config.DEMOGRAPHIC_QUESTIONS`, one per screen, every one declinable; its
`Form` holds the logic apart from drawing, and input comes through `poll`
as in the 2-back loop. Answers go to `<id>_demographics.csv` once the last
question is answered.

## Session flow

```
main.py
  ├─ kind_screen.set_up()         researcher picks pilot or study, then
  │    └─ menu.run_menu()         the 8 settings
  ├─ counterbalance.build_order() settings -> ordered trial list
  ├─ logger.Logger()              opens two CSVs, writes config snapshot
  ├─ presets.load()               only if "Saved timings" was chosen
  └─ experiment.run_experiment()
       ├─ for each speed the order uses (normal first):
       │     calibrate (tap or manual)  -- or take it from the loaded preset
       ├─ save fresh calibration as a preset named after the session
       ├─ wait for researcher SPACE
       └─ for each trial in order:
            ├─ rest      -> flower_game.run_rest()      180 s
            └─ condition -> breathing.run_condition()   180 s
```

With both speeds a session is 4 breathing conditions plus 3 or 4 rests: 21 or
24 minutes of trials, excluding calibration. With one speed it is 2
conditions plus 1 or 2 rests: 9 or 12 minutes. (`CONDITION_DURATION_S` and `REST_DURATION_S`
are both 180 in `config.py`.)

## The four conditions

Two factors crossed: breathing **speed** (normal, slow) x **technique**
(regular, ujjayi). Speeds are blocked — both normal conditions run together,
then both slow, or the reverse. Technique alternates within each block.

## Modules

| Module | Responsibility |
|---|---|
| `main.py` | Entry point. Inits pygame, runs the menu, stamps the participant ID, opens the logger, hands off. |
| `config.py` | Every tunable constant. No logic. |
| `menu.py` | Researcher setup screen: click-to-cycle dropdowns, Start button, the pilot/study band on top. |
| `kind_screen.py` | First screen: pilot or study; the band; Back and Forward between the two screens. |
| `session_kind.py` | Shared: what pilot and study mean for a session's files (`Place`). |
| `study_folder.py` | Shared: which data folder this computer names (environment variable, hidden pointer, `data_folder.local.txt`), and can it be used. |
| `safe_paths.py`, `shared_parts.py` | Shared: every message says `[data path]` for the data folder; loads the shared parts (`workspace_shared/` is a committed copy, bundled in the app). |
| `session_files.py` | Shared: writes a study session so that losing its folder loses nothing. |
| `share_session.py` | Copies picked study files into the project, questionnaire only when asked. |
| `counterbalance.py` | Turns three booleans into the ordered trial list. Pure. |
| `calibration.py` | Manual calibration: researcher adjusts inhale/exhale/holds live with keys while the participant follows the circle. |
| `tap_calibration.py` | Tap calibration: participant holds SPACE on each inhale; durations are averaged. Includes the results timeline graph. |
| `screen_fit.py` | Shared layout for text that may not fit: keep the usual layout if it clears, else spacing, line breaks, size (floors), the circle last. Used by manual calibration, wait screens, n-back instructions, setup labels. |
| `breathing.py` | `compute_phase()` (pure timing math) and `run_condition()` (the pacer scene). |
| `flower_game.py` | Rest scene: click flowers before they wilt. |
| `experiment.py` | Orchestrator. Dispatches calibration mode, then walks the trial list. |
| `pause.py` | Global pause accounting plus `scene_elapsed()`, which every timed scene uses. |
| `logger.py` | Two CSV writers, flushed on every row; study sessions through `session_files.py`. |
| `launcher.py` | Start menu. Runs the experiment (in dev mode also the quick test and the analysis windows) as a separate process in the project folder. |
| `timings.py` | Shared: breath-timing limits, defaults, validation, rate formula, quick-test bounds. |
| `presets.py` | Shared: save, load and list timing presets in `data/timing_presets/`. |
| `nback.py` | n-back task: sequences, timed trial loop, instructions. |
| `session_log.py` | Shared: reads `_main.csv` into epochs; writes `_events.tsv` at session end. |
| `nback_scoring.py` | Shared: n-back scoring and reading `_nback.csv` rows back. |
| `nback_protocol.py` | Entry point for the n-back + meditation protocol. |
| `demographics.py` | End-of-session questionnaire the participant answers on screen. |

Dependency direction is one-way: `config` <- everything; `breathing` <-
`calibration`, `tap_calibration`, `experiment`; `experiment` <- `main`. No
cycles. `timings`, `presets`, `session_log` and `nback_scoring` are standard-library only.

## The parameter chain

This is the seam most worth understanding. Calibration produces four floats
that fully determine what the participant breathes:

```
calibrate() / tap_calibrate()        -> (inhale_s, exhale_s, hold_in, hold_out)
experiment.run_experiment()          -> unpacks, picks per-trial by speed
breathing.run_condition()            -> passes through
breathing.compute_phase()            -> drives the circle
```

Order is positional at every hop and nothing type-checks it. A transposition
would pace people wrong while the CSV still reported the intended values.
`tests/test_experiment_wiring.py` guards this with four distinct values so any
permutation fails.

Tap mode always returns holds of `0.0`. The hold machinery stays in
`compute_phase` and in manual mode; it is inactive in tap mode, not removed.

New code carries the four as `timings.Timings`, a named tuple: it unpacks
positionally exactly like the old plain tuples, so the existing chain is
untouched, while presets and quick tests get named fields.

## Breath cycle model

Durations are set directly; rate is derived, never the input:

```
cycle  = inhale + hold_in + exhale + hold_out
BPM    = 60 / cycle
```

Phase order is `Inhale -> Hold -> Exhale -> Hold`. Either hold may be zero, in
which case that phase is skipped entirely. Adding a hold lengthens the cycle;
it never shortens the inhale or exhale. (This was a deliberate change from an
earlier BPM-driven design where holds were carved out of the breath time.)

The circle radius interpolates `CIRCLE_MIN_RADIUS` to the largest size that fits
the screen (`breathing.scene_layout`; `CIRCLE_MAX_RADIUS` from 840 px of height up)
across the inhale, holds at full during hold-in, reverses across the exhale,
and holds at empty during hold-out.

## Pause handling

`PauseManager.paused_total` accumulates across the whole session. Each scene
snapshots it on entry, then computes:

```
elapsed = (now - scene_start) - (paused_total - scene_pause_offset)
```

The snapshot is what stops an earlier scene's pause from being subtracted
twice. Pressing `P` blocks in an overlay loop until `P` again.

## Known imprecision

At an exact phase boundary, floating-point accumulation can report the
outgoing phase for one frame with a radius fraction of ~2e-16 instead of
switching. Observed at `t = inhale + hold_in + exhale` with
`(1.4, 2.2, 0.5, 0.7)`: returns `("Exhale", 2.2e-16)` where `("Hold", 0.0)`
would be expected. Visually identical — one frame at 60 Hz, radius rounds to
the same pixel. Documented so nobody chases it as a bug. It does mean a
`breath_phase` log row can occasionally land one frame off.

## What is not automated

pygame rendering, keyboard input, and fullscreen behavior are not covered by
tests — there is no display in the environment where tests run. Nor is the Tk
start menu's window itself, is not covered. They are
verified by a researcher on the study machine. See
`docs/running-the-experiment.md` for the pre-session checklist.
