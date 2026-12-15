# Data formats

Contents: [Pilot and study](#pilot-and-study) · task session files (`_main.csv`, `_flowers.csv`) ·
[Events file](#events-file-_eventstsv) · [Timing presets](#timing-presets)

## Pilot and study

Every session is one or the other, chosen on its first screen (since
2026-12-14). **Everything recorded before that is pilot data.**

| | Pilot | Study |
|---|---|---|
| Where | `pilot/` inside the data folder when one is named, else `data/` (the app: `data/` in its own folder `fNIRS Experiment` in the home folder) | the data folder itself, outside, named per computer |
| Layout | all sessions side by side | one folder per session, `STUDY-<id>/` |
| Names | `<id>_main.csv` … | `STUDY-<id>_main.csv` … |
| `# session_kind` in `_main.csv` | `pilot`, or no such row (older) | `study` |
| `# Participant`, first line of every CSV | `<id>` | `STUDY-<id>` |
| Saved breathing paces | `timing_presets/` beside the pilot sessions | `timing_presets/` in the data folder |

Nothing else differs: same files, columns and events. In a study header
`OUTPUT_DIR` reads `(study folder)`, so no personal path is in a shared file.

**Where the data folder is** (`study_folder.py`; the first of these that names one wins, a
named one that can't be used is an error, never a reason to look further):
the environment variable `FNIRS_DATA_FOLDER`; the owner's hidden pointer, section
"fNIRS project"; one line, the full path, in `data_folder.local.txt` (never in git) in the
project folder, for the app in its own folder `fNIRS Experiment` in the home folder. Without one there are only pilot
sessions, in `data/`. The folder is never created by the program and must not be inside the
project. Its path is never printed, logged or put in a file: every message says `[data path]`
(`safe_paths.py`). When a data folder is named, pilot sessions, saved paces, quick-test runs and
copies from the study go in its `pilot/` folder (made by the first session; header `OUTPUT_DIR`
reads `(pilot folder)`), so the project folder holds no recordings.

**If the study folder disappears during a session** (`session_files.py`): the
whole session so far is written to
`~/Library/Application Support/fNIRS Experiment/Rescued sessions/STUDY-<id>/`
and goes on there; `_main.csv` gets a `study_folder_lost` row and `RESCUED.txt`
says what to do. The start menu says so after the session and until the folder
has been moved. What is left in the study folder may stop early.

**Copies made for working on in the project** are in
`data/shared_from_study/STUDY-<id>/` (`share_session.py`).

Each session writes two CSVs into its folder, both named with the participant ID,
and an events file derived from the first when it closes:

```
data/<YYYYMMDDHHMMSS>_main.csv
data/<YYYYMMDDHHMMSS>_flowers.csv
data/<YYYYMMDDHHMMSS>_events.tsv
```

The participant ID is the local wall-clock time at launch, generated in
`main.py` (with `STUDY-` in front for a study session). A file that is already
there is never written over: the session then doesn't start. There is no separate participant-number field — the timestamp is
the identifier.

`screen_size` (width x height in pixels) and `circle_max_radius_shown` are in the
comment block since 2026-12-14: flower positions are in pixels, and the circle is
smaller on screens under 840 px high (`docs/parameters.md`, "Display").

Rows are flushed on every write, so a session killed mid-run still leaves
everything logged up to that moment.

## Shared structure

Both files have three regions in order:

1. **Comment block** — rows whose first cell begins with `# `. The full
   `config.py` snapshot plus the menu choices. This is what makes a session
   reproducible: the parameters in force are stored with the data, not just in
   whatever `config.py` happens to say later.
2. **One blank row** — the divider. Parsers should locate the data region by
   finding this, not by counting lines; the comment block grows whenever a
   constant is added to `config.py`.
3. **Header row, then data rows.**

Standard CSV quoting. Values containing commas — which is most of them, e.g.
`inhale=1.40,exhale=2.20,bpm=16.67` — are quoted. Do not split on commas by
hand; use a CSV reader.

## `_main.csv`

Columns:

| Column | Meaning |
|---|---|
| `timestamp_iso` | `datetime.now().isoformat()`. Local time, no timezone offset. **This is the field to align against another recording's clock.** |
| `elapsed_s` | Seconds since the `Logger` was constructed, from `time.monotonic()`, 3 dp. Monotonic — immune to clock adjustments. |
| `event_type` | See below. |
| `condition` | Condition tag, e.g. `slow_ujjayi`, `rest`, `calibration_normal`. Empty for session-level events. |
| `phase` | Only populated by `breath_phase`: `Inhale`, `Hold`, or `Exhale`. |
| `value` | Free-form `key=value,key=value`. Contents depend on `event_type`. |

`timestamp_iso` and `elapsed_s` can disagree if the system clock is adjusted
mid-session. `elapsed_s` is the trustworthy one for within-session intervals;
`timestamp_iso` is the one that maps to another recording's clock.

### Event types

Session:

| `event_type` | `value` |
|---|---|
| `session_start` | Participant ID. |
| `counterbalance` | `speeds=…,rest_first=…,slow_first=…,ujjayi_first=…` |
| `calibration_setup` | `type=tap\|manual\|saved,trial_count=N,preset=…,voice=…` |
| `voice_unavailable` | Dev mode only. Why cues could not start. The session continued without voice only after the researcher pressed SPACE. |
| `trial_order` | Full order, e.g. `normal_regular -> rest -> normal_ujjayi -> …` |
| `experiment_start` | Timings for every speed the session uses. |
| `experiment_end` | — |
| `session_end` | — |
| `study_folder_lost` | — The rows from here on, and a copy of all before, are in the rescue folder. |

Only a session containing `session_end` ran to completion. Its absence means
the run was quit early.

The comment block records all eight menu settings: `rest_first`, `speeds`,
`slow_first`, `ujjayi_first`, `calibration_type`, `trial_count`,
`timing_preset`, `voice_cues` (always `False` in released mode, which has no spoken cues). **A setting that did not apply is `None`** —
`slow_first` in a one-speed session, `trial_count` outside tap calibration,
`timing_preset` unless saved timings were used.

Manual calibration:

| `event_type` | `value` |
|---|---|
| `calibration_start` | `inhale=…,exhale=…,hold_in=…,hold_out=…,bpm=…` |
| `calibration_adjust` | Same shape. One row per keypress. |
| `calibration_locked` | Same shape. Final values. |
| `calibration_complete` | Every speed calibrated, after the last calibration. |
| `timings_saved` | Preset name the fresh calibration was saved as (the session ID). |
| `timings_save_failed` | Why the save failed. The session carries on. |

Saved timings (no calibration):

| `event_type` | `value` |
|---|---|
| `timings_loaded` | Timings for every speed used, as loaded from the preset named in `calibration_setup`. |

Tap calibration:

| `event_type` | `value` |
|---|---|
| `tap_calibration_start` | `trials=N` |
| `tap_press` | — |
| `tap_release` | — |
| `tap_inhale` | `dur=…,n=…` — one completed inhale. |
| `tap_exhale` | `dur=…,n=…` — one completed exhale. |
| `tap_calibration_computed` | `mean_inhale=…,std_inhale=…,mean_exhale=…,std_exhale=…,bpm=…` |
| `tap_calibration_redo` | Researcher pressed `R`; a new attempt follows. |
| `tap_calibration_accepted` | `inhale=…,exhale=…` — the values the experiment will use. |

A redone calibration leaves **both** attempts in the file. When parsing, take
the last `tap_calibration_accepted` per speed. Standard deviations are
population SD, not sample SD.

Trials:

| `event_type` | `value` |
|---|---|
| `condition_start` | `inhale=…,exhale=…,hold_in=…,hold_out=…,bpm=…` |
| `breath_phase` | Blank without voice cues (always, in released mode). With cues (dev mode only): `cue=spoken`, or `cue=skipped` when the clip was longer than the phase (plus margin). The phase is in the `phase` column. One row per phase transition. |
| `condition_end` | Same as `condition_start`. |
| `rest_start` | — |
| `rest_end` | `score=N` |
| `pause_on` / `pause_off` | `condition` column carries the scene that was paused. |

`condition_start` restates the pacing parameters on every trial, so the actual
breath being paced is recoverable from the trial row alone.

## n-back + meditation sessions

Same `_main.csv` / `_flowers.csv` as a breathing session (flowers stays
empty), plus `_nback.csv`. The main file's comment block adds
`mode: nback_meditation`, `nback_seed` (the pre-test uses it, the post-test
seed+1, practice seed+2, so every sequence can be regenerated with
`nback.make_test`), `nback_n` (the level, 1 or 2), `technique` and
`voice_cues`. Sessions before 2026-11-06 are all 2-back and have no `nback_n`.

Main-file events:

| `event_type` | `condition` | `value` |
|---|---|---|
| `calibration_complete` | | `slow: inhale=…,exhale=…,hold_in=…,hold_out=…` |
| `nback_practice_start` / `nback_practice_end` | `nback_practice` | |
| `nback_test_start` | `nback_pre` / `nback_post` | `seed=…,blocks=…,n=…` |
| `nback_block_start` / `nback_block_end` | same | `block=…` |
| `nback_summary` | `nback_practice` / `nback_pre` / `nback_post` | `test, trials, excluded_paused, hits, misses, false_alarms, correct_rejections, omissions, hit_rate, false_alarm_rate, dprime, accuracy, mean_rt_correct_ms` |
| `nback_test_end` | same | |
| `meditation_start` / `meditation_end` | `slow_regular` / `slow_ujjayi` | timings and `duration_s` |
| `demographics_start` / `demographics_end` | `demographics` | end: `questions=…` (answers are never in this file) |

Order (since 2026-10-30): practice, test 1, calibration, meditation, test 2,
demographics. Sessions before that calibrated first.

The meditation also produces the usual `condition_start`, `breath_phase` and
`condition_end` rows.

`_nback.csv` — one row per trial, after the usual `# Participant` line and
blank divider:

| Column | Meaning |
|---|---|
| `timestamp_iso`, `elapsed_s` | Same clock as `_main.csv`, written when the trial ends |
| `test` | `practice`, `pre` or `post` |
| `block`, `trial` | 0-based position |
| `n` | The level: 1 or 2 |
| `letter`, `is_target` | What was shown; target = same as the letter n before |
| `response` | `match` (J), `nonmatch` (F), or blank for no response |
| `correct` | True/False; no response is False |
| `rt_ms` | From letter onset to the first key, ~4 ms resolution; blank if none |
| `paused` | True if the researcher paused during this trial (excluded from scores) |

`_demographics.csv` — written once the last question is answered (nothing if
the session is quit during the questions). After the `# Participant` line and
blank divider: `timestamp_iso`, `elapsed_s`, `question`, `answer`, one row per
question in `config.DEMOGRAPHIC_QUESTIONS` order (`age`, `gender`,
`handedness`, `meditation_experience`, `major`). A declined question's answer
is `Prefer not to say`. Choosing "Prefer to self-describe" for gender adds a
`gender_self_described` row with the participant's words. Long format, so
adding a question adds rows, not columns. The questions and options shown are
in the main file's header (`DEMOGRAPHIC_QUESTIONS`).

Scoring: hit rate = matches on targets ÷ targets; false-alarm rate = matches
on non-targets ÷ non-targets; d′ uses the log-linear correction (+0.5 to each
count, +1 to each total) so perfect scores stay finite; omissions count as
wrong and are reported separately.

## Events file (`_events.tsv`)

One row per epoch, derived from `_main.csv` by `session_log.py` and written
when the session closes (breathing study, 2-back protocol and quick tests).
It holds nothing the main file does not: any session, including ones recorded
before this existed, can be exported again with

```bash
/usr/local/bin/python3.11 -m session_log data/<id>_main.csv
```

Tab-separated, BIDS-style (`onset`, `duration`, `trial_type` first), so it can
be read by fNIRS toolboxes such as MNE-NIRS or Homer as a block design.

| Column | Meaning |
|---|---|
| `onset` | Seconds from the session's start (`elapsed_s`), 3 dp |
| `duration` | Seconds |
| `trial_type` | The block's condition (`normal_regular`, `slow_ujjayi`, `calibration_slow`, `tap_calibration_normal`, `nback_pre`, `nback_post`, `nback_practice`), or `rest`, `meditation`, `demographics`, `pause`, `nback_pre_fixation` / `nback_post_fixation` |
| `onset_clock` | Wall-clock onset (local time, ms) — what the alignment with the blood-flow recording uses |
| `block` | 2-back block number, else `n/a` |
| `complete` | `no` if the session ended before the block's end event; the epoch then runs to the last logged event |
| `detail` | The start event's `value` (timings, `block=…`), else `n/a` |

Epochs come from start/end pairs (`session_log.PAIRS`): `calibration_start` →
`calibration_locked`; `tap_calibration_start` → `tap_calibration_accepted`
(or `_redo`, named `<condition>_redone`); `condition_start` →
`condition_end`; `rest_start` → `rest_end`; `nback_practice_start` →
`nback_practice_end`; `nback_block_start` → `nback_block_end`;
`meditation_start` → `meditation_end`; `demographics_start` →
`demographics_end`; `pause_on` → `pause_off`. A breathing
condition inside a meditation is dropped (the meditation covers it); the gap
between two 2-back blocks is a `_fixation` epoch.

Clock zero is the median over rows of `timestamp_iso − elapsed_s`, so one
system-clock correction mid-session cannot move it.

## Timing presets

`data/timing_presets/<name>.json`, one per preset:

```json
{
  "format": 1,
  "name": "20261023140000",
  "saved_at": "2026-10-23T14:00:00",
  "speeds": {
    "normal": {"inhale_s": 1.5, "exhale_s": 2.5, "hold_in_s": 0.0, "hold_out_s": 0.0},
    "slow":   {"inhale_s": 3.5, "exhale_s": 5.5, "hold_in_s": 0.0, "hold_out_s": 0.0}
  }
}
```

Either speed may be absent. Saving into an existing name replaces only the
speeds given and keeps the rest. Every load re-validates against the limits in
`timings.py`; a file with a bad value, an unknown speed, or another `format` is
refused with a message rather than paced. Names may use letters, numbers,
spaces, `-`, `_` and `.` (max 60), since they become file names.

## `_flowers.csv`

| Column | Meaning |
|---|---|
| `timestamp_iso` | As above. |
| `elapsed_s` | Same session clock as `_main.csv` — the two files share one origin and can be merged on this column. |
| `event_type` | `spawn`, `pick`, or `wilt`. |
| `flower_id` | Unique within the process. **Counter is not reset between rests**, so IDs increase across the whole session. |
| `x`, `y` | Screen pixels, origin top-left. Spawn position; identical on the flower's later `pick` or `wilt` row. |

Every flower gets a `spawn` and then exactly one of `pick` or `wilt`. A flower
alive when the rest period ends gets neither — so
`spawns >= picks + wilts`, and the difference is the flowers still on screen at
each rest boundary.

`rest_end`'s `score` counts picks in that rest period only. Reconstructing
per-rest scores from `_flowers.csv` alone requires bracketing by the
`rest_start` / `rest_end` `elapsed_s` values in `_main.csv`.

Coordinates are raw pixels for whatever resolution the session ran at. The
resolution is not logged directly — `FULLSCREEN` and `WINDOW_SIZE` are in the
comment block, but under fullscreen the true resolution is the display's.
**Comparing coordinates across machines is unsafe.** This is an open gap; see
`ROADMAP.md`.
