# Parameters

Every **experiment** constant lives in `config.py`.

 Values below were read from the module at
documentation time. `config.py` is the authority; if this table and the code
disagree, the code is right and this file is stale.

Editing `config.py` changes the protocol. Every value is copied into the header
of each session's `_main.csv`, so any change is recoverable from the data.

## Trial timing

| Constant | Value | Meaning |
|---|---|---|
| `CONDITION_DURATION_S` | `180` | Length of each breathing condition. |
| `REST_DURATION_S` | `180` | Length of each flower-game rest. |
| `END_SCREEN_DURATION_S` | `5` | "Session complete" hold before the app exits. `Esc` skips it. |

`run_rest`, `run_condition`, and `run_experiment` each accept the matching
duration as a keyword argument defaulting to the constant above. Those
parameters exist so the tests can drive the loops in milliseconds instead of
minutes; production code never passes them.

## Breath durations

Inhale and exhale are set directly during calibration; BPM is derived.

| Constant | Value | Meaning |
|---|---|---|
| `INHALE_DEFAULT_NORMAL_S` | `1.5` | Manual-mode starting inhale, normal speed. |
| `EXHALE_DEFAULT_NORMAL_S` | `2.5` | Manual-mode starting exhale, normal speed. |
| `INHALE_DEFAULT_SLOW_S` | `3.5` | Manual-mode starting inhale, slow speed. |
| `EXHALE_DEFAULT_SLOW_S` | `5.5` | Manual-mode starting exhale, slow speed. |
| `PHASE_STEP_S` | `0.1` | Adjustment increment for inhale/exhale keys. |
| `PHASE_MIN_S` | `0.1` | Floor. Prevents division by zero in `compute_phase`. |

Defaults yield 15.0 BPM (normal) and 6.67 BPM (slow) before holds.

## Holds

| Constant | Value | Meaning |
|---|---|---|
| `HOLD_IN_DEFAULT_S` | `0.25` | Starting post-inhale hold, manual mode. |
| `HOLD_OUT_DEFAULT_S` | `0.25` | Starting post-exhale hold, manual mode. |
| `HOLD_STEP_S` | `0.25` | Adjustment increment. |
| `HOLD_MIN_S` | `0.0` | Zero is valid — the hold phase is skipped entirely. |
| `HOLD_MAX_S` | `10.0` | Ceiling. |

Tap calibration always produces holds of `0.0` and offers no control for them.

## Suggested breathing rates

| Constant | Value | Meaning |
|---|---|---|
| `NORMAL_BPM_RANGE` | `(12, 20)` | Displayed as guidance. **Not enforced.** |
| `SLOW_BPM_RANGE` | `(5, 8)` | Displayed as guidance. **Not enforced.** |

In manual calibration the computed BPM readout turns red outside the suggested
range, but the researcher can lock any value. This was a deliberate change —
the hard limits were removed so that holds would not have to eat into breath
time to keep a rate in bounds.

## Calibration setup

| Constant | Value | Meaning |
|---|---|---|
| `CALIBRATION_TYPE_OPTIONS` | tap / manual / saved | Menu dropdown; first entry is the default. "Saved timings" skips calibration and paces from a preset. |
| `SPEED_OPTIONS` | both / normal / slow | Which speed blocks run. Values must match `counterbalance.SPEED_CHOICES` (tested). |
| `VOICE_OPTIONS` | Off / On | Spoken cues (dev mode only; released mode is always Off). |
| `TRIAL_COUNT_OPTIONS` | `[5, 10, 15, 20]` | Tap-mode breath count choices. |
| `DEFAULT_TRIAL_COUNT_INDEX` | `1` | Index into the above — default is 10. |

## n-back + meditation protocol

| Constant | Value | Meaning |
|---|---|---|
| `NBACK_LEVELS` | `(1, 2)` | Levels offered on the setup screen. One level per session, for practice and both tests. |
| `NBACK_DEFAULT_N` | `2` | Level the setup screen starts on (tested). What actually ran is `nback_n` in the header. Sessions before 2026-11-06 have a fixed `NBACK_N` instead. |
| `NBACK_BLOCKS` × `NBACK_TRIALS_PER_BLOCK` × `NBACK_TRIAL_S` | 12 × 15 × 2 s | 6 minutes of trials per test (tested). |
| `NBACK_TARGETS_PER_BLOCK` | `5` | A third of trials; 60 per test (tested). |
| `NBACK_MAX_TARGET_RUN` | `2` | No more than two targets in a row (avoids an easy ABABA pattern). |
| `NBACK_STIMULUS_S` | `0.5` | Letter on screen; a "+" for the rest of the trial. |
| `NBACK_REST_S` | `15` | Fixation between blocks so the fNIRS signal settles. `0` = one continuous 6-minute run. |
| `NBACK_PRACTICE_TRIALS` | `20` | Practice with feedback before test 1. `0` skips it. |
| `NBACK_LETTERS` | 20 consonants | No vowels, none that look alike. |
| `NBACK_LOOP_HZ` | `240` | Loop rate during trials; bounds reaction-time error at ~4 ms. |
| `NBACK_FEEDBACK_S` | `0.35` | Practice only: green/red flash after a response. |
| `KEY_NBACK_MATCH` / `KEY_NBACK_NONMATCH` | `J` / `F` | Participant's response keys. |
| `MEDITATION_DURATION_S` | `600` | Breathing and meditation between the tests (tested). |
| `NBACK_VOICE_DEFAULT` | `True` | Dev mode only: spoken cues in the meditation start on, unless switched off on the setup screen (tested). Released mode has no spoken cues. |
| `DEMOGRAPHICS_DECLINE` | `"Prefer not to say"` | Added as the last option of every demographic question. |
| `DEMOGRAPHIC_QUESTIONS` | age (number, 18–99), gender (Woman / Man / Non-binary / Prefer to self-describe → text box), handedness (Right / Left / Both), meditation experience (Never / A few times / Occasionally, less than weekly / Regularly, weekly or more), major (text, 60 characters) | Asked at the end of the 2-back protocol, in this order (order tested). Edit here to change wording or options; each session's header records the version used. |

## Shared timing settings (`timings.py`)

Limits and defaults that both the experiment and the Tk menu need. `config.py`
re-exports the limits and defaults under their old names.

| Constant | Value | Meaning |
|---|---|---|
| `DEFAULTS` | normal 1.5/2.5/0.25/0.25, slow 3.5/5.5/0.25/0.25 | Starting timings for manual calibration and the quick-test form. |
| `QUICK_TEST_MIN_S` / `QUICK_TEST_MAX_S` | `5` / `180` | Quick-test duration range. The cap equals `CONDITION_DURATION_S` (tested). |
| `QUICK_TEST_DEFAULT_S` | `60` | Duration the form opens with. |

## Flower game

| Constant | Value | Meaning |
|---|---|---|
| `FLOWER_SPAWN_INTERVAL_S` | `2.0` | Minimum gap between spawns. |
| `FLOWER_WILT_DURATION_S` | `4.0` | Lifetime before a flower disappears. |
| `FLOWER_MAX_CONCURRENT` | `8` | Spawning pauses at this many live flowers. |
| `FLOWER_RADIUS` | `36` | Petal radius in pixels; also the click hit radius. |
| `FLOWER_WILT_FADE_START_FRAC` | `0.7` | Fraction of lifetime before fading to the wilt color starts. |
| `FLOWER_COLORS` | 5 colors | Chosen at random per flower. |
| `FLOWER_WILT_COLOR` | `(120, 100, 80)` | Fade target. |

## Display

| Constant | Value | Meaning |
|---|---|---|
| `FULLSCREEN` | `True` | Set `False` to run windowed — useful for development. |
| `WINDOW_SIZE` | `(1280, 800)` | Only used when `FULLSCREEN` is `False`. |
| `CIRCLE_MIN_RADIUS` | `80` | Radius at full exhale. |
| `CIRCLE_MAX_RADIUS` | `300` | Radius at full inhale, on screens 840 px high and up. |
| `BREATHING_FULL_HEIGHT` | `840` | Lowest screen height at which the full circle clears the label. |
| `CONDITION_LABEL_Y` | `100` | Centre of the condition label, from the top (840 px and up). |
| `TIMER_FROM_BOTTOM` | `80` | Centre of the countdown, from the bottom (840 px and up). |
| `CIRCLE_CLEARANCE` | `12` | Gap kept between circle and text on shorter screens. |
| `CIRCLE_COLOR_NORMAL` | `(120, 180, 255)` blue | Regular-breathing condition. |
| `CIRCLE_COLOR_UJJAYI` | `(255, 180, 120)` orange | Ujjayi condition. |
| `BG_COLOR` | `(20, 20, 30)` | Background. |
| `TEXT_COLOR` | `(230, 230, 235)` | Default text. |

Font sizes: `CONDITION_LABEL_FONT_SIZE` 56, `PHASE_LABEL_FONT_SIZE` 72,
`TIMER_FONT_SIZE` 36, `SCORE_FONT_SIZE` 40.

**Changed 2026-12-14 (what participants see):** below 840 px of screen height
the label and countdown are placed in proportion to the height and the circle's
largest size is the free height between them (`breathing.scene_layout`): 242 px
on a 720 px screen, 273 px on 800. Before, the full circle ran into the label
there. At 840 px and up nothing changed. The smallest size, the timing and the
colours are the same everywhere. Sessions before that date on a screen under
840 px showed the 300 px circle; their headers don't record the screen size.

**Changed 2026-12-14 (what participants and researchers see), R98:** text that
did not fit its screen is laid out to fit. Researcher: "fix the overlapping text on the
other fNIRS screens too". Wording, colours, order and timing are the same. Only
screens that did not fit changed; each is as before at the larger sizes:

| Screen | What changed | Below this size | Sizes tried that changed |
|---|---|---|---|
| Manual calibration (researcher's lines under the circle) | the four lines sit closer together under the circle instead of behind it; at 1024x600 also at 0.85 of their size and the circle 1 px smaller (196 instead of 197) | 1080 px high (and 1920 wide, as tested) | 1024x600, 1280x720, 1280x800, 1440x900 |
| Wait screens with a long second line ("Timings saved as ...") | wrapped to the width | 1100 px wide | 1024x600, 1280x720, 1280x800 |
| Wait screens: "Calibration complete..." with a long saved name; "Breathing calibration: find a comfortable, slowish breath" | wrapped to the width | 1100 px wide | 1024x600 |
| Questionnaire introduction ("Click an answer, press its number ...") | line wrapped | about 1100 px wide | 1024x600 |
| Setup screens, label "Breathing technique:" | the label gets smaller or two lines | 1100 px wide | 1024x600 |

Checked at 1024x600 (the smallest the layouts are held to), 1280x720, 1280x800,
1440x900, 1920x1080, 2560x1440 and 3840x2160. Text does not grow with the
screen: on 2560 and 3840 wide it is small but nothing overlaps. Nothing checks
the screen size at startup. Sessions before this date on the sizes above showed
the old layout (the session header holds the screen size). The other screens
(tap calibration, n-back, rest game, pause, pilot/study, questionnaire) were
drawn at all sizes and needed nothing. `tests/test_screen_fit.py` redoes this
check; a new screen goes in `tests/screen_scenes.py`.

## Keys

| Constant | Key | Used in |
|---|---|---|
| `KEY_PAUSE` | `P` | Every timed scene. |
| `KEY_QUIT` | `Esc` | Everywhere. Exits immediately. |
| `KEY_START` | `Space` | Advance past a wait screen. |
| `KEY_CONFIRM` | `Enter` | Lock a manual calibration. |
| `KEY_INHALE_DOWN` / `KEY_INHALE_UP` | `Q` / `W` | Manual calibration. |
| `KEY_EXHALE_DOWN` / `KEY_EXHALE_UP` | `A` / `S` | Manual calibration. |
| `KEY_HOLD_IN_DOWN` / `KEY_HOLD_IN_UP` | `[` / `]` | Manual calibration. |
| `KEY_HOLD_OUT_DOWN` / `KEY_HOLD_OUT_UP` | `;` / `'` | Manual calibration. |
| `KEY_HOLD_ZERO` | `0` | Manual calibration — zeroes both holds. |
| `KEY_TAP` | `Space` | Tap calibration — hold on inhale. |
| `KEY_REDO` | `R` | Tap results screen. |
| `KEY_ACCEPT` | `Enter` | Tap results screen. |

`KEY_TAP` and `KEY_START` are both Space; `KEY_ACCEPT` and `KEY_CONFIRM` are
both Enter. These do not collide because no single screen listens for both
members of either pair.

## Output

| Constant | Value | Meaning |
|---|---|---|
| `OUTPUT_DIR` | `'data'` | Pilot sessions. Study sessions go to the study folder (`docs/data-formats.md`, "Pilot and study"). Relative to the working directory at launch. Created if absent. |
| `TEST_RUN_DIR` | `'data/test_runs'` | Where quick tests log. Must stay a subfolder of `OUTPUT_DIR`, never `OUTPUT_DIR` itself (tested). |

Timing presets live in `data/timing_presets/`, anchored to the project folder
(`presets.PRESET_DIR`), so they are found however the program was started.

Because the path is relative, launching from a different directory writes the
data somewhere else. Always launch from the project root.
