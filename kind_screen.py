"""The first screen of every session: is this a pilot or a study session?

For the researcher, before the setup screen. Nothing is chosen beforehand, so
neither kind can be started by habit. The study folder is looked at only after
"Study session" is clicked; if it can't be used the reason is shown and the
session doesn't start. The setup screen then shows the choice in a band
(draw_band). Back and Forward go between the two screens (set_up). Nothing of
this is on screen once the session itself runs.
"""

import os

import pygame

import session_kind
from screen_fit import wrap  # noqa: F401  (kept here for its callers)
from config import BG_COLOR, KEY_QUIT, TEXT_COLOR

# Far apart in hue and in brightness; the words are always there as well.
KIND_COLORS = {session_kind.PILOT: (70, 90, 125), session_kind.STUDY: (150, 60, 40)}
ERROR_COLOR = (255, 140, 140)
BUTTON_W, BUTTON_H, BUTTON_GAP = 440, 120, 60
BAND_H = 40
NAV_W, NAV_H = 100, 34
MARGIN = 24
DIM_COLOR = (110, 110, 120)


def button_rects(w, h):
    """{kind: rect}, side by side in the middle of the screen."""
    x = (w - 2 * BUTTON_W - BUTTON_GAP) // 2
    y = h // 2 - BUTTON_H
    return {kind: pygame.Rect(x + i * (BUTTON_W + BUTTON_GAP), y, BUTTON_W, BUTTON_H)
            for i, kind in enumerate(session_kind.KINDS)}


def nav_rects():
    """{"Back": rect, "Forward": rect}, top left, below the band."""
    return {name: pygame.Rect(MARGIN + i * (NAV_W + 8), BAND_H + 10, NAV_W, NAV_H)
            for i, name in enumerate(("Back", "Forward"))}


def draw_nav(screen, live):
    """Back and Forward; the one not in `live` is grey."""
    font = pygame.font.SysFont(None, 26)
    for name, rect in nav_rects().items():
        color = TEXT_COLOR if name == live else DIM_COLOR
        pygame.draw.rect(screen, color, rect, 1, border_radius=6)
        _text(screen, font, name, color, rect.center)


def nav_event(event, name):
    """Whether this event asks for Back or Forward: its button, or Cmd+[ / Cmd+]."""
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        return nav_rects()[name].collidepoint(event.pos)
    key = {"Back": pygame.K_LEFTBRACKET, "Forward": pygame.K_RIGHTBRACKET}[name]
    return event.type == pygame.KEYDOWN and event.key == key and bool(event.mod & pygame.KMOD_META)


def _text(screen, font, text, color, center):
    surf = font.render(text, True, color)
    screen.blit(surf, surf.get_rect(center=center))


def draw_band(screen, place):
    """The coloured band across the top of the setup screen."""
    w = screen.get_width()
    pygame.draw.rect(screen, KIND_COLORS[place.kind], (0, 0, w, BAND_H))
    font = pygame.font.SysFont(None, 30)
    if place.kind == session_kind.STUDY:   # a line as well as the colour
        pygame.draw.rect(screen, TEXT_COLOR, (0, BAND_H - 4, w, 4))
    path = os.path.abspath(place.root)
    text = f"{place.title}  -  saved in {path}"
    while len(path) > 1 and font.size(text)[0] > w - 2 * MARGIN:
        path = path[1:]                    # the end of the path says most
        text = f"{place.title}  -  saved in …{path}"
    _text(screen, font, text, TEXT_COLOR, (w // 2, BAND_H // 2))


def draw(screen, problem, forward=False):
    w, h = screen.get_size()
    big, mid, small = (pygame.font.SysFont(None, size) for size in (64, 44, 26))
    screen.fill(BG_COLOR)
    rects = button_rects(w, h)
    top = rects[session_kind.PILOT].top
    _text(screen, big, "Pilot or study session?", TEXT_COLOR, (w // 2, top - 90))
    notes = {session_kind.PILOT: "Not study data. Saved with the pilot data",
             session_kind.STUDY: "Real data. Saved in the study folder"}
    for kind, rect in rects.items():
        pygame.draw.rect(screen, KIND_COLORS[kind], rect, border_radius=8)
        pygame.draw.rect(screen, TEXT_COLOR, rect, 2, border_radius=8)
        _text(screen, mid, f"{kind.capitalize()} session", TEXT_COLOR, (rect.centerx, rect.centery - 14))
        _text(screen, small, notes[kind], TEXT_COLOR, (rect.centerx, rect.centery + 28))
    if problem:
        y = rects[session_kind.PILOT].bottom + 40
        for line in wrap(problem + "\nClick again to check.", lambda t: small.size(t)[0], w - 4 * MARGIN):
            _text(screen, small, line, ERROR_COLOR, (w // 2, y))
            y += small.get_linesize()
    _text(screen, small, "Click one to continue. Esc to quit.", TEXT_COLOR, (w // 2, h - 40))
    draw_nav(screen, "Forward" if forward else None)
    pygame.display.flip()


def set_up(screen, pilot_place, run_setup):
    """Both researcher screens before a session: (Place, setup choices).
    run_setup(screen, place) returns the choices, or None for Back."""
    came_from = None
    while True:
        place = choose(screen, pilot_place, came_from)
        choices = run_setup(screen, place)
        if choices is not None:
            return place, choices
        came_from = place.kind


def choose(screen, pilot_place, came_from=None, find_study=session_kind.study, poll=pygame.event.get):
    """Wait until a kind is clicked that can be saved now; returns its Place.
    came_from: the kind Forward goes to again, after Back from its setup screen."""
    problem = None
    clock = pygame.time.Clock()
    while True:
        rects = button_rects(*screen.get_size())
        for event in poll():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == KEY_QUIT):
                pygame.quit()
                raise SystemExit
            kind = came_from if came_from and nav_event(event, "Forward") else None
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                kind = next((k for k, r in rects.items() if r.collidepoint(event.pos)), kind)
            if kind == session_kind.PILOT:
                problem = pilot_place.blocked
                if not problem:
                    return pilot_place
            if kind == session_kind.STUDY:
                place, problem = find_study()
                if place:
                    return place
        draw(screen, problem, forward=came_from is not None)
        clock.tick(60)
