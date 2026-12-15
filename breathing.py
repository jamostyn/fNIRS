import functools
import time
from typing import NamedTuple

import pygame

from config import (
    BG_COLOR,
    BREATHING_FULL_HEIGHT,
    CIRCLE_CLEARANCE,
    CONDITION_LABEL_Y,
    TIMER_FROM_BOTTOM,
    TEXT_COLOR,
    CIRCLE_MIN_RADIUS,
    CIRCLE_MAX_RADIUS,
    CIRCLE_COLOR_NORMAL,
    CIRCLE_COLOR_UJJAYI,
    CIRCLE_CENTER_TEXT_COLOR,
    CONDITION_LABEL_FONT_SIZE,
    PHASE_LABEL_FONT_SIZE,
    TIMER_FONT_SIZE,
    CONDITION_DURATION_S,
    PHASE_MIN_S,
    KEY_PAUSE,
    KEY_QUIT,
)
from pause import scene_elapsed
import timings


def compute_phase(elapsed, inhale_s, exhale_s, hold_in, hold_out):
    """Return (phase_name, radius_fraction) for the breathing cycle.

    radius_fraction is in [0, 1]; 0 maps to CIRCLE_MIN_RADIUS, 1 to the scene's largest radius.
    Cycle: inhale -> hold (held full) -> exhale -> hold (held empty) -> repeat.
    Either hold can be 0, in which case that phase is skipped.
    """
    inhale_s = max(PHASE_MIN_S, inhale_s)
    exhale_s = max(PHASE_MIN_S, exhale_s)
    hold_in = max(0.0, hold_in)
    hold_out = max(0.0, hold_out)
    cycle_s = inhale_s + hold_in + exhale_s + hold_out

    t = elapsed % cycle_s
    if t < inhale_s:
        return "Inhale", t / inhale_s
    t2 = t - inhale_s
    if t2 < hold_in:
        return "Hold", 1.0
    t3 = t2 - hold_in
    if t3 < exhale_s:
        return "Exhale", 1.0 - (t3 / exhale_s)
    return "Hold", 0.0


class SceneLayout(NamedTuple):
    label_y: int       # centre of the condition label
    timer_y: int       # centre of the countdown
    max_radius: int    # the circle at full inhale


@functools.lru_cache(maxsize=8)
def scene_layout(h):
    """Where the breathing scene's parts go on a screen h pixels high.

    From BREATHING_FULL_HEIGHT up: the fixed places and the full circle. Below
    it the full circle would run into the label, so label and countdown are
    placed in proportion to the height and the circle's largest size is the free
    height between them. Manual calibration draws the same scene without the
    countdown and gets the same circle, so the participant learns the size used
    in the session."""
    if h >= BREATHING_FULL_HEIGHT:
        return SceneLayout(CONDITION_LABEL_Y, h - TIMER_FROM_BOTTOM, CIRCLE_MAX_RADIUS)
    label_y = round(CONDITION_LABEL_Y * h / BREATHING_FULL_HEIGHT)
    timer_y = h - round(TIMER_FROM_BOTTOM * h / BREATHING_FULL_HEIGHT)
    # Font heights, not one text's: every label and every time gives the same circle.
    label_bottom = label_y + pygame.font.SysFont(None, CONDITION_LABEL_FONT_SIZE).get_height() // 2 + 1
    timer_top = timer_y - pygame.font.SysFont(None, TIMER_FONT_SIZE).get_height() // 2 - 1
    free = min(h // 2 - label_bottom, timer_top - h // 2) - CIRCLE_CLEARANCE
    return SceneLayout(label_y, timer_y, max(CIRCLE_MIN_RADIUS, min(CIRCLE_MAX_RADIUS, free)))


def radius_for_fraction(frac, max_radius=CIRCLE_MAX_RADIUS):
    """Map a phase fraction in [0, 1] to a pixel radius.

    0 is full exhale (CIRCLE_MIN_RADIUS), 1 is full inhale (max_radius).
    The participant follows the circle, not the text label, so this mapping
    must not be inverted.
    """
    frac = max(0.0, min(1.0, frac))
    return int(CIRCLE_MIN_RADIUS + (max_radius - CIRCLE_MIN_RADIUS) * frac)


def condition_visuals(technique):
    """Return (label, color) for a technique. This is the only cue telling the
    participant which breathing technique to use, so the pairing is load-bearing.
    """
    if technique == "ujjayi":
        return "Ujjayi Breathing", CIRCLE_COLOR_UJJAYI
    return "Normal Breathing", CIRCLE_COLOR_NORMAL


def cycle_bpm(inhale_s, exhale_s, hold_in, hold_out):
    return timings.cycle_bpm(inhale_s, exhale_s, hold_in, hold_out)


def draw_breathing_scene(
    screen,
    condition_label,
    phase_name,
    radius_frac,
    condition_label_color,
    circle_color,
    elapsed=None,
    total=None,
    max_radius=None,
):
    """max_radius: a smaller largest circle than the screen's own (manual
    calibration, when the researcher's lines need the room); None = the layout's."""
    w, h = screen.get_size()
    layout = scene_layout(h)
    screen.fill(BG_COLOR)

    font_cond = pygame.font.SysFont(None, CONDITION_LABEL_FONT_SIZE)
    cond_surf = font_cond.render(condition_label, True, condition_label_color)
    screen.blit(cond_surf, cond_surf.get_rect(center=(w // 2, layout.label_y)))

    radius = radius_for_fraction(radius_frac, max_radius or layout.max_radius)
    pygame.draw.circle(screen, circle_color, (w // 2, h // 2), radius)

    font_phase = pygame.font.SysFont(None, PHASE_LABEL_FONT_SIZE)
    phase_surf = font_phase.render(phase_name, True, CIRCLE_CENTER_TEXT_COLOR)
    screen.blit(phase_surf, phase_surf.get_rect(center=(w // 2, h // 2)))

    if elapsed is not None and total is not None:
        remaining = max(0, int(total - elapsed))
        mm, ss = divmod(remaining, 60)
        font_timer = pygame.font.SysFont(None, TIMER_FONT_SIZE)
        timer_surf = font_timer.render(f"{mm:02d}:{ss:02d}", True, TEXT_COLOR)
        screen.blit(timer_surf, timer_surf.get_rect(center=(w // 2, layout.timer_y)))


def phase_duration(phase, previous_phase, inhale_s, exhale_s, hold_in, hold_out):
    """How long the phase that is just starting will last.

    compute_phase names both holds "Hold", so which hold it is comes from the
    phase before it: after an inhale it is hold_in, after an exhale hold_out.
    """
    if phase == "Inhale":
        return inhale_s
    if phase == "Exhale":
        return exhale_s
    if previous_phase == "Inhale":
        return hold_in
    if previous_phase == "Exhale":
        return hold_out
    return min(hold_in, hold_out)  # unknown which hold: assume the shorter


def run_condition(screen, pause_mgr, logger, speed, technique,
                  inhale_s, exhale_s, hold_in, hold_out,
                  duration_s=CONDITION_DURATION_S, voice=None):
    """Run one breathing condition for duration_s (the protocol's
    CONDITION_DURATION_S unless a quick test asks for less).

    voice: a voice.VoiceCues to speak each phase as it starts, or None.
    """
    technique_label, circle_color = condition_visuals(technique)
    condition_tag = f"{speed}_{technique}"

    bpm = cycle_bpm(inhale_s, exhale_s, hold_in, hold_out)
    params_str = (
        f"inhale={inhale_s},exhale={exhale_s},"
        f"hold_in={hold_in},hold_out={hold_out},bpm={bpm:.3f}"
    )
    logger.log_main("condition_start", condition=condition_tag, value=params_str)

    clock = pygame.time.Clock()
    scene_start = time.monotonic()
    scene_pause_offset = pause_mgr.paused_total
    last_phase = None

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
                    pause_mgr.toggle(context=condition_tag)
                    pause_mgr.handle_pause_loop(context=condition_tag)

        elapsed = scene_elapsed(scene_start, scene_pause_offset, pause_mgr)
        if elapsed >= duration_s:
            if voice is not None:
                voice.stop()
            logger.log_main("condition_end", condition=condition_tag, value=params_str)
            return

        phase_name, radius_frac = compute_phase(elapsed, inhale_s, exhale_s, hold_in, hold_out)
        if phase_name != last_phase:
            cue = ""
            if voice is not None:
                length = phase_duration(phase_name, last_phase, inhale_s, exhale_s, hold_in, hold_out)
                cue = voice.cue(phase_name, length)
            logger.log_main("breath_phase", condition=condition_tag, phase=phase_name, value=cue)
            last_phase = phase_name

        draw_breathing_scene(
            screen,
            technique_label,
            phase_name,
            radius_frac,
            condition_label_color=circle_color,
            circle_color=circle_color,
            elapsed=elapsed,
            total=duration_s,
        )
        pygame.display.flip()
        clock.tick(60)
