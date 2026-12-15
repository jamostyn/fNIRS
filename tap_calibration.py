import time
import statistics
import pygame

from config import (
    BG_COLOR,
    TEXT_COLOR,
    CIRCLE_COLOR_NORMAL,
    CIRCLE_COLOR_UJJAYI,
    KEY_START,
    KEY_PAUSE,
    KEY_QUIT,
    KEY_TAP,
    KEY_REDO,
    KEY_ACCEPT,
)


INHALE_COLOR = CIRCLE_COLOR_NORMAL   # blue
EXHALE_COLOR = CIRCLE_COLOR_UJJAYI   # orange


def summarize_taps(inhales, exhales, trial_count):
    """Reduce recorded tap durations to the values the experiment will pace from.

    Truncates each list to trial_count (the recorder can overshoot by one event
    on the final press), then returns means, population SDs, and derived BPM.
    Population SD (not sample SD) is used: these are all the breaths recorded,
    not a sample drawn from a larger set.

    Returns (inhales, exhales, mean_in, mean_ex, std_in, std_ex, bpm).
    """
    if not inhales or not exhales:
        raise ValueError("summarize_taps requires at least one inhale and one exhale")
    inhales = inhales[:trial_count]
    exhales = exhales[:trial_count]
    mean_in = sum(inhales) / len(inhales)
    mean_ex = sum(exhales) / len(exhales)
    std_in = statistics.pstdev(inhales) if len(inhales) > 1 else 0.0
    std_ex = statistics.pstdev(exhales) if len(exhales) > 1 else 0.0
    bpm = 60.0 / (mean_in + mean_ex) if (mean_in + mean_ex) > 0 else 0.0
    return inhales, exhales, mean_in, mean_ex, std_in, std_ex, bpm


def _draw_timeline(
    screen, x, y_bar, w, bar_h, inhales, exhales, label_font, axis_font
):
    """Horizontal timeline of inhale/exhale segments scaled to total duration.
    Inhale labels above the bar; exhale labels below; time axis underneath.
    """
    n = min(len(inhales), len(exhales))
    if n == 0:
        return
    segments = []
    for i in range(n):
        segments.append(("inhale", inhales[i]))
        segments.append(("exhale", exhales[i]))
    total = sum(d for _, d in segments)
    if total <= 0:
        return

    cur_x = float(x)
    for kind, dur in segments:
        seg_w = max(1, int(round(dur / total * w)))
        color = INHALE_COLOR if kind == "inhale" else EXHALE_COLOR
        rect = pygame.Rect(int(cur_x), y_bar, seg_w, bar_h)
        pygame.draw.rect(screen, color, rect)
        pygame.draw.rect(screen, (30, 30, 40), rect, 1)

        label = label_font.render(f"{dur:.2f}", True, color)
        if kind == "inhale":
            screen.blit(
                label,
                label.get_rect(midbottom=(int(cur_x) + seg_w // 2, y_bar - 4)),
            )
        else:
            screen.blit(
                label,
                label.get_rect(midtop=(int(cur_x) + seg_w // 2, y_bar + bar_h + 4)),
            )
        cur_x += seg_w

    axis_y = y_bar + bar_h + 38
    pygame.draw.line(screen, (180, 180, 180), (x, axis_y), (x + w, axis_y), 1)
    pygame.draw.line(
        screen, (180, 180, 180), (x, axis_y - 4), (x, axis_y + 4), 1
    )
    pygame.draw.line(
        screen, (180, 180, 180), (x + w, axis_y - 4), (x + w, axis_y + 4), 1
    )
    t0 = axis_font.render("0 s", True, TEXT_COLOR)
    tn = axis_font.render(f"{total:.1f} s", True, TEXT_COLOR)
    screen.blit(t0, t0.get_rect(midtop=(x, axis_y + 6)))
    screen.blit(tn, tn.get_rect(midtop=(x + w, axis_y + 6)))


def _draw_legend(screen, cx, y, font):
    swatch_w, swatch_h = 22, 16
    label_in = font.render("Inhale", True, TEXT_COLOR)
    label_ex = font.render("Exhale", True, TEXT_COLOR)
    gap = 14
    block_w = (
        swatch_w + 6 + label_in.get_width() + 36 + swatch_w + 6 + label_ex.get_width()
    )
    x = cx - block_w // 2
    pygame.draw.rect(screen, INHALE_COLOR, (x, y, swatch_w, swatch_h))
    screen.blit(label_in, (x + swatch_w + 6, y - 2))
    x2 = x + swatch_w + 6 + label_in.get_width() + 36
    pygame.draw.rect(screen, EXHALE_COLOR, (x2, y, swatch_w, swatch_h))
    screen.blit(label_ex, (x2 + swatch_w + 6, y - 2))


def _wait_for_start(screen, lines, hint):
    clock = pygame.time.Clock()
    font_line = pygame.font.SysFont(None, 44)
    font_hint = pygame.font.SysFont(None, 30)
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
        w, h = screen.get_size()
        screen.fill(BG_COLOR)
        y = h // 2 - (len(lines) - 1) * 30
        for line in lines:
            surf = font_line.render(line, True, TEXT_COLOR)
            screen.blit(surf, surf.get_rect(center=(w // 2, y)))
            y += 60
        hint_surf = font_hint.render(hint, True, TEXT_COLOR)
        screen.blit(hint_surf, hint_surf.get_rect(center=(w // 2, h - 80)))
        pygame.display.flip()
        clock.tick(60)


def tap_calibrate(screen, pause_mgr, logger, speed, trial_count):
    """Tap-based calibration.

    Participant HOLDS spacebar during inhale, RELEASES during exhale.
    For trial_count complete inhale/exhale pairs we collect durations and
    return their averages. Holds are not collected here; returned as 0.0.

    Returns (mean_inhale_s, mean_exhale_s, 0.0, 0.0).
    """
    speed_label = "Normal Breathing" if speed == "normal" else "Slow Breathing"
    cond_tag = f"tap_calibration_{speed}"

    while True:  # redo loop
        _wait_for_start(
            screen,
            [
                f"Tap Calibration - {speed_label}",
                f"You will record {trial_count} breaths.",
                "HOLD spacebar while inhaling.",
                "RELEASE spacebar while exhaling.",
                "After your final exhale, press SPACE once more to mark its end.",
            ],
            "Researcher: press SPACE to begin",
        )

        logger.log_main(
            "tap_calibration_start", condition=cond_tag, value=f"trials={trial_count}"
        )

        inhales = []
        exhales = []
        press_time = None
        release_time = None

        clock = pygame.time.Clock()
        font_title = pygame.font.SysFont(None, 56)
        font_counter = pygame.font.SysFont(None, 64)
        font_state = pygame.font.SysFont(None, 96)
        font_hint = pygame.font.SysFont(None, 30)

        # Recording loop: stop once we have trial_count inhales AND trial_count exhales
        while min(len(inhales), len(exhales)) < trial_count:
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
                    elif event.key == KEY_TAP:
                        t = time.monotonic()
                        if release_time is not None:
                            dur = t - release_time
                            exhales.append(dur)
                            logger.log_main(
                                "tap_exhale",
                                condition=cond_tag,
                                value=f"dur={dur:.3f},n={len(exhales)}",
                            )
                            release_time = None
                        press_time = t
                        logger.log_main("tap_press", condition=cond_tag)
                if event.type == pygame.KEYUP and event.key == KEY_TAP:
                    t = time.monotonic()
                    if press_time is not None:
                        dur = t - press_time
                        inhales.append(dur)
                        logger.log_main(
                            "tap_inhale",
                            condition=cond_tag,
                            value=f"dur={dur:.3f},n={len(inhales)}",
                        )
                        press_time = None
                        release_time = t
                        logger.log_main("tap_release", condition=cond_tag)

            w, h = screen.get_size()
            screen.fill(BG_COLOR)

            title = font_title.render(
                f"Tap Calibration - {speed_label}", True, CIRCLE_COLOR_NORMAL
            )
            screen.blit(title, title.get_rect(center=(w // 2, 100)))

            completed = min(len(inhales), len(exhales))
            current_index = min(completed + 1, trial_count)
            counter = font_counter.render(
                f"Breath {current_index} of {trial_count}", True, TEXT_COLOR
            )
            screen.blit(counter, counter.get_rect(center=(w // 2, h // 2 - 80)))

            if press_time is not None:
                state = "Inhaling"
                state_color = (120, 200, 255)
            elif release_time is not None:
                state = "Exhaling"
                state_color = (255, 180, 120)
            else:
                state = "Ready"
                state_color = TEXT_COLOR
            state_surf = font_state.render(state, True, state_color)
            screen.blit(state_surf, state_surf.get_rect(center=(w // 2, h // 2 + 40)))

            hint = font_hint.render(
                "HOLD spacebar while inhaling. RELEASE while exhaling.",
                True,
                TEXT_COLOR,
            )
            screen.blit(hint, hint.get_rect(center=(w // 2, h - 120)))
            hint2 = font_hint.render(
                "After your final exhale, press SPACE once more to mark its end.",
                True,
                TEXT_COLOR,
            )
            screen.blit(hint2, hint2.get_rect(center=(w // 2, h - 80)))

            pygame.display.flip()
            clock.tick(60)

        inhales, exhales, mean_in, mean_ex, std_in, std_ex, bpm = summarize_taps(
            inhales, exhales, trial_count
        )

        logger.log_main(
            "tap_calibration_computed",
            condition=cond_tag,
            value=(
                f"mean_inhale={mean_in:.3f},std_inhale={std_in:.3f},"
                f"mean_exhale={mean_ex:.3f},std_exhale={std_ex:.3f},bpm={bpm:.3f}"
            ),
        )

        font_result = pygame.font.SysFont(None, 44)
        font_opt = pygame.font.SysFont(None, 36)
        font_timeline_label = pygame.font.SysFont(None, 20)
        font_axis = pygame.font.SysFont(None, 22)
        font_legend = pygame.font.SysFont(None, 24)

        decision = None
        while decision is None:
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
                    elif event.key == KEY_REDO:
                        decision = "redo"
                    elif event.key == KEY_ACCEPT:
                        decision = "accept"

            w, h = screen.get_size()
            screen.fill(BG_COLOR)
            title = font_title.render(
                f"Tap Calibration Results - {speed_label}",
                True,
                CIRCLE_COLOR_NORMAL,
            )
            screen.blit(title, title.get_rect(center=(w // 2, 60)))

            _draw_legend(screen, w // 2, 110, font_legend)

            graph_x = 80
            graph_w = w - 160
            bar_y = 180
            bar_h = 44
            _draw_timeline(
                screen,
                graph_x,
                bar_y,
                graph_w,
                bar_h,
                inhales,
                exhales,
                font_timeline_label,
                font_axis,
            )

            lines = [
                f"Average inhale: {mean_in:.2f} s   (sd {std_in:.2f})",
                f"Average exhale: {mean_ex:.2f} s   (sd {std_ex:.2f})",
                f"Computed rate: {bpm:.2f} BPM",
            ]
            y = bar_y + bar_h + 110
            for line in lines:
                surf = font_result.render(line, True, TEXT_COLOR)
                screen.blit(surf, surf.get_rect(center=(w // 2, y)))
                y += 56

            opt = font_opt.render(
                "[ Enter ] accept    [ R ] redo    [ Esc ] quit",
                True,
                TEXT_COLOR,
            )
            screen.blit(opt, opt.get_rect(center=(w // 2, h - 60)))

            pygame.display.flip()
            pygame.time.Clock().tick(60)

        if decision == "accept":
            logger.log_main(
                "tap_calibration_accepted",
                condition=cond_tag,
                value=f"inhale={mean_in:.3f},exhale={mean_ex:.3f}",
            )
            return mean_in, mean_ex, 0.0, 0.0

        logger.log_main("tap_calibration_redo", condition=cond_tag)
