import time
import pygame

from config import (
    TEXT_COLOR,
    NORMAL_BPM_RANGE,
    SLOW_BPM_RANGE,
    INHALE_DEFAULT_NORMAL_S,
    EXHALE_DEFAULT_NORMAL_S,
    INHALE_DEFAULT_SLOW_S,
    EXHALE_DEFAULT_SLOW_S,
    PHASE_STEP_S,
    PHASE_MIN_S,
    HOLD_IN_DEFAULT_S,
    HOLD_OUT_DEFAULT_S,
    HOLD_STEP_S,
    HOLD_MIN_S,
    HOLD_MAX_S,
    CIRCLE_COLOR_NORMAL,
    KEY_INHALE_UP,
    KEY_INHALE_DOWN,
    KEY_EXHALE_UP,
    KEY_EXHALE_DOWN,
    KEY_HOLD_IN_UP,
    KEY_HOLD_IN_DOWN,
    KEY_HOLD_OUT_UP,
    KEY_HOLD_OUT_DOWN,
    KEY_HOLD_ZERO,
    KEY_CONFIRM,
    KEY_PAUSE,
    KEY_QUIT,
)
import screen_fit
from breathing import compute_phase, draw_breathing_scene, cycle_bpm, scene_layout
from pause import scene_elapsed


def _clamp_hold(v):
    return max(HOLD_MIN_S, min(HOLD_MAX_S, v))


def _clamp_phase(v):
    return max(PHASE_MIN_S, v)


def _snap(v, step):
    return round(v / step) * step


def calibrate(screen, pause_mgr, logger, speed):
    """Calibration for 'normal' or 'slow' breathing.

    Researcher adjusts durations directly:
      - inhale:     q / w
      - exhale:     a / s
      - inhale hold: [ / ]
      - exhale hold: ; / '
      - 0 zeros both holds
      - Enter locks the configuration
    BPM is shown as a derived value; suggested range is shown but not enforced.
    Returns (inhale_s, exhale_s, hold_in, hold_out).
    """
    if speed == "normal":
        inhale_s = float(INHALE_DEFAULT_NORMAL_S)
        exhale_s = float(EXHALE_DEFAULT_NORMAL_S)
        bpm_range = NORMAL_BPM_RANGE
        label = "Normal Breathing Calibration"
    else:
        inhale_s = float(INHALE_DEFAULT_SLOW_S)
        exhale_s = float(EXHALE_DEFAULT_SLOW_S)
        bpm_range = SLOW_BPM_RANGE
        label = "Slow Breathing Calibration"

    hold_in = float(HOLD_IN_DEFAULT_S)
    hold_out = float(HOLD_OUT_DEFAULT_S)

    cond_tag = f"calibration_{speed}"

    def params_str():
        return (
            f"inhale={inhale_s:.2f},exhale={exhale_s:.2f},"
            f"hold_in={hold_in:.2f},hold_out={hold_out:.2f},"
            f"bpm={cycle_bpm(inhale_s, exhale_s, hold_in, hold_out):.3f}"
        )

    logger.log_main("calibration_start", condition=cond_tag, value=params_str())

    text_plan = None   # where the researcher's lines go; worked out once the screen's size is known

    clock = pygame.time.Clock()
    scene_start = time.monotonic()
    scene_pause_offset = pause_mgr.paused_total

    def reset_cycle():
        nonlocal scene_start, scene_pause_offset
        scene_start = time.monotonic()
        scene_pause_offset = pause_mgr.paused_total

    def log_adjust():
        logger.log_main(
            "calibration_adjust", condition=cond_tag, value=params_str()
        )

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                raise SystemExit
            if event.type == pygame.KEYDOWN:
                if event.key == KEY_QUIT:
                    pygame.quit()
                    raise SystemExit
                if event.key == KEY_PAUSE:
                    pause_mgr.toggle(context=cond_tag)
                    pause_mgr.handle_pause_loop(context=cond_tag)
                elif event.key == KEY_INHALE_UP:
                    new_v = _clamp_phase(_snap(inhale_s + PHASE_STEP_S, PHASE_STEP_S))
                    if new_v != inhale_s:
                        inhale_s = new_v
                        reset_cycle(); log_adjust()
                elif event.key == KEY_INHALE_DOWN:
                    new_v = _clamp_phase(_snap(inhale_s - PHASE_STEP_S, PHASE_STEP_S))
                    if new_v != inhale_s:
                        inhale_s = new_v
                        reset_cycle(); log_adjust()
                elif event.key == KEY_EXHALE_UP:
                    new_v = _clamp_phase(_snap(exhale_s + PHASE_STEP_S, PHASE_STEP_S))
                    if new_v != exhale_s:
                        exhale_s = new_v
                        reset_cycle(); log_adjust()
                elif event.key == KEY_EXHALE_DOWN:
                    new_v = _clamp_phase(_snap(exhale_s - PHASE_STEP_S, PHASE_STEP_S))
                    if new_v != exhale_s:
                        exhale_s = new_v
                        reset_cycle(); log_adjust()
                elif event.key == KEY_HOLD_IN_UP:
                    new_h = _clamp_hold(_snap(hold_in + HOLD_STEP_S, HOLD_STEP_S))
                    if new_h != hold_in:
                        hold_in = new_h
                        reset_cycle(); log_adjust()
                elif event.key == KEY_HOLD_IN_DOWN:
                    new_h = _clamp_hold(_snap(hold_in - HOLD_STEP_S, HOLD_STEP_S))
                    if new_h != hold_in:
                        hold_in = new_h
                        reset_cycle(); log_adjust()
                elif event.key == KEY_HOLD_OUT_UP:
                    new_h = _clamp_hold(_snap(hold_out + HOLD_STEP_S, HOLD_STEP_S))
                    if new_h != hold_out:
                        hold_out = new_h
                        reset_cycle(); log_adjust()
                elif event.key == KEY_HOLD_OUT_DOWN:
                    new_h = _clamp_hold(_snap(hold_out - HOLD_STEP_S, HOLD_STEP_S))
                    if new_h != hold_out:
                        hold_out = new_h
                        reset_cycle(); log_adjust()
                elif event.key == KEY_HOLD_ZERO:
                    if hold_in != 0.0 or hold_out != 0.0:
                        hold_in = 0.0
                        hold_out = 0.0
                        reset_cycle(); log_adjust()
                elif event.key == KEY_CONFIRM:
                    logger.log_main(
                        "calibration_locked", condition=cond_tag, value=params_str()
                    )
                    return inhale_s, exhale_s, hold_in, hold_out

        elapsed = scene_elapsed(scene_start, scene_pause_offset, pause_mgr)
        phase_name, radius_frac = compute_phase(
            elapsed, inhale_s, exhale_s, hold_in, hold_out
        )

        w, h = screen.get_size()
        if text_plan is None:
            text_plan = screen_fit.stack_under_circle(
                (36, 32, 26, 26), (h - 190, h - 150, h - 90, h - 60), w, h, scene_layout(h).max_radius)
        scale, ys, radius = text_plan
        draw_breathing_scene(
            screen,
            label,
            phase_name,
            radius_frac,
            condition_label_color=CIRCLE_COLOR_NORMAL,
            circle_color=CIRCLE_COLOR_NORMAL,
            elapsed=None,
            total=None,
            max_radius=radius,
        )

        bpm = cycle_bpm(inhale_s, exhale_s, hold_in, hold_out)
        in_range = bpm_range[0] <= bpm <= bpm_range[1]
        lines = [
            (f"Inhale: {inhale_s:.2f}s    Exhale: {exhale_s:.2f}s    "
             f"Inhale hold: {hold_in:.2f}s    Exhale hold: {hold_out:.2f}s", 36, TEXT_COLOR),
            (f"Computed rate: {bpm:.2f} BPM    (suggested {bpm_range[0]}-{bpm_range[1]})",
             32, TEXT_COLOR if in_range else (255, 180, 180)),
            ("[ q / w ] inhale   [ a / s ] exhale   [ [ / ] ] inhale hold   [ ; / ' ] exhale hold   [ 0 ] no holds",
             26, TEXT_COLOR),
            ("[ Enter ] lock   [ P ] pause   [ Esc ] quit", 26, TEXT_COLOR),
        ]
        for (text, size, color), y in zip(lines, ys):
            surf = screen_fit.font_at(max(22, size * scale) if scale < 1 else size).render(text, True, color)
            screen.blit(surf, surf.get_rect(center=(w // 2, y)))

        pygame.display.flip()
        clock.tick(60)
