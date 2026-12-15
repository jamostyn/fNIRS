"""Demographics questionnaire: the participant answers on screen, one question
at a time, at the end of the n-back + meditation protocol.

The questions and their options live in config.DEMOGRAPHIC_QUESTIONS, so they
are recorded in every session's header. Every question can be declined.
Answers are written once, when the last question is answered, to
<id>_demographics.csv (one row per question), kept apart from the task data so
it can be stored separately.

Input: click an option, press its number, or move with the Up/Down arrows;
type into the answer box; Enter or Next moves on, Back returns. The form logic (Form) is separate from drawing
so tests can drive it with synthetic events through `poll`.
"""

import pygame

from config import (
    BG_COLOR, DEMOGRAPHIC_QUESTIONS, DEMOGRAPHICS_DECLINE, KEY_QUIT, TEXT_COLOR,
)

TABLE_SUFFIX = "demographics"
TABLE_COLUMNS = ["question", "answer"]
DESCRIBED_SUFFIX = "_self_described"
NUMBER_KEYS = {getattr(pygame, f"K_{i}"): i - 1 for i in range(1, 10)}
SELECTED_COLOR = (60, 120, 80)
BOX_COLOR = (60, 70, 90)
ERROR_COLOR = (255, 140, 140)


def _quit():
    pygame.quit()
    raise SystemExit


class Form:
    """Which question is showing, what is selected or typed, and the answers so far."""

    def __init__(self, questions=DEMOGRAPHIC_QUESTIONS):
        self.questions = list(questions)
        self.index = 0
        self.answers = {}          # key -> answer (and <key>_self_described)
        self.selected = None       # index into options(), or None
        self.text = ""
        self.error = None

    @property
    def question(self):
        return self.questions[self.index]

    @property
    def done(self):
        return self.index >= len(self.questions)

    def options(self):
        """Clickable options: a choice's own options, then decline. Number and
        text questions have only the decline option beside their answer box."""
        return list(self.question.get("options", [])) + [DEMOGRAPHICS_DECLINE]

    def selected_option(self):
        return None if self.selected is None else self.options()[self.selected]

    def wants_text(self):
        """Whether the answer box is showing (and typing goes into it)."""
        q = self.question
        if q["kind"] == "choice":
            return self.selected_option() is not None and self.selected_option() == q.get("describe")
        return True

    def select(self, i):
        if 0 <= i < len(self.options()):
            self.selected, self.error = i, None
            if self.question["kind"] != "choice":
                self.text = ""     # declining clears a half-typed answer

    def move(self, step):
        """Arrow keys: step through the options (the box's typed text is kept)."""
        n = len(self.options())
        choice = self.question["kind"] == "choice"
        if self.selected is None:
            if choice:
                self.select(0 if step > 0 else n - 1)
            elif step > 0:
                self.select(0)          # from the answer box down to the decline option
        elif not choice and step < 0:
            self.selected = None        # back up into the answer box
        else:
            self.selected, self.error = min(max(self.selected + step, 0), n - 1), None

    def type(self, chars):
        if not self.wants_text():
            return
        q = self.question
        if q["kind"] == "number":
            chars = "".join(c for c in chars if c.isdigit())
        if q["kind"] != "choice" and chars:
            self.selected = None  # typing an answer takes back "prefer not to say"
        if chars:
            self.text = (self.text + chars)[:q.get("max_chars", 60)]
            self.error = None

    def backspace(self):
        if self.wants_text():
            self.text = self.text[:-1]

    def submit(self):
        """Store the current answer and move on; False (with self.error) if it is incomplete."""
        q, key = self.question, self.question["key"]
        option, text = self.selected_option(), self.text.strip()
        extra = None
        if option == DEMOGRAPHICS_DECLINE:
            answer = DEMOGRAPHICS_DECLINE
        elif q["kind"] == "choice":
            if option is None:
                self.error = "Please choose an option."
                return False
            answer = option
            if option == q.get("describe"):
                if not text:
                    self.error = "Please type your answer, or choose another option."
                    return False
                extra = text
        elif q["kind"] == "number":
            if not text:
                self.error = f"Please type a number, or choose \"{DEMOGRAPHICS_DECLINE}\"."
                return False
            value = int(text)
            if not q["min"] <= value <= q["max"]:
                self.error = f"Please type a number from {q['min']} to {q['max']}."
                return False
            answer = str(value)
        else:
            if not text:
                self.error = f"Please type your answer, or choose \"{DEMOGRAPHICS_DECLINE}\"."
                return False
            answer = text
        self.answers[key] = answer
        self.answers.pop(key + DESCRIBED_SUFFIX, None)
        if extra is not None:
            self.answers[key + DESCRIBED_SUFFIX] = extra
        self.index += 1
        self._restore()
        return True

    def back(self):
        if self.index > 0:
            self.index -= 1
            self._restore()

    def _restore(self):
        """Show the current question as it was last answered (so Back can fix one)."""
        self.selected, self.text, self.error = None, "", None
        if self.done:
            return
        key = self.question["key"]
        answer = self.answers.get(key)
        if answer is None:
            return
        if answer in self.options():
            self.selected = self.options().index(answer)
            self.text = self.answers.get(key + DESCRIBED_SUFFIX, "")
        else:
            self.text = answer

    def rows(self):
        """(question, answer) in question order, self-descriptions after their question."""
        out = []
        for q in self.questions:
            key = q["key"]
            out.append((key, self.answers[key]))
            if key + DESCRIBED_SUFFIX in self.answers:
                out.append((key + DESCRIBED_SUFFIX, self.answers[key + DESCRIBED_SUFFIX]))
        return out


BOX_W, BOX_H, GAP = 560, 54, 14      # the normal look, on any screen tall enough
TOP = 190                            # below the prompt
ERROR_ROOM = 40                      # the error line sits above the buttons
MIN_BOX_H, MIN_GAP = 36, 6           # smallest the boxes and gaps shrink to
TIGHT_TOP = 165                      # on very short screens the form starts higher


def _content_height(n_options, box_h, gap):
    """Height from the first box to the last: the options and the answer box
    (above them for number/text questions, below for "describe")."""
    return (n_options + 1) * box_h + (n_options + 1) * gap


def layout(form, w, h):
    """Rects for the current question: (option rects, answer box or None, back, next).

    The normal sizes are kept wherever everything fits above the buttons;
    on a shorter screen the boxes and gaps shrink to fit, so nothing overlaps
    the Back/Next buttons or the error line.
    """
    choice = form.question["kind"] == "choice"
    n = len(form.options())
    back = pygame.Rect(w // 2 - 260, h - 130, 200, 60)
    nxt = pygame.Rect(w // 2 + 60, h - 130, 200, 60)
    limit = nxt.top - ERROR_ROOM
    box_h, gap, y = BOX_H, GAP, TOP
    if y + _content_height(n, box_h, gap) > limit:
        for top in (TOP, TIGHT_TOP):
            y = top
            avail = limit - y
            scale = min(1.0, avail / _content_height(n, BOX_H, GAP))
            box_h, gap = max(MIN_BOX_H, int(BOX_H * scale)), max(MIN_GAP, int(GAP * scale))
            while box_h > MIN_BOX_H and _content_height(n, box_h, gap) > avail:
                box_h -= 1
            if _content_height(n, box_h, gap) <= avail:
                break
    x = w // 2 - BOX_W // 2
    answer_box = None
    if not choice:
        answer_box = pygame.Rect(x, y, BOX_W, box_h)
        y += box_h + 2 * gap
    options = []
    for _ in range(n):
        options.append(pygame.Rect(x, y, BOX_W, box_h))
        y += box_h + gap
    if choice:
        answer_box = pygame.Rect(x, y + gap, BOX_W, box_h)   # shown only for "describe"
    return options, answer_box, back, nxt


def handle(form, event, rects):
    """Apply one pygame event to the form. Returns True when the form is finished."""
    options, _, back, nxt = rects
    if event.type == pygame.QUIT:
        _quit()
    if event.type == pygame.KEYDOWN:
        if event.key == KEY_QUIT:
            _quit()
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            form.submit()
        elif event.key == pygame.K_BACKSPACE:
            form.backspace()
        elif event.key in (pygame.K_UP, pygame.K_DOWN):
            form.move(1 if event.key == pygame.K_DOWN else -1)
        elif event.key in NUMBER_KEYS and form.question["kind"] == "choice" and not form.wants_text():
            form.select(NUMBER_KEYS[event.key])
    elif event.type == pygame.TEXTINPUT:
        # Typed characters arrive here (not in KEYDOWN) so accents and shifted
        # characters come through as typed. Digits on a choice question pick an
        # option via KEYDOWN instead, unless its answer box is open.
        if form.wants_text():
            form.type(event.text)
    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        for i, rect in enumerate(options):
            if rect.collidepoint(event.pos):
                form.select(i)
        if back.collidepoint(event.pos):
            form.back()
        elif nxt.collidepoint(event.pos):
            form.submit()
    return form.done


def visible_tail(text, width_of, max_width):
    """The end of `text` that fits in `max_width` pixels (the whole text if it
    fits), so what the participant is typing is always in view."""
    while text and width_of(text) > max_width:
        text = text[1:]
    return text


def draw(screen, form, rects, fonts):
    options, answer_box, back, nxt = rects
    w, h = screen.get_size()
    big, mid, small = fonts
    screen.fill(BG_COLOR)
    progress = small.render(f"Question {form.index + 1} of {len(form.questions)}", True, TEXT_COLOR)
    screen.blit(progress, progress.get_rect(center=(w // 2, 50)))
    prompt = big.render(form.question["prompt"], True, TEXT_COLOR)
    screen.blit(prompt, prompt.get_rect(center=(w // 2, 130)))

    for i, (text, rect) in enumerate(zip(form.options(), options)):
        chosen = i == form.selected
        pygame.draw.rect(screen, SELECTED_COLOR if chosen else BOX_COLOR, rect, border_radius=8)
        pygame.draw.rect(screen, TEXT_COLOR, rect, 3 if chosen else 1, border_radius=8)
        label = f"{i + 1}.  {text}" if form.question["kind"] == "choice" else text
        surf = mid.render(label, True, TEXT_COLOR)
        screen.blit(surf, surf.get_rect(midleft=(rect.left + 20, rect.centery)))

    if form.wants_text():
        pygame.draw.rect(screen, (30, 32, 44), answer_box, border_radius=8)
        pygame.draw.rect(screen, TEXT_COLOR, answer_box, 2, border_radius=8)
        caret = "|" if (pygame.time.get_ticks() // 500) % 2 == 0 else ""
        shown = visible_tail(form.text + caret, lambda t: mid.size(t)[0], answer_box.width - 32)
        surf = mid.render(shown, True, TEXT_COLOR)
        screen.blit(surf, surf.get_rect(midleft=(answer_box.left + 16, answer_box.centery)))

    if form.error:
        surf = small.render(form.error, True, ERROR_COLOR)
        screen.blit(surf, surf.get_rect(center=(w // 2, nxt.top - 30)))
    for rect, text, shown in ((back, "Back", form.index > 0), (nxt, "Next", True)):
        if shown:
            pygame.draw.rect(screen, BOX_COLOR, rect, border_radius=8)
            pygame.draw.rect(screen, TEXT_COLOR, rect, 2, border_radius=8)
            surf = mid.render(text, True, TEXT_COLOR)
            screen.blit(surf, surf.get_rect(center=rect.center))
    hint = small.render("Click an answer, press its number, or use the arrow keys. "
                        "Type in the box. Enter: next.", True, TEXT_COLOR)
    screen.blit(hint, hint.get_rect(center=(w // 2, h - 35)))
    pygame.display.flip()


def run_questionnaire(screen, logger, *, poll=pygame.event.get, questions=DEMOGRAPHIC_QUESTIONS):
    """Ask every question; write the answers; return them as {question: answer}."""
    form = Form(questions)
    fonts = (pygame.font.SysFont(None, 52), pygame.font.SysFont(None, 38),
             pygame.font.SysFont(None, 28))
    clock = pygame.time.Clock()
    logger.log_main("demographics_start", condition="demographics")
    pygame.key.start_text_input()
    try:
        while not form.done:
            rects = layout(form, *screen.get_size())
            for event in poll():
                if handle(form, event, rects):
                    break
                rects = layout(form, *screen.get_size())  # the question may have changed
            if not form.done:
                draw(screen, form, rects, fonts)
                clock.tick(60)
    finally:
        if pygame.display.get_init():  # not after Esc, which has shut pygame down
            pygame.key.stop_text_input()
    table = logger.open_table(TABLE_SUFFIX, TABLE_COLUMNS)
    for question, answer in form.rows():
        table.write(question=question, answer=answer)
    logger.log_main("demographics_end", condition="demographics",
                    value=f"questions={len(form.questions)}")
    return dict(form.rows())
