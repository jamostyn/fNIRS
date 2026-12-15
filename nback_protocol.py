"""n-back + meditation protocol (1-back or 2-back, chosen on the setup screen).

Run:  python nback_protocol.py      (or "Run n-back + meditation" in the start menu)

  1. Instructions, then a short n-back practice with right/wrong feedback.
  2. n-back test 1 (pre): 6 minutes of trials in blocks, fixation between blocks.
  3. Manual calibration of a comfortable, slowish breath (holds optional),
     using the same controls as the breathing study's manual calibration.
     After test 1, so the pre-test is not preceded by any paced breathing.
  4. 10 minutes of breathing and meditation, paced at the calibrated breath.
  5. n-back test 2 (post): same level and structure, a fresh letter sequence.
  6. Demographics, answered by the participant on screen.

Session files go where the first screen says (pilot or study), plus <id>_nback.csv
with every n-back trial and <id>_demographics.csv with the answers. The
calibration is auto-saved as a timing preset.
"""

import random
import sys

import pygame

import experiment
from breathing import run_condition
from calibration import calibrate
from config import (
    END_SCREEN_DURATION_S, MEDITATION_DURATION_S, NBACK_DEFAULT_N, NBACK_LEVELS,
    NBACK_PRACTICE_TRIALS, NBACK_STIMULUS_S,
    NBACK_TARGETS_PER_BLOCK, NBACK_TRIAL_S, NBACK_TRIALS_PER_BLOCK, NBACK_VOICE_DEFAULT,
    OUTPUT_DIR, VOICE_OPTIONS,
)
from main import (
    calibration_saver, finish, load_voice, make_participant_id, open_display, open_logger, session_header,
)
from menu import Dropdown, run_dropdown_screen, voice_dropdowns
import demographics
import kind_screen
import nback
import safe_paths
import session_kind
from pause import PauseManager
from timings import TECHNIQUES, Timings, describe

MODE = "nback_meditation"
SPEED = "slow"   # calibrated and paced as the study's slow breath
CHOICE_KEYS = ["nback_n", "technique", "voice_cues"]
DEMOGRAPHICS_INSTRUCTIONS = [
    "Almost done: a few questions about you.",
    "Click an answer, press its number or use the arrow keys, or type in the box.",
    "Every question has a \"Prefer not to say\" option.",
]
MEDITATION_INSTRUCTIONS = [
    "Breathing and meditation - 10 minutes",
    "Breathe with the circle at your comfortable pace.",
    "Rest your attention on the breath.",
    "When your mind wanders, gently bring it back to the breath.",
]


def build_dropdowns():
    return [
        Dropdown("nback_n", "Task", [(f"{n}-back", n) for n in NBACK_LEVELS],
                 default_index=NBACK_LEVELS.index(NBACK_DEFAULT_N)),
        Dropdown("technique", "Breathing technique", [(t.capitalize(), t) for t in TECHNIQUES]),
        *voice_dropdowns(default_index=[v for _, v in VOICE_OPTIONS].index(NBACK_VOICE_DEFAULT)),
    ]


def run_setup(screen, place):
    """The protocol's setup screen; None when the researcher went back."""
    return run_dropdown_screen(screen, "n-back + Meditation Setup", build_dropdowns(), CHOICE_KEYS,
                               place=place)


def practice_size(trials=NBACK_PRACTICE_TRIALS):
    """Practice keeps the test's target rate, at whatever length is configured."""
    return trials, round(trials * NBACK_TARGETS_PER_BLOCK / NBACK_TRIALS_PER_BLOCK)


def metadata(choices, participant_id, seed, place, screen_size):
    snap = session_header(place, screen_size)
    snap.update({"participant_id": participant_id, "mode": MODE, "nback_seed": seed})
    snap.update({k: choices[k] for k in CHOICE_KEYS})
    return snap


def run_protocol(screen, pause_mgr, logger, table, technique, seed, *, n=NBACK_DEFAULT_N,
                 voice=None, on_calibrated=None, poll=pygame.event.get,
                 meditation_s=MEDITATION_DURATION_S, practice_trials=NBACK_PRACTICE_TRIALS,
                 trial_s=NBACK_TRIAL_S, stimulus_s=NBACK_STIMULUS_S, test_sizes=None,
                 end_screen_s=END_SCREEN_DURATION_S):
    """The whole protocol, start to end screen.

    Every keyword defaults to the protocol's config value; tests override them
    to run in milliseconds. test_sizes (blocks/trials/targets/rest_s) goes to
    both n-back tests. n is the n-back level, for the practice and both tests.
    """
    timing = {"trial_s": trial_s, "stimulus_s": stimulus_s}
    sizes = test_sizes or {}

    rules = nback.instructions(n)
    nback.show_instructions(screen, rules + ["", "First, a short practice."], poll=poll)
    if practice_trials > 0:
        trials, targets = practice_size(practice_trials)
        block = nback.make_block(random.Random(seed + 2), n=n, trials=trials, targets=targets)
        logger.log_main("nback_practice_start", condition="nback_practice")
        records = nback.run_block(screen, pause_mgr, block, test="practice", block_index=0,
                                  n=n, table=table, poll=poll, feedback=True, **timing)
        logger.log_main("nback_practice_end", condition="nback_practice")
        logger.log_main("nback_summary", condition="nback_practice",
                        value=nback.format_summary("practice", nback.summarize(records)))

    nback.show_instructions(screen, [f"{n}-back test - part 1"] + rules, poll=poll)
    nback.run_test(screen, pause_mgr, logger, table, "pre", seed, n=n, poll=poll, **timing, **sizes)

    experiment.wait_for_start(screen, "Breathing calibration: find a comfortable, slowish breath")
    timings = Timings(*calibrate(screen, pause_mgr, logger, SPEED))
    logger.log_main("calibration_complete", value=f"{SPEED}: {describe(timings)}")
    if on_calibrated:
        on_calibrated({SPEED: timings})  # logs timings_saved / timings_save_failed itself

    nback.show_instructions(screen, MEDITATION_INSTRUCTIONS, poll=poll)
    logger.log_main("meditation_start", condition=f"{SPEED}_{technique}",
                    value=f"{describe(timings)},duration_s={meditation_s:g}")
    run_condition(screen, pause_mgr, logger, SPEED, technique, *timings,
                  duration_s=meditation_s, voice=voice)
    logger.log_main("meditation_end", condition=f"{SPEED}_{technique}")

    nback.show_instructions(screen, [f"{n}-back test - part 2"] + rules, poll=poll)
    nback.run_test(screen, pause_mgr, logger, table, "post", seed + 1, n=n, poll=poll,
                   **timing, **sizes)

    nback.show_instructions(screen, DEMOGRAPHICS_INSTRUCTIONS, poll=poll)
    demographics.run_questionnaire(screen, logger, poll=poll)

    logger.log_main("experiment_end")
    experiment.show_end_screen(screen, end_screen_s)


def main():
    screen = open_display("Breathing Experiment - n-back + meditation")
    logger = None
    try:
        place, choices = kind_screen.set_up(screen, session_kind.pilot_for(OUTPUT_DIR), run_setup)
        participant_id = place.session_id(make_participant_id())
        seed = random.randrange(2 ** 31)
        logger = open_logger(place, participant_id,
                             metadata(choices, participant_id, seed, place, screen.get_size()))
        logger.log_main("session_start", value=participant_id)
        table = logger.open_table(nback.TABLE_SUFFIX, nback.TABLE_COLUMNS)
        voice = load_voice(screen, logger) if choices["voice_cues"] else None
        run_protocol(screen, PauseManager(screen, logger), logger, table, choices["technique"],
                     seed, n=choices["nback_n"], voice=voice,
                     on_calibrated=calibration_saver(logger, participant_id, place.preset_dir))
        logger.log_main("session_end")
    finally:
        finish(logger)
    return 0


if __name__ == "__main__":
    safe_paths.install()   # the data folder never shows in an error
    sys.exit(main())
