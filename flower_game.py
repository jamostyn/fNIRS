import time
import random
import pygame

from config import (
    BG_COLOR,
    TEXT_COLOR,
    REST_DURATION_S,
    FLOWER_SPAWN_INTERVAL_S,
    FLOWER_WILT_DURATION_S,
    FLOWER_MAX_CONCURRENT,
    FLOWER_RADIUS,
    FLOWER_COLORS,
    FLOWER_WILT_COLOR,
    FLOWER_WILT_FADE_START_FRAC,
    SCORE_FONT_SIZE,
    TIMER_FONT_SIZE,
    KEY_PAUSE,
    KEY_QUIT,
)
from pause import scene_elapsed


class Flower:
    _next_id = 1

    def __init__(self, x, y, spawn_elapsed):
        self.id = Flower._next_id
        Flower._next_id += 1
        self.x = x
        self.y = y
        self.spawn_elapsed = spawn_elapsed  # scene-elapsed seconds at spawn
        self.color = random.choice(FLOWER_COLORS)
        self.picked = False
        self.wilt_logged = False

    def age(self, now_elapsed):
        return now_elapsed - self.spawn_elapsed

    def is_expired(self, now_elapsed):
        return self.age(now_elapsed) >= FLOWER_WILT_DURATION_S

    def current_color(self, now_elapsed):
        a = self.age(now_elapsed) / FLOWER_WILT_DURATION_S
        if a < FLOWER_WILT_FADE_START_FRAC:
            return self.color
        t = (a - FLOWER_WILT_FADE_START_FRAC) / (1.0 - FLOWER_WILT_FADE_START_FRAC)
        t = max(0.0, min(1.0, t))
        return tuple(
            int(self.color[i] * (1 - t) + FLOWER_WILT_COLOR[i] * t) for i in range(3)
        )


def flower_at(flowers, mx, my):
    """Topmost unpicked flower under the cursor, or None.

    Iterates newest-first so the flower drawn on top is the one picked. The hit
    radius must match the drawn radius or participants miss clicks that look
    like hits.
    """
    for flower in reversed(flowers):
        if flower.picked:
            continue
        dx = mx - flower.x
        dy = my - flower.y
        if dx * dx + dy * dy <= FLOWER_RADIUS * FLOWER_RADIUS:
            return flower
    return None


def live_flowers(flowers, elapsed):
    """Flowers still on screen: neither picked nor wilted away."""
    return [f for f in flowers if (not f.picked) and (not f.is_expired(elapsed))]


def should_spawn(elapsed, last_spawn_elapsed, live_count):
    """Whether to spawn now: interval elapsed and screen not already full."""
    return (
        elapsed - last_spawn_elapsed >= FLOWER_SPAWN_INTERVAL_S
        and live_count < FLOWER_MAX_CONCURRENT
    )


def run_rest(screen, pause_mgr, logger, duration_s=REST_DURATION_S):
    logger.log_main("rest_start", condition="rest")

    w, h = screen.get_size()
    margin = FLOWER_RADIUS + 20
    clock = pygame.time.Clock()
    scene_start = time.monotonic()
    scene_pause_offset = pause_mgr.paused_total
    last_spawn_elapsed = -1e9
    flowers = []
    score = 0

    font_score = pygame.font.SysFont(None, SCORE_FONT_SIZE)
    font_timer = pygame.font.SysFont(None, TIMER_FONT_SIZE)
    font_label = pygame.font.SysFont(None, 48)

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
                    pause_mgr.toggle(context="rest")
                    pause_mgr.handle_pause_loop(context="rest")
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                mx, my = event.pos
                hit = flower_at(flowers, mx, my)
                if hit is not None:
                    hit.picked = True
                    score += 1
                    logger.log_flower("pick", hit.id, hit.x, hit.y)

        elapsed = scene_elapsed(scene_start, scene_pause_offset, pause_mgr)
        if elapsed >= duration_s:
            logger.log_main("rest_end", condition="rest", value=f"score={score}")
            return

        active_live = live_flowers(flowers, elapsed)
        if should_spawn(elapsed, last_spawn_elapsed, len(active_live)):
            x = random.randint(margin, w - margin)
            y = random.randint(margin + 100, h - margin - 80)
            f = Flower(x, y, elapsed)
            flowers.append(f)
            last_spawn_elapsed = elapsed
            logger.log_flower("spawn", f.id, x, y)

        for f in flowers:
            if (not f.picked) and f.is_expired(elapsed) and (not f.wilt_logged):
                logger.log_flower("wilt", f.id, f.x, f.y)
                f.wilt_logged = True
        flowers = [
            f for f in flowers if (not f.picked) and (not f.is_expired(elapsed))
        ]

        screen.fill(BG_COLOR)
        label_surf = font_label.render(
            "Rest - pick the flowers before they wilt", True, TEXT_COLOR
        )
        screen.blit(label_surf, label_surf.get_rect(center=(w // 2, 50)))

        for f in flowers:
            color = f.current_color(elapsed)
            pygame.draw.rect(
                screen,
                (60, 130, 60),
                (f.x - 4, f.y, 8, FLOWER_RADIUS + 20),
            )
            pygame.draw.circle(screen, color, (f.x, f.y), FLOWER_RADIUS)
            pygame.draw.circle(
                screen, (255, 230, 120), (f.x, f.y), FLOWER_RADIUS // 3
            )

        score_surf = font_score.render(f"Picked: {score}", True, TEXT_COLOR)
        screen.blit(score_surf, (30, 30))

        remaining = max(0, int(duration_s - elapsed))
        mm, ss = divmod(remaining, 60)
        timer_surf = font_timer.render(f"{mm:02d}:{ss:02d}", True, TEXT_COLOR)
        screen.blit(timer_surf, timer_surf.get_rect(topright=(w - 30, 30)))

        pygame.display.flip()
        clock.tick(60)
