"""Draws any participant or researcher screen of the task at any screen size, off
screen, and says what is wrong with it: text that overlaps other text, text that
runs out of the picture, text that is half on and half off a button or circle.

Used by test_screen_fit.py and by tools/screen_pictures.py (before/after pictures).
The real screen functions run unchanged; only the clock, the keyboard and the
display flip are replaced, so a screen is drawn exactly as in a session.

    frame = capture((1280, 720), lambda screen, feed: nback.show_instructions(...,
                    poll=feed.get), until="SPACE")
    frame.problems()  ->  ["'abc' and 'def' overlap", ...]
"""

import os
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

SIZES = [(1024, 600), (1280, 720), (1280, 800), (1440, 900), (1920, 1080), (2560, 1440), (3840, 2160)]
SMALLEST = SIZES[0]
# The test's sizes: the smallest the layouts are held to and one large 16:9. SIZES (all seven, up to 4K) is for pictures.
FIT_SIZES = [SIZES[0], (1920, 1080)]
FRAME_S = 1 / 60


class _Done(Exception):
    pass


class _FontProxy:
    """A font that remembers which text each rendered picture shows."""

    def __init__(self, font, texts):
        self._font, self._texts = font, texts

    def render(self, text, *args, **kwargs):
        surf = self._font.render(text, *args, **kwargs)
        self._texts[id(surf)] = (text, surf)   # surf kept: its id stays unique
        return surf

    def __getattr__(self, name):
        return getattr(self._font, name)


class Feed:
    """Stands in for pygame.event.get: events by call number; each call is one frame of time."""

    def __init__(self, script=None, dt=FRAME_S):
        self.script, self.calls, self.dt = script or {}, 0, dt

    def get(self, *args, **kwargs):
        events = self.script.get(self.calls, [])
        self.calls += 1
        return list(events)

    def now(self):
        return 1000.0 + self.calls * self.dt


def key(k, down=True, **attrs):
    return pygame.event.Event(pygame.KEYDOWN if down else pygame.KEYUP, key=k, mod=0, **attrs)


class Frame:
    def __init__(self, size, image, texts, shapes):
        self.size, self.image, self.texts, self.shapes = size, image, texts, shapes

    def text_rects(self):
        return [(label, ink) for label, ink in self.texts]

    def problems(self):
        out, w_h = [], pygame.Rect(0, 0, *self.size)
        for label, ink in self.texts:
            if not w_h.contains(ink.rect):
                out.append(f"text runs off the screen: {label!r} at {tuple(ink.rect)}")
        for i, (a, ia) in enumerate(self.texts):
            for b, ib in self.texts[i + 1:]:
                if ia.rect.colliderect(ib.rect) and ia.mask.overlap(ib.mask, (ib.rect.x - ia.rect.x, ib.rect.y - ia.rect.y)):
                    out.append(f"text overlaps text: {a!r} and {b!r}")
        for label, ink in self.texts:
            for shape in self.shapes:
                if shape.covers_screen(self.size):
                    continue
                if shape.touches(ink.rect) and not shape.holds(ink.rect):
                    out.append(f"text half on a {shape.kind}: {label!r} at {tuple(ink.rect)}, {shape.kind} {shape.describe()}")
        return out


class _Ink:
    """Where a text's visible pixels are on the screen."""

    def __init__(self, surf, pos):
        box = surf.get_bounding_rect()
        self.rect = box.move(pos)
        self.mask = pygame.mask.from_surface(surf.subsurface(box)) if box.width and box.height else pygame.mask.Mask((0, 0))


class _Shape:
    def __init__(self, kind, rect, radius=None, centre=None):
        self.kind, self.rect, self.radius, self.centre = kind, pygame.Rect(rect), radius, centre

    def covers_screen(self, size):
        return self.rect.width >= size[0] and self.rect.height >= size[1]

    def describe(self):
        return f"r={self.radius} at {self.centre}" if self.radius else str(tuple(self.rect))

    def touches(self, box):
        if not self.radius:
            return self.rect.colliderect(box)
        cx, cy = self.centre
        nearest_x = min(max(cx, box.left), box.right)
        nearest_y = min(max(cy, box.top), box.bottom)
        return (nearest_x - cx) ** 2 + (nearest_y - cy) ** 2 < self.radius ** 2

    def holds(self, box):
        if not self.radius:
            return self.rect.contains(box)
        cx, cy = self.centre
        return all((x - cx) ** 2 + (y - cy) ** 2 <= self.radius ** 2
                   for x in (box.left, box.right) for y in (box.top, box.bottom))


class _Screen(pygame.Surface):
    """The display surface that notes every picture of text put on it."""

    def __init__(self, size, texts):
        super().__init__(size)
        self.seen, self._texts = [], texts

    def blit(self, source, dest, *args, **kwargs):
        pos = dest if not isinstance(dest, pygame.Rect) else dest.topleft
        if source.get_size() != self.get_size() and id(source) in self._texts and source.get_bounding_rect().width:
            self.seen.append((self._texts[id(source)][0], _Ink(source, pos)))
        return super().blit(source, dest, *args, **kwargs)


def capture(size, run, until=None, which=1, script=None, frames=None, dt=FRAME_S):
    """Run `run(screen, feed)` and return the Frame drawn at the end of the
    `which`-th flip whose text includes `until` (or the `frames`-th flip)."""
    pygame.init()
    pygame.font.init()
    texts, shapes, feed = {}, [], Feed(script, dt)
    screen = _Screen(size, texts)
    real = {name: getattr(pygame.draw, name) for name in ("rect", "circle", "polygon")}
    result, seen_flips, matches = [], [0], [0]

    def sys_font(*args, **kwargs):
        return _FontProxy(real_sysfont(*args, **kwargs), texts)

    def flip():
        seen_flips[0] += 1
        shown = {label for label, _ in screen.seen}
        hit = (frames == seen_flips[0]) if frames else any(until in s for s in shown)
        if hit:
            matches[0] += 1
            if frames or matches[0] == which:
                result.append(Frame(size, screen.copy(), list(screen.seen), list(shapes)))
                raise _Done
        screen.seen.clear()
        shapes.clear()

    def draw_rect(surface, color, rect, *args, **kwargs):
        shapes.append(_Shape("button", rect))
        return real["rect"](surface, color, rect, *args, **kwargs)

    def draw_circle(surface, color, centre, radius, *args, **kwargs):
        shapes.append(_Shape("circle", (centre[0] - radius, centre[1] - radius, 2 * radius, 2 * radius), radius, centre))
        return real["circle"](surface, color, centre, radius, *args, **kwargs)

    real_sysfont, real_flip, real_get, real_clock, real_time = (
        pygame.font.SysFont, pygame.display.flip, pygame.event.get, pygame.time.Clock, time.monotonic)

    class _Clock:
        def tick(self, *args):
            return 0

    pygame.font.SysFont, pygame.display.flip, pygame.event.get = sys_font, flip, feed.get
    pygame.time.Clock, time.monotonic = _Clock, feed.now
    pygame.draw.rect, pygame.draw.circle = draw_rect, draw_circle
    try:
        run(screen, feed)
    except _Done:
        pass
    finally:
        (pygame.font.SysFont, pygame.display.flip, pygame.event.get,
         pygame.time.Clock, time.monotonic) = real_sysfont, real_flip, real_get, real_clock, real_time
        pygame.draw.rect, pygame.draw.circle = real["rect"], real["circle"]
    if not result:
        raise AssertionError(f"the screen never showed {until!r} (frames drawn: {seen_flips[0]})")
    return result[0]
