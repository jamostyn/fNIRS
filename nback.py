"""The n-back working-memory task: sequences and the timed trial loop.

Letters appear one at a time. On every trial the participant presses MATCH if
the letter equals the one shown n trials earlier, NO MATCH otherwise.
Responding on every trial (not just on matches) gives an accuracy and a
reaction time per trial, which is what makes a 6-minute test usable.

Sequences are built so the target count per block is exact: target positions
are chosen first, and every non-target is forced to differ from the letter
n back, so there are no accidental targets. A seed makes a session's
sequences reproducible; it is logged.

The trial loop reads input through a `poll` function (pygame.event.get by
default) so tests can feed it keypresses.
"""

import random
import time

import pygame

from config import (
    BG_COLOR, TEXT_COLOR, KEY_PAUSE, KEY_QUIT, KEY_START,
    KEY_NBACK_MATCH, KEY_NBACK_NONMATCH,
    NBACK_DEFAULT_N, NBACK_BLOCKS, NBACK_TRIALS_PER_BLOCK, NBACK_TARGETS_PER_BLOCK, NBACK_MAX_TARGET_RUN,
    NBACK_STIMULUS_S, NBACK_TRIAL_S, NBACK_REST_S, NBACK_LETTERS,
    NBACK_LOOP_HZ, NBACK_FONT_SIZE, NBACK_FEEDBACK_S,
)
import screen_fit
from pause import scene_elapsed
from nback_scoring import (  # noqa: F401  (re-exported: nback.summarize etc.)
    MATCH, NONMATCH, dprime, format_summary, is_correct, summarize,
)

RESPONSE_KEYS = {KEY_NBACK_MATCH: MATCH, KEY_NBACK_NONMATCH: NONMATCH}
TABLE_SUFFIX = "nback"
TABLE_COLUMNS = ["test", "block", "trial", "n", "letter", "is_target",
                 "response", "correct", "rt_ms", "paused"]
CORRECT_COLOR = (120, 220, 140)
WRONG_COLOR = (255, 120, 120)


def instructions(n=NBACK_DEFAULT_N):
    before = "just before it" if n == 1 else f"{n} letters before"
    return [
        "You will see letters one at a time.",
        f"Press  J  if the letter is the SAME as the one {before}.",
        "Press  F  if it is DIFFERENT.",
        "Answer every letter, as quickly and accurately as you can.",
    ]


# --- Sequences ---------------------------------------------------------------

def longest_run(positions):
    """Longest stretch of consecutive integers in `positions`."""
    best = run = 0
    previous = None
    for p in sorted(positions):
        run = run + 1 if previous is not None and p == previous + 1 else 1
        best, previous = max(best, run), p
    return best


def make_block(rng, n=NBACK_DEFAULT_N, trials=NBACK_TRIALS_PER_BLOCK,
               targets=NBACK_TARGETS_PER_BLOCK, letters=NBACK_LETTERS,
               max_run=NBACK_MAX_TARGET_RUN):
    """One block: a list of (letter, is_target) with exactly `targets` targets,
    never more than `max_run` of them in a row."""
    if not 0 <= targets <= trials - n:
        raise ValueError(f"{targets} targets cannot fit in {trials} trials of {n}-back")
    for _ in range(10_000):  # redraw positions until the run limit holds
        target_at = set(rng.sample(range(n, trials), targets))
        if longest_run(target_at) <= max_run:
            break
    else:
        raise ValueError(f"cannot place {targets} targets in {trials} trials with runs <= {max_run}")
    seq = []
    for i in range(trials):
        if i in target_at:
            letter = seq[i - n][0]
        else:
            avoid = seq[i - n][0] if i >= n else None
            letter = rng.choice([c for c in letters if c != avoid])
        seq.append((letter, i in target_at))
    return seq


def make_test(seed, blocks=NBACK_BLOCKS, **block_kwargs):
    """All blocks of one test. Each block starts afresh: the first n trials of
    a block can never be targets, since nothing n back exists in that block."""
    rng = random.Random(seed)
    return [make_block(rng, **block_kwargs) for _ in range(blocks)]


# --- Running -----------------------------------------------------------------

def _quit():
    pygame.quit()
    raise SystemExit


def run_block(screen, pause_mgr, block, *, test, block_index, n=NBACK_DEFAULT_N, table=None,
              poll=pygame.event.get, feedback=False,
              trial_s=NBACK_TRIAL_S, stimulus_s=NBACK_STIMULUS_S):
    """Present one block. Returns a record per trial (also written to `table`).

    The first MATCH/NO MATCH key in a trial counts; later presses are ignored.
    Reaction time runs from letter onset. A trial interrupted by a pause is
    marked paused and excluded from scoring.
    """
    font = pygame.font.SysFont(None, NBACK_FONT_SIZE)
    clock = pygame.time.Clock()
    w, h = screen.get_size()
    records = []
    for index, (letter, is_target) in enumerate(block):
        start, offset = time.monotonic(), pause_mgr.paused_total
        response = rt_ms = None
        paused = False
        while True:
            for event in poll():
                if event.type == pygame.QUIT:
                    _quit()
                if event.type != pygame.KEYDOWN:
                    continue
                if event.key == KEY_QUIT:
                    _quit()
                if event.key == KEY_PAUSE:
                    pause_mgr.toggle(context=f"nback_{test}")
                    pause_mgr.handle_pause_loop(context=f"nback_{test}")
                    paused = True
                elif response is None and event.key in RESPONSE_KEYS:
                    response = RESPONSE_KEYS[event.key]
                    rt_ms = 1000.0 * scene_elapsed(start, offset, pause_mgr)
            t = scene_elapsed(start, offset, pause_mgr)
            if t >= trial_s:
                break
            color = TEXT_COLOR
            if feedback and response is not None and rt_ms / 1000.0 + NBACK_FEEDBACK_S > t:
                color = CORRECT_COLOR if is_correct(is_target, response) else WRONG_COLOR
            screen.fill(BG_COLOR)
            text = letter if t < stimulus_s else "+"
            surf = font.render(text, True, color)
            screen.blit(surf, surf.get_rect(center=(w // 2, h // 2)))
            pygame.display.flip()
            clock.tick(NBACK_LOOP_HZ)

        record = {"test": test, "block": block_index, "trial": index, "n": n,
                  "letter": letter, "is_target": is_target, "response": response,
                  "correct": is_correct(is_target, response),
                  "rt_ms": round(rt_ms, 1) if rt_ms is not None else None, "paused": paused}
        if table is not None:
            table.write(**{k: ("" if v is None else v) for k, v in record.items()})
        records.append(record)
    return records


def show_fixation(screen, pause_mgr, seconds, poll=pygame.event.get, label="Rest"):
    """A fixation cross for `seconds` (pause-aware) between blocks."""
    big = pygame.font.SysFont(None, NBACK_FONT_SIZE // 2)
    small = pygame.font.SysFont(None, 36)
    clock = pygame.time.Clock()
    w, h = screen.get_size()
    start, offset = time.monotonic(), pause_mgr.paused_total
    while scene_elapsed(start, offset, pause_mgr) < seconds:
        for event in poll():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == KEY_QUIT):
                _quit()
            if event.type == pygame.KEYDOWN and event.key == KEY_PAUSE:
                pause_mgr.toggle(context="nback_rest")
                pause_mgr.handle_pause_loop(context="nback_rest")
        screen.fill(BG_COLOR)
        cross = big.render("+", True, TEXT_COLOR)
        screen.blit(cross, cross.get_rect(center=(w // 2, h // 2)))
        note = small.render(label, True, TEXT_COLOR)
        screen.blit(note, note.get_rect(center=(w // 2, h // 2 + 90)))
        pygame.display.flip()
        clock.tick(60)


def run_test(screen, pause_mgr, logger, table, test, seed, *, n=NBACK_DEFAULT_N,
             poll=pygame.event.get, blocks=NBACK_BLOCKS, trials=NBACK_TRIALS_PER_BLOCK, targets=NBACK_TARGETS_PER_BLOCK,
             trial_s=NBACK_TRIAL_S, stimulus_s=NBACK_STIMULUS_S, rest_s=NBACK_REST_S):
    """A full test: every block, fixation rests between them, scored and logged.

    The keyword sizes and timings default to the protocol's config values; only
    tests pass others, to run in milliseconds.
    """
    sequence = make_test(seed, blocks=blocks, n=n, trials=trials, targets=targets)
    logger.log_main("nback_test_start", condition=f"nback_{test}",
                    value=f"seed={seed},blocks={blocks},n={n}")
    records = []
    for i, block in enumerate(sequence):
        logger.log_main("nback_block_start", condition=f"nback_{test}", value=f"block={i}")
        records += run_block(screen, pause_mgr, block, test=test, block_index=i, n=n, table=table,
                             poll=poll, trial_s=trial_s, stimulus_s=stimulus_s)
        logger.log_main("nback_block_end", condition=f"nback_{test}", value=f"block={i}")
        if rest_s > 0 and i < len(sequence) - 1:
            show_fixation(screen, pause_mgr, rest_s, poll=poll)
    summary = summarize(records)
    logger.log_main("nback_summary", condition=f"nback_{test}", value=format_summary(test, summary))
    logger.log_main("nback_test_end", condition=f"nback_{test}")
    return summary


def show_instructions(screen, lines, footer="Researcher: press SPACE to begin",
                      poll=pygame.event.get):
    """Several lines of instructions until the researcher presses SPACE."""
    font = pygame.font.SysFont(None, 44)
    hint = pygame.font.SysFont(None, 30)
    clock = pygame.time.Clock()
    w, h = screen.get_size()
    top = h // 2 - 40 * len(lines)
    surfs = [font.render(line, True, TEXT_COLOR) for line in lines]
    sub = hint.render(footer, True, TEXT_COLOR)
    placed = [(s, s.get_rect(center=(w // 2, top + i * 64))) for i, s in enumerate(surfs)]
    placed.append((sub, sub.get_rect(center=(w // 2, h - 80))))
    if not screen_fit.clear(placed, (w, h)):   # long lines, small screen: wrapped, closer together, smaller
        height = h - 80 - 30 - 20   # above the footer
        placed = [(s, r.move(w // 2, 0)) for s, r in screen_fit.fit_block(
            [(line, 44, TEXT_COLOR) for line in lines], w - 80, height // 2 + 20, height, 33)]
        placed.append((sub, sub.get_rect(center=(w // 2, h - 80))))
    while True:
        for event in poll():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == KEY_QUIT):
                _quit()
            if event.type == pygame.KEYDOWN and event.key == KEY_START:
                return
        screen.fill(BG_COLOR)
        for surf, rect in placed:
            screen.blit(surf, rect)
        pygame.display.flip()
        clock.tick(60)
