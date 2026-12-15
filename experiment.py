import time
import pygame

from config import (
    BG_COLOR,
    TEXT_COLOR,
    KEY_START,
    KEY_QUIT,
    END_SCREEN_DURATION_S,
)
import screen_fit
from calibration import calibrate
from tap_calibration import tap_calibrate
from breathing import run_condition
from flower_game import run_rest
from counterbalance import speeds_in
from timings import Timings, describe


def wait_for_start(screen, message, subtitle="Researcher: press SPACE to continue"):
    font = pygame.font.SysFont(None, 56)
    hint = pygame.font.SysFont(None, 32)
    clock = pygame.time.Clock()
    w, h = screen.get_size()
    text = font.render(message, True, TEXT_COLOR)
    sub = hint.render(subtitle, True, TEXT_COLOR)
    placed = [(text, text.get_rect(center=(w // 2, h // 2 - 30))), (sub, sub.get_rect(center=(w // 2, h // 2 + 40)))]
    if not screen_fit.clear(placed, (w, h)):   # long text, small screen: wrapped lines, closer together, smaller
        placed = [(s, r.move(w // 2, 0)) for s, r in screen_fit.fit_block(
            [(message, 56, TEXT_COLOR), (subtitle, 32, TEXT_COLOR)], w - 80, h // 2 + 5, h - 80, 40)]
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                raise SystemExit
            if event.type == pygame.KEYDOWN:
                if event.key == KEY_QUIT:
                    pygame.quit()
                    raise SystemExit
                if event.key == KEY_START:
                    return
        screen.fill(BG_COLOR)
        for surf, rect in placed:
            screen.blit(surf, rect)
        pygame.display.flip()
        clock.tick(60)


def _run_calibration(screen, pause_mgr, logger, speed, calibration_type, trial_count):
    if calibration_type == "tap":
        return tap_calibrate(screen, pause_mgr, logger, speed, trial_count)
    return calibrate(screen, pause_mgr, logger, speed)


def run_experiment(screen, pause_mgr, logger, order, calibration_type, trial_count,
                   end_screen_s=END_SCREEN_DURATION_S, voice=None, saved_timings=None,
                   on_calibrated=None):
    """Calibrate (or load timings), then run every trial in the order.

    Only the speeds the order uses are calibrated -- a slow-only session never
    asks for normal breathing. calibration_type "saved" skips calibration and
    paces from saved_timings ({speed: timings}); the menu has already checked
    the preset covers every speed used. on_calibrated(params) is called after a
    fresh calibration so the caller can save it; it returns the name it was
    saved under (shown on screen) or None.
    """
    speeds = speeds_in(order)
    if calibration_type == "saved":
        missing = [s for s in speeds if not saved_timings or s not in saved_timings]
        if missing:
            raise ValueError(f"Saved timings have no {', '.join(missing)} timings.")
        params = {s: Timings(*saved_timings[s]) for s in speeds}
        summary = _summary(params)
        logger.log_main("timings_loaded", value=summary)
        message, saved_as = "Saved timings loaded. Ready to begin experiment.", None
    else:
        params = {}
        for speed in speeds:
            if calibration_type != "tap":
                wait_for_start(screen, f"Calibration - {speed.capitalize()} Breathing")
            params[speed] = Timings(*_run_calibration(
                screen, pause_mgr, logger, speed, calibration_type, trial_count))
        summary = _summary(params)
        logger.log_main("calibration_complete", value=summary)
        saved_as = on_calibrated(params) if on_calibrated else None
        message = "Calibration complete. Ready to begin experiment."

    subtitle = "Researcher: press SPACE to begin"
    if saved_as:
        subtitle = f'Timings saved as "{saved_as}".   {subtitle}'
    wait_for_start(screen, message, subtitle=subtitle)
    logger.log_main("experiment_start", value=summary)

    for trial in order:
        if trial["type"] == "rest":
            run_rest(screen, pause_mgr, logger)
        else:
            inhale_s, exhale_s, hold_in, hold_out = params[trial["speed"]]
            run_condition(
                screen,
                pause_mgr,
                logger,
                trial["speed"],
                trial["technique"],
                inhale_s,
                exhale_s,
                hold_in,
                hold_out,
                voice=voice,
            )

    logger.log_main("experiment_end")
    show_end_screen(screen, end_screen_s)


def run_quick_test(screen, pause_mgr, logger, speed, technique, params, duration_s,
                   voice=None, end_screen_s=END_SCREEN_DURATION_S):
    """One condition, no calibration and no rests, for checking pacing and cues.

    The only production caller allowed to shorten a condition: quick tests are
    not protocol runs and are logged to TEST_RUN_DIR, never with sessions.
    """
    inhale_s, exhale_s, hold_in, hold_out = Timings(*params)
    tag = f"{speed}_{technique}"
    logger.log_main("quick_test_start", condition=tag,
                    value=f"{describe(params)},duration_s={duration_s:g},voice={voice is not None}")
    wait_for_start(screen, f"Quick test: {speed} breathing, {technique}",
                   subtitle="Press SPACE to start")
    run_condition(screen, pause_mgr, logger, speed, technique, inhale_s, exhale_s,
                  hold_in, hold_out, duration_s=duration_s, voice=voice)
    logger.log_main("quick_test_end", condition=tag)
    show_end_screen(screen, end_screen_s, "Quick test complete.")


def show_end_screen(screen, hold_s, message="Session complete."):
    """Hold a closing message for hold_s, or until Esc/quit. When it returns the
    caller's finally block shuts down and the process exits on its own."""
    font = pygame.font.SysFont(None, 64)
    clock = pygame.time.Clock()
    t0 = time.monotonic()
    while time.monotonic() - t0 < hold_s:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            if event.type == pygame.KEYDOWN and event.key == KEY_QUIT:
                return
        w, h = screen.get_size()
        screen.fill(BG_COLOR)
        text = font.render(message, True, TEXT_COLOR)
        screen.blit(text, text.get_rect(center=(w // 2, h // 2)))
        pygame.display.flip()
        clock.tick(60)


def _summary(params):
    return " | ".join(f"{speed}: {describe(t)}" for speed, t in params.items())
