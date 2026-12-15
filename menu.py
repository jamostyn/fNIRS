"""Researcher setup screen: eight click-to-cycle dropdowns and a Start button.

Each dropdown carries its own key, so choices are collected by name rather than
by screen position -- adding or moving a dropdown cannot shift a selection onto
the wrong setting. A dropdown that does not apply to the current choices (Slow
first when only one speed runs, Trial count outside tap calibration, the preset
outside saved timings) is drawn greyed out, ignores clicks, and is recorded as
None so the session header never claims a setting that was not used.
"""

import functools

import pygame

import dev_mode
import kind_screen
import presets
import screen_fit
from config import (
    BG_COLOR,
    TEXT_COLOR,
    KEY_QUIT,
    CALIBRATION_TYPE_OPTIONS,
    TRIAL_COUNT_OPTIONS,
    DEFAULT_TRIAL_COUNT_INDEX,
    SPEED_OPTIONS,
    VOICE_OPTIONS,
)
from counterbalance import build_order, speeds_in

CHOICE_KEYS = [
    "rest_first", "speeds", "slow_first", "ujjayi_first",
    "calibration_type", "trial_count", "timing_preset", "voice_cues",
]
NO_PRESETS = ("(none saved)", None)
DISPLAY_CHARS = 22   # longest dropdown text that fits the box beside its arrow
ERROR_COLOR = (255, 140, 140)
DIM_COLOR = kind_screen.DIM_COLOR
TITLE_ROOM = 100   # the title is centred 70 px above the grid and 44 px high


class Dropdown:
    def __init__(self, key, label, options, default_index=0, enabled_when=None, rect=None):
        self.key = key
        self.label = label
        self.options = options  # list of (display_text, value)
        self.index = default_index
        self.enabled_when = enabled_when or (lambda choices: True)
        self.rect = rect

    @property
    def value(self):
        return self.options[self.index][1]

    @property
    def display(self):
        text = self.options[self.index][0]
        return text if len(text) <= DISPLAY_CHARS else text[:DISPLAY_CHARS - 1] + "…"

    def cycle(self):
        self.index = (self.index + 1) % len(self.options)

    def contains(self, pos):
        return self.rect.collidepoint(pos)


def build_dropdowns(preset_names):
    """The eight dropdowns, in screen order: left column then right column."""
    preset_options = [(n, n) for n in preset_names] or [NO_PRESETS]
    return [
        Dropdown("rest_first", "Rest first", [("No", False), ("Yes", True)]),
        Dropdown("speeds", "Speeds", SPEED_OPTIONS),
        Dropdown("slow_first", "Slow first", [("No (Normal first)", False), ("Yes", True)],
                 enabled_when=lambda c: c["speeds"] == "both"),
        Dropdown("ujjayi_first", "Ujjayi first", [("No (Regular first)", False), ("Yes", True)]),
        Dropdown("calibration_type", "Calibration", CALIBRATION_TYPE_OPTIONS),
        Dropdown("trial_count", "Trial count (tap)", [(str(n), n) for n in TRIAL_COUNT_OPTIONS],
                 default_index=DEFAULT_TRIAL_COUNT_INDEX,
                 enabled_when=lambda c: c["calibration_type"] == "tap"),
        Dropdown("timing_preset", "Saved timings", preset_options,
                 enabled_when=lambda c: c["calibration_type"] == "saved"),
        *voice_dropdowns(),
    ]


VOICE_KEY = "voice_cues"


def voice_dropdowns(**options):
    """The voice-cues dropdown in dev mode; none in released mode (spoken cues are a dev feature:
    released sessions run with the text on screen only)."""
    return [Dropdown(VOICE_KEY, "Voice cues", VOICE_OPTIONS, **options)] if dev_mode.IS_DEV else []


def raw_values(dropdowns):
    return {d.key: d.value for d in dropdowns}


def collect_choices(dropdowns, keys=CHOICE_KEYS):
    """The settings the session runs from, keyed by setting name.

    Settings that do not apply are None. Raises if a setting is missing or
    unexpected, so a dropdown added without updating `keys` fails loudly.
    """
    raw = raw_values(dropdowns)
    wanted = [k for k in keys if k != VOICE_KEY or dev_mode.IS_DEV]
    if sorted(raw) != sorted(wanted):
        raise ValueError(f"menu settings {sorted(raw)} do not match {sorted(wanted)}")
    choices = {d.key: (d.value if d.enabled_when(raw) else None) for d in dropdowns}
    if VOICE_KEY in keys and not dev_mode.IS_DEV:
        choices[VOICE_KEY] = False   # released mode: no spoken cues
    return choices


def setup_problem(choices, load_preset=presets.load):
    """Why Start cannot proceed with these choices, or None if it can."""
    if choices["calibration_type"] != "saved":
        return None
    name = choices["timing_preset"]
    if name is None:
        return "No saved timings yet. Calibrate once with Tap or Manual first."
    try:
        saved = load_preset(name)
    except presets.PresetError as err:
        return str(err)
    order = build_order(bool(choices["rest_first"]), bool(choices["slow_first"]),
                        bool(choices["ujjayi_first"]), choices["speeds"])
    missing = [s for s in speeds_in(order) if s not in saved]
    if missing:
        return f'"{name}" has no {" or ".join(missing)} timings. Pick another preset or calibrate.'
    return None


def layout(dropdowns, w, h):
    """Place the dropdowns in two columns of four. Returns (Start button rect, grid top).
    On a screen narrower than the two columns they shrink to fit; on a short one
    the grid starts lower, so the title stays clear of the pilot/study band."""
    label_w, gap, box_w, box_h, col_gap, row_gap = 240, 16, 320, 52, 60, 22
    scale = min(1.0, (w - 2 * kind_screen.MARGIN) / (2 * (label_w + gap + box_w) + col_gap))
    label_w, box_w, col_gap = int(label_w * scale), int(box_w * scale), int(col_gap * scale)
    block_w = label_w + gap + box_w
    x0 = (w - (2 * block_w + col_gap)) // 2
    rows = (len(dropdowns) + 1) // 2
    grid_h = rows * box_h + (rows - 1) * row_gap
    top = max(h // 2 - grid_h // 2 - 40, kind_screen.BAND_H + TITLE_ROOM)
    for i, d in enumerate(dropdowns):
        d.label_room = label_w
        col, row = divmod(i, rows)
        box_x = x0 + col * (block_w + col_gap) + label_w + gap
        d.rect = pygame.Rect(box_x, top + row * (box_h + row_gap), box_w, box_h)
    return pygame.Rect(w // 2 - 120, top + grid_h + 70, 240, 64), top


def _label_pieces(font, text, color, d):
    """[(picture, rect)] for a dropdown's label, right-aligned beside its box:
    as before if it fits its column; else on two lines, then smaller."""
    right, room = d.rect.left - 16, d.label_room
    surf = font.render(text, True, color)
    if surf.get_width() <= room:
        return [(surf, surf.get_rect(midright=(right, d.rect.centery)))]
    for size in (34, 32, 30, 28, 26, 24, 22):
        small = screen_fit.font_at(size)
        parts = screen_fit.wrap(text, lambda t: small.size(t)[0], room)
        if len(parts) * small.get_height() <= d.rect.height and max(small.size(p)[0] for p in parts) <= room:
            break
    top = d.rect.centery - len(parts) * small.get_height() // 2
    return [(s, s.get_rect(midright=(right, top + (i + 0.5) * small.get_height())))
            for i, s in enumerate(small.render(p, True, color) for p in parts)]


def run_menu(screen, place):
    """The breathing study's setup screen, until Start is clicked with valid
    choices; None when the researcher went back. The saved timings offered are
    those of the chosen kind only, so a study is never paced from a pilot's."""
    load = functools.partial(presets.load, folder=place.preset_dir)
    return run_dropdown_screen(screen, "Experiment Setup",
                               build_dropdowns(presets.list_names(place.preset_dir)), CHOICE_KEYS,
                               functools.partial(setup_problem, load_preset=load), place=place)


def run_dropdown_screen(screen, title, dropdowns, keys, check=lambda choices: None, *, place):
    """Show dropdowns and a Start button; return collected choices once Start is
    clicked and check(choices) finds no problem (its message is shown instead), or
    None for Back. place (pilot or study) is shown in the band on top.
    Shared by every protocol's setup screen."""
    w, h = screen.get_size()
    font_label = pygame.font.SysFont(None, 34)
    font_button = pygame.font.SysFont(None, 30)
    font_header = pygame.font.SysFont(None, 64)
    font_hint = pygame.font.SysFont(None, 26)

    start_button, top = layout(dropdowns, w, h)
    problem = None

    clock = pygame.time.Clock()
    while True:
        raw = raw_values(dropdowns)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                raise SystemExit
            if event.type == pygame.KEYDOWN and event.key == KEY_QUIT:
                pygame.quit()
                raise SystemExit
            if kind_screen.nav_event(event, "Back"):
                return None
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for d in dropdowns:
                    if d.contains(event.pos) and d.enabled_when(raw):
                        d.cycle()
                        problem = None
                if start_button.collidepoint(event.pos):
                    choices = collect_choices(dropdowns, keys)
                    problem = check(choices)
                    if problem is None:
                        return choices

        screen.fill(BG_COLOR)
        kind_screen.draw_band(screen, place)
        kind_screen.draw_nav(screen, "Back")
        header = font_header.render(title, True, TEXT_COLOR)
        screen.blit(header, header.get_rect(center=(w // 2, top - 70)))

        for d in dropdowns:
            enabled = d.enabled_when(raw)
            color = TEXT_COLOR if enabled else DIM_COLOR
            for label_surf, label_rect in _label_pieces(font_label, d.label + ":", color, d):
                screen.blit(label_surf, label_rect)
            pygame.draw.rect(screen, (60, 70, 90) if enabled else (40, 42, 52), d.rect, border_radius=8)
            pygame.draw.rect(screen, color, d.rect, 2, border_radius=8)
            txt = font_button.render(d.display if enabled else "n/a", True, color)
            screen.blit(txt, txt.get_rect(center=(d.rect.centerx - 10, d.rect.centery)))
            cx, cy = d.rect.right - 22, d.rect.centery
            pygame.draw.polygon(screen, color, [(cx - 8, cy - 4), (cx + 8, cy - 4), (cx, cy + 6)])

        pygame.draw.rect(screen, (60, 120, 80), start_button, border_radius=8)
        pygame.draw.rect(screen, TEXT_COLOR, start_button, 2, border_radius=8)
        start_txt = font_button.render("Start", True, TEXT_COLOR)
        screen.blit(start_txt, start_txt.get_rect(center=start_button.center))
        if problem:
            msg = font_hint.render(problem, True, ERROR_COLOR)
            screen.blit(msg, msg.get_rect(center=(w // 2, start_button.top - 22)))

        hint = font_hint.render(
            "Click a dropdown to cycle its value. Greyed-out settings do not apply. "
            "Click Start to continue. Esc to quit.", True, TEXT_COLOR)
        screen.blit(hint, hint.get_rect(center=(w // 2, h - 40)))

        pygame.display.flip()
        clock.tick(60)
