"""One way to lay out text so that it fits: used by every screen that can run out
of room. A screen first builds its usual layout and keeps it if `clear` says it
fits, so a screen that was right stays exactly as it was. Only when it doesn't
fit does text change, in this order (the researcher's decision, 2026-12-14): spacing, then line
breaks, then size -- never below the floors in config (SCREEN_FIT_*). If even
that is not enough the layout is returned anyway and tests/test_screen_fit.py
says which screen and size it is."""

import pygame


def ink(surface, rect):
    """Where the visible pixels of a drawn text are."""
    return surface.get_bounding_rect().move(rect.topleft)


def clear(items, size, circles=(), gap=2):
    """Whether every (surface, rect) is on screen, apart from the others by `gap`
    pixels and apart from every circle ((x, y), radius)."""
    inks = [ink(s, r) for s, r in items]
    screen = pygame.Rect(0, 0, *size)
    if not all(screen.contains(box) for box in inks):
        return False
    for i, a in enumerate(inks):
        if any(a.inflate(gap, gap).colliderect(b) for b in inks[i + 1:]):
            return False
        for (cx, cy), radius in circles:
            nx, ny = min(max(cx, a.left), a.right), min(max(cy, a.top), a.bottom)
            if (nx - cx) ** 2 + (ny - cy) ** 2 < (radius + gap) ** 2:
                return False
    return True


def wrap(text, width_of, max_width):
    """Lines that fit in max_width, cut at spaces; a word too long for one line is cut anywhere."""
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            longer = f"{line} {word}" if line else word
            if width_of(longer) <= max_width:
                line = longer
                continue
            if line:
                lines.append(line)
            while width_of(word) > max_width:
                n = next(i for i in range(len(word), 0, -1) if i == 1 or width_of(word[:i]) <= max_width)
                lines.append(word[:n])
                word = word[n:]
            line = word
        lines.append(line)
    return lines


def font_at(size):
    return pygame.font.SysFont(None, round(size))


def fit_block(lines, max_w, centre_y, max_h, gap, min_gap=2, scales=(1.0, 0.95, 0.9, 0.85, 0.8, 0.75), min_px=24):
    """Centred lines [(text, size, colour)] as one block, wrapped at max_w and
    centred on centre_y within max_h. Returns [(surface, rect)] with centres at
    x = 0 (the caller moves them to the middle of its screen: rect.centerx += w // 2).
    Spacing first (gap down to min_gap), then the line breaks wrapping gives,
    then the size (scales, never under min_px)."""
    best = None
    for scale in scales:
        pieces = []
        for text, size, colour in lines:
            font = font_at(max(min_px, size * scale) if scale < 1 else size)
            for part in wrap(text, lambda t: font.size(t)[0], max_w):
                pieces.append((font.render(part, True, colour), font.get_height()))
        for g in range(gap, min_gap - 1, -1):
            total = sum(h for _, h in pieces) + g * (len(pieces) - 1)
            best = (pieces, g, total)
            if total <= max_h:
                return _place(pieces, g, total, centre_y)
    return _place(*best, centre_y)


def _place(pieces, g, total, centre_y):
    y, out = centre_y - total // 2, []
    for surf, h in pieces:
        out.append((surf, surf.get_rect(center=(0, y + h // 2))))
        y += h + g
    return out


def stack_under_circle(sizes, nominal_ys, w, h, radius, clearance=4, bottom_edge=20, gap=12,
                       scales=(1.0, 0.95, 0.9, 0.85), min_gap=3, min_px=22, min_radius=160):
    """Where single lines of the given font sizes go under a circle centred on the
    screen: (scale, centre ys, circle radius to use). The usual places if they
    clear the circle; else the lines packed against the bottom: spacing, then
    size (floor min_px); the circle gives way only when nothing else is left,
    and never below min_radius."""
    def boxes(scale, g):
        heights = [font_at(max(min_px, s * scale) if scale < 1 else s).get_height() for s in sizes]
        top = h - bottom_edge - sum(heights) - g * (len(heights) - 1)
        ys, y = [], top
        for ht in heights:
            ys.append(y + ht // 2)
            y += ht + g
        return top, ys, heights

    usual = [font_at(s).get_height() for s in sizes]
    if nominal_ys[0] - usual[0] // 2 >= h // 2 + radius + clearance and nominal_ys[-1] + usual[-1] // 2 <= h - 1:
        return 1.0, list(nominal_ys), radius
    for scale in scales:
        for g in range(gap, min_gap - 1, -1):
            top, ys, _ = boxes(scale, g)
            if top >= h // 2 + radius + clearance + 2:
                return scale, ys, radius
    top, ys, _ = boxes(scales[-1], min_gap)
    return scales[-1], ys, max(min_radius, min(radius, top - clearance - 2 - h // 2))
