import pygame

# Breath-timing limits live in timings.py (shared with the pygame-free start
# menu); imported here so they are still written into every session header.
from timings import PHASE_MIN_S, HOLD_MIN_S, HOLD_MAX_S  # noqa: F401
from timings import DEFAULTS as _DEFAULTS  # private: not written to session headers

# Display
FULLSCREEN = True
WINDOW_SIZE = (1280, 800)
BG_COLOR = (20, 20, 30)
TEXT_COLOR = (230, 230, 235)

# Timing (seconds)
CONDITION_DURATION_S = 180
REST_DURATION_S = 180
# How long the "Session complete" screen holds before the app exits.
# Esc skips it. Kept short: until it elapses the process still owns the
# terminal, and a long hold reads as a hang.
END_SCREEN_DURATION_S = 5

# Breath cycle phase durations
# Inhale, exhale, and holds are set directly during calibration.
# Total cycle = inhale + hold_in + exhale + hold_out. BPM = 60 / cycle (displayed only).
# The BPM ranges below are *suggested* — shown on-screen but not enforced.
NORMAL_BPM_RANGE = (12, 20)
SLOW_BPM_RANGE = (5, 8)

# Defaults at calibration start (seconds); one home in timings.DEFAULTS.
INHALE_DEFAULT_NORMAL_S = _DEFAULTS["normal"].inhale_s
EXHALE_DEFAULT_NORMAL_S = _DEFAULTS["normal"].exhale_s
INHALE_DEFAULT_SLOW_S = _DEFAULTS["slow"].inhale_s
EXHALE_DEFAULT_SLOW_S = _DEFAULTS["slow"].exhale_s
PHASE_STEP_S = 0.1

# Holds (seconds). Adjustable live per calibration; can be zeroed entirely.
HOLD_IN_DEFAULT_S = _DEFAULTS["normal"].hold_in_s   # same for both speeds
HOLD_OUT_DEFAULT_S = _DEFAULTS["normal"].hold_out_s
HOLD_STEP_S = 0.25

# Breathing visuals
CIRCLE_MIN_RADIUS = 80
CIRCLE_MAX_RADIUS = 300   # on screens of BREATHING_FULL_HEIGHT and up; smaller on shorter ones
# Centres of the condition label (from the top) and the countdown (from the
# bottom), in pixels, on screens of BREATHING_FULL_HEIGHT and up. On a shorter
# screen both move out in proportion and the circle's largest size is what is
# left between them less CIRCLE_CLEARANCE (breathing.scene_layout). 840 is the
# lowest height at which the full circle does not touch the label, so nothing
# changes on any screen where it fitted before (2026-12-14; a test checks it).
BREATHING_FULL_HEIGHT = 840
CONDITION_LABEL_Y = 100
TIMER_FROM_BOTTOM = 80
CIRCLE_CLEARANCE = 12     # a visible gap, about a third of the label's height
CIRCLE_COLOR_NORMAL = (120, 180, 255)
CIRCLE_COLOR_UJJAYI = (255, 180, 120)
CIRCLE_CENTER_TEXT_COLOR = (255, 255, 255)
CONDITION_LABEL_FONT_SIZE = 56
PHASE_LABEL_FONT_SIZE = 72
TIMER_FONT_SIZE = 36

# Flower game
FLOWER_SPAWN_INTERVAL_S = 2.0
FLOWER_WILT_DURATION_S = 4.0
FLOWER_MAX_CONCURRENT = 8
FLOWER_RADIUS = 36
FLOWER_COLORS = [
    (255, 105, 180),
    (255, 200, 0),
    (200, 100, 255),
    (255, 80, 80),
    (100, 220, 120),
]
FLOWER_WILT_COLOR = (120, 100, 80)
FLOWER_WILT_FADE_START_FRAC = 0.7
SCORE_FONT_SIZE = 40

# Keys
KEY_PAUSE = pygame.K_p
KEY_INHALE_DOWN = pygame.K_q              # shorter inhale
KEY_INHALE_UP = pygame.K_w                # longer inhale
KEY_EXHALE_DOWN = pygame.K_a              # shorter exhale
KEY_EXHALE_UP = pygame.K_s                # longer exhale
KEY_HOLD_IN_DOWN = pygame.K_LEFTBRACKET   # [
KEY_HOLD_IN_UP = pygame.K_RIGHTBRACKET    # ]
KEY_HOLD_OUT_DOWN = pygame.K_SEMICOLON    # ;
KEY_HOLD_OUT_UP = pygame.K_QUOTE          # '
KEY_HOLD_ZERO = pygame.K_0                # set both holds to 0
KEY_CONFIRM = pygame.K_RETURN
KEY_START = pygame.K_SPACE
KEY_QUIT = pygame.K_ESCAPE
# n-back responses: one key on every trial (match / no match), so every trial
# yields an accuracy and a reaction time. F and J sit under the index fingers
# on a QWERTY keyboard and collide with no researcher key.
KEY_NBACK_MATCH = pygame.K_j
KEY_NBACK_NONMATCH = pygame.K_f

# Calibration setup options (used by the experiment-setup menu)
CALIBRATION_TYPE_OPTIONS = [
    ("Tap (record breaths)", "tap"),
    ("Manual (adjust)", "manual"),
    ("Saved timings", "saved"),   # skip calibration; pace from a saved preset
]
# Values must match counterbalance.SPEED_CHOICES (a test checks they do).
SPEED_OPTIONS = [("Both (normal + slow)", "both"), ("Normal only", "normal"), ("Slow only", "slow")]
VOICE_OPTIONS = [("Off", False), ("On", True)]  # spoken cues; off unless chosen
TRIAL_COUNT_OPTIONS = [5, 10, 15, 20]
DEFAULT_TRIAL_COUNT_INDEX = 1  # index into TRIAL_COUNT_OPTIONS -> 10

# Tap calibration keys
KEY_TAP = pygame.K_SPACE
KEY_REDO = pygame.K_r
KEY_ACCEPT = pygame.K_RETURN

# Spoken breathing cues (optional, chosen in the setup menu).
# Keys are the phase names breathing.compute_phase returns; a test checks that
# every phase it can return has a cue and that every file exists. The clips
# are made by dev_only/tools/make_voice_cues.py and committed, so the study machine
# needs no speech software.
VOICE_DIR = "dev_only/voice_clips"
VOICE_CUES = {
    "Inhale": ("breathe_in.wav", "Breathe in"),
    "Hold": ("hold.wav", "Hold"),
    "Exhale": ("breathe_out.wav", "Breathe out"),
}
VOICE_VOLUME = 0.9
# A cue only plays if its phase lasts at least this much longer than the clip,
# so one cue never runs into the next. "Hold" (0.37 s) therefore needs a hold of
# at least 0.47 s; the default 0.25 s holds are silent by design, not a fault.
VOICE_FIT_MARGIN_S = 0.1
# Smaller than pygame's default mixer buffer, so a cue starts within ~25 ms of
# its phase instead of ~100 ms.
VOICE_MIXER_BUFFER = 512

# --- n-back + meditation protocol (nback_protocol.py) -----------------------
# 6 minutes of n-back per test: 12 blocks x 15 trials x 2 s = 360 s, with 5
# targets per block = 60 targets, the length chosen for a usable individual
# score at 2-back (hit rate known to about +/-4.5 points at an 85% hit rate).
# The level is chosen per session on the setup screen, for practice and both
# tests (a pre/post comparison needs the same task twice). The session's level
# is `nback_n` in its header and `n` on every trial row; this is only the
# default, so the header cannot be mistaken for what ran.
NBACK_LEVELS = (1, 2)
NBACK_DEFAULT_N = 2
NBACK_BLOCKS = 12
NBACK_TRIALS_PER_BLOCK = 15
NBACK_TARGETS_PER_BLOCK = 5          # a third of trials, the usual target rate
# No more than this many targets in a row: a run of three targets reads as an
# easy pattern (ABABA at 2-back, AAAA at 1-back) instead of exercising working
# memory.
NBACK_MAX_TARGET_RUN = 2
NBACK_STIMULUS_S = 0.5               # letter on screen; "+" for the rest of the trial
NBACK_TRIAL_S = 2.0                  # response window = the whole trial
# Fixation between blocks so the fNIRS signal can settle (studies of n-back with
# fNIRS used 14-20 s). Set to 0 for one continuous 6-minute run.
NBACK_REST_S = 15
# Practice before the first test, with right/wrong feedback, so the learning
# curve is not measured as the "pre" score. 0 skips it.
NBACK_PRACTICE_TRIALS = 20
# Consonants only: no vowels (avoids reading letters as syllables) and none
# that look alike in this font.
NBACK_LETTERS = "BCDFGHJKLMNPQRSTVWXZ"
# Loop rate while an n-back trial runs. Responses are timed when the loop sees
# them, so 240 Hz bounds reaction-time error at ~4 ms (60 Hz would be ~17 ms).
NBACK_LOOP_HZ = 240
NBACK_FONT_SIZE = 160
NBACK_FEEDBACK_S = 0.35              # practice only: green/red flash after responding

# Breathing and meditation between the two tests, paced at the calibrated breath.
MEDITATION_DURATION_S = 600
# Spoken "Breathe in / Hold / Breathe out" during the meditation: on unless the
# researcher switches it off on the protocol's setup screen.
NBACK_VOICE_DEFAULT = True

# Demographics, asked at the end of the 2-back protocol (demographics.py).
# kind "number" needs min/max; "choice" needs options, and "describe" names the
# option that opens a text box for the participant's own words; "text" takes
# max_chars. Every question also offers DEMOGRAPHICS_DECLINE as its last option.
DEMOGRAPHICS_DECLINE = "Prefer not to say"
DEMOGRAPHIC_QUESTIONS = [
    {"key": "age", "prompt": "What is your age, in years?", "kind": "number",
     "min": 18, "max": 99},
    {"key": "gender", "prompt": "What is your gender?", "kind": "choice",
     "options": ["Woman", "Man", "Non-binary", "Prefer to self-describe"],
     "describe": "Prefer to self-describe"},
    {"key": "handedness", "prompt": "Which is your dominant hand?", "kind": "choice",
     "options": ["Right", "Left", "Both (ambidextrous)"]},
    {"key": "meditation_experience", "prompt": "How much have you meditated before?",
     "kind": "choice",
     "options": ["Never", "A few times", "Occasionally (less than weekly)",
                 "Regularly (weekly or more)"]},
    {"key": "major", "prompt": "What is your major (field of study)?", "kind": "text",
     "max_chars": 60},
]

# Output
OUTPUT_DIR = "data"
# Quick tests (start menu) log here, never alongside participant sessions.
TEST_RUN_DIR = "data/test_runs"
