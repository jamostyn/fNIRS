import time
import pygame

from config import KEY_PAUSE, KEY_QUIT, TEXT_COLOR


class PauseManager:
    """Tracks global paused time. Scenes snapshot paused_total at scene start
    and subtract the delta when computing elapsed time.
    """

    def __init__(self, screen, logger=None):
        self.screen = screen
        self.logger = logger
        self.paused_total = 0.0
        self.is_paused = False
        self._pause_start = None
        self._font = pygame.font.SysFont(None, 96)
        self._hint_font = pygame.font.SysFont(None, 36)

    def toggle(self, context=""):
        if self.is_paused:
            self.paused_total += time.monotonic() - self._pause_start
            self.is_paused = False
            if self.logger:
                self.logger.log_main("pause_off", condition=context)
        else:
            self._pause_start = time.monotonic()
            self.is_paused = True
            if self.logger:
                self.logger.log_main("pause_on", condition=context)

    def _draw_overlay(self):
        w, h = self.screen.get_size()
        overlay = pygame.Surface((w, h), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))
        text = self._font.render("PAUSED", True, TEXT_COLOR)
        self.screen.blit(text, text.get_rect(center=(w // 2, h // 2 - 20)))
        hint = self._hint_font.render(
            "Press P to resume", True, TEXT_COLOR
        )
        self.screen.blit(hint, hint.get_rect(center=(w // 2, h // 2 + 60)))

    def handle_pause_loop(self, context=""):
        """Block until researcher unpauses. Keeps drawing overlay."""
        clock = pygame.time.Clock()
        while self.is_paused:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    raise SystemExit
                if event.type == pygame.KEYDOWN:
                    if event.key == KEY_QUIT:
                        pygame.quit()
                        raise SystemExit
                    if event.key == KEY_PAUSE:
                        self.toggle(context)
                        return
            self._draw_overlay()
            pygame.display.flip()
            clock.tick(60)


def scene_elapsed(scene_start, scene_pause_offset, pause_mgr):
    """Elapsed time within a scene, excluding any pause time accumulated since it began."""
    return (time.monotonic() - scene_start) - (
        pause_mgr.paused_total - scene_pause_offset
    )
