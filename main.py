import sys
import traceback
from datetime import datetime

import pygame

import config as config_module
import kind_screen
import presets
import session_files
import session_kind
import safe_paths
import session_log
from config import FULLSCREEN, WINDOW_SIZE, OUTPUT_DIR, VOICE_MIXER_BUFFER
from logger import Logger
from pause import PauseManager
from menu import CHOICE_KEYS, run_menu
from counterbalance import build_order, order_to_str
import breathing
from experiment import run_experiment, wait_for_start


def config_snapshot():
    snap = {}
    for k in dir(config_module):
        if k.startswith("_") or not k.isupper():
            continue
        v = getattr(config_module, k)
        if callable(v):
            continue
        snap[k] = v
    return snap


def session_header(place, screen_size):
    """The rows every session's header starts with: its kind, the config, and how
    large the breathing circle really was (smaller than CIRCLE_MAX_RADIUS on a
    short screen)."""
    kind = place.header()
    return {"session_kind": kind["session_kind"], **config_snapshot(), **kind,
            "screen_size": "x".join(str(n) for n in screen_size),
            "circle_max_radius_shown": breathing.scene_layout(screen_size[1]).max_radius}


def build_session_metadata(choices, order, participant_id, place, screen_size):
    """Everything written into the CSV comment block.

    The full config snapshot plus the researcher's menu selections and the
    resolved trial order. This is what makes a session reproducible after the
    fact -- without it the data cannot be interpreted, since config.py will have
    moved on.
    """
    snap = session_header(place, screen_size)
    snap["participant_id"] = participant_id
    for key in CHOICE_KEYS:  # every menu setting; None where it did not apply
        snap[key] = choices[key]
    snap["trial_order"] = order_to_str(order)
    return snap


def make_participant_id(now=None):
    """Session identifier: local wall-clock time to the second.

    Second precision is load-bearing -- it is the only thing separating two
    sessions run in the same minute, and a collision silently overwrites the
    earlier participant's CSVs.
    """
    return (now or datetime.now()).strftime("%Y%m%d%H%M%S")


def open_display(caption):
    """Start pygame and open the participant window.

    The mixer is set up first with a small buffer so spoken cues start within
    ~25 ms of their phase; pygame.init() would otherwise pick a larger one.
    """
    pygame.mixer.pre_init(buffer=VOICE_MIXER_BUFFER)
    pygame.init()
    if FULLSCREEN:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    else:
        screen = pygame.display.set_mode(WINDOW_SIZE)
    pygame.display.set_caption(caption)
    pygame.mouse.set_visible(True)
    return screen


def load_voice(screen, logger):
    """VoiceCues, or None after telling the researcher why cues are unavailable.

    Never silently drops cues the researcher chose: the session pauses on a
    message and continues without voice only on SPACE (Esc quits).
    """
    from dev_only.voice import VoiceCues, VoiceUnavailable   # dev mode only: callers ask only then
    try:
        return VoiceCues.load()
    except VoiceUnavailable as err:
        logger.log_main("voice_unavailable", value=str(err))
        wait_for_start(screen, "Voice cues unavailable",
                       subtitle=f"{err}  --  SPACE: continue without voice   Esc: quit")
        return None


def open_logger(place, session_id, header):
    """Start the session's files, or stop with a plain message: at this point the
    participant has not begun, so nothing is lost."""
    try:
        return Logger(session_id, header, output_dir=place.session_folder(session_id),
                      rescue_root=place.rescue_root)
    except OSError as err:
        raise SystemExit(f"The session did not start, because its files can't be saved: {err}") from None


def finish(logger):
    """End of every session, also one that was quit or broke off: close the files,
    write the events file, release the screen. If the study folder was lost, says
    where the session is and ends the program with a code the start menu knows."""
    problem = None
    try:
        if logger is not None:
            logger.close()
            session_log.export_events_quietly(logger.main_path)
    except OSError as err:
        problem = f"THE SESSION COULD NOT BE SAVED, neither in the study folder nor on this computer: {err}"
    finally:
        pygame.quit()
    moved = logger.moved_to if logger is not None else None
    if problem or moved:
        if sys.exc_info()[0] not in (None, SystemExit):
            traceback.print_exc()     # sys.exit below would hide what broke the session off
        print(problem or session_files.moved_message(moved), file=sys.stderr)
        sys.exit(1 if problem else session_files.EXIT_RESCUED)


def calibration_saver(logger, name, preset_dir=None):
    """Callback that saves fresh calibration timings as a preset called `name`.

    A failed save is logged and shown as unsaved, never allowed to stop the
    session the participant is already sitting for. preset_dir: None for the
    pilot presets, the study's own for a study session.
    """
    def save(params):
        try:
            presets.save(name, params, folder=preset_dir)
        except presets.PresetError as err:
            logger.log_main("timings_save_failed", value=str(err))
            return None
        logger.log_main("timings_saved", value=name)
        return name
    return save


def main():
    screen = open_display("Breathing Experiment")
    logger = None
    try:
        place, choices = kind_screen.set_up(screen, session_kind.pilot_for(OUTPUT_DIR), run_menu)
        order = build_order(
            rest_first=choices["rest_first"],
            slow_first=bool(choices["slow_first"]),
            ujjayi_first=choices["ujjayi_first"],
            speeds=choices["speeds"],
        )
        calibration_type = choices["calibration_type"]

        participant_id = place.session_id(make_participant_id())
        snap = build_session_metadata(choices, order, participant_id, place, screen.get_size())

        logger = open_logger(place, participant_id, snap)
        logger.log_main("session_start", value=participant_id)
        logger.log_main(
            "counterbalance",
            value=(f"speeds={choices['speeds']},rest_first={choices['rest_first']},"
                   f"slow_first={choices['slow_first']},ujjayi_first={choices['ujjayi_first']}"),
        )
        logger.log_main(
            "calibration_setup",
            value=(f"type={calibration_type},trial_count={choices['trial_count']},"
                   f"preset={choices['timing_preset']},voice={choices['voice_cues']}"),
        )
        logger.log_main("trial_order", value=order_to_str(order))

        saved = (presets.load(choices["timing_preset"], folder=place.preset_dir)
                 if calibration_type == "saved" else None)
        voice = load_voice(screen, logger) if choices["voice_cues"] else None

        pause_mgr = PauseManager(screen, logger)
        run_experiment(screen, pause_mgr, logger, order, calibration_type, choices["trial_count"],
                       voice=voice, saved_timings=saved,
                       on_calibrated=calibration_saver(logger, participant_id, place.preset_dir))

        logger.log_main("session_end")
    finally:
        finish(logger)


if __name__ == "__main__":
    safe_paths.install()   # the data folder never shows in an error
    main()
