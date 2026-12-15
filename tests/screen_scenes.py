"""Every screen of the task, as something screen_frames.capture can draw: the
real functions, with the longest texts and the busiest states a session produces.

SCENES: [(name, run(screen, feed), capture options)]. The sizes are
screen_frames.SIZES; the smallest is the lowest the layouts are held to."""

import os
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import breathing  # noqa: E402
import calibration  # noqa: E402
import config  # noqa: E402
import demographics  # noqa: E402
import experiment  # noqa: E402
import flower_game  # noqa: E402
import kind_screen  # noqa: E402
import menu  # noqa: E402
import nback  # noqa: E402
import nback_protocol  # noqa: E402
import session_kind  # noqa: E402
import tap_calibration  # noqa: E402
import timings  # noqa: E402
from pause import PauseManager  # noqa: E402
from tests.screen_frames import key  # noqa: E402


class _Log:
    def __getattr__(self, name):
        return lambda *a, **k: None


def _pm(screen):
    return PauseManager(screen, None)


PILOT = session_kind.Place(session_kind.PILOT, "data")
STUDY = session_kind.Place(session_kind.STUDY, "/Volumes/Research Lab Shared Drive/fNIRS Experiment/Study sessions 2027/Computer 3")
LONG_PROBLEM = ("The study folder can't be used: /Volumes/Research Lab Shared Drive/fNIRS Experiment/"
                "Study sessions 2027 is not there. Plug in the disk and try again.")


SLOW_DT = 0.1   # long scenes are looked at every tenth of a second, not every sixtieth


def _frames_at(seconds, dt=SLOW_DT):
    return round(seconds / dt) + 1


def _manual(speed, presses=()):
    d = timings.DEFAULTS[speed]
    script = {0: list(presses)}
    held = {"normal": 0, "slow": 0}

    def run(screen, feed):
        feed.script = script
        calibration.calibrate(screen, _pm(screen), _Log(), speed)
    return run, d


def manual_scene(speed, extreme):
    presses = []
    if extreme:   # longest numbers: inhale and exhale far up, both holds at the top
        presses = [key(config.KEY_INHALE_UP)] * 120 + [key(config.KEY_EXHALE_UP)] * 120
        presses += [key(config.KEY_HOLD_IN_UP)] * 60 + [key(config.KEY_HOLD_OUT_UP)] * 60
        inhale = timings.DEFAULTS[speed].inhale_s + 12.0
        hold = timings.HOLD_MAX_S
    else:
        inhale, hold = timings.DEFAULTS[speed].inhale_s, timings.DEFAULTS[speed].hold_in_s
    run, _ = _manual(speed, presses)
    # full inhale = the circle at its largest, the worst case for the numbers behind it
    dt = 0.5 if extreme else SLOW_DT   # the long holds are ten seconds: half-second looks are enough
    return run, {"until": "Computed rate", "which": _frames_at(inhale + hold / 2, dt), "dt": dt}


def condition_scene(technique):
    def run(screen, feed):
        breathing.run_condition(screen, _pm(screen), _Log(), "normal", technique, 4, 6, 0.25, 0.25)
    return run, {"until": "Breathing", "which": _frames_at(4.1), "dt": SLOW_DT}


def tap_scene(stage, trials):
    script = {1: [key(config.KEY_TAP)]}
    call = 3
    for i in range(trials + 1):
        script[call] = [key(config.KEY_TAP)]
        if i < trials:
            script[call + 10 + (i % 4) * 3] = [key(config.KEY_TAP, down=False)]
        call += 26

    def run(screen, feed):
        feed.script = script
        tap_calibration.tap_calibrate(screen, _pm(screen), _Log(), "slow", trials)
    until = {"intro": "You will record", "recording": "Breath 1 of", "results": "Results"}[stage]
    return run, {"until": until, "dt": 0.05}


def start_scene(message, subtitle="Researcher: press SPACE to continue"):
    def run(screen, feed):
        experiment.wait_for_start(screen, message, subtitle)
    return run, {"until": message[:12]}


def instruction_scene(lines):
    def run(screen, feed):
        nback.show_instructions(screen, lines, poll=feed.get)
    return run, {"until": next(t for t in lines if t)[:10]}


def simple_scene(name):
    if name == "fixation":
        return (lambda s, f: nback.show_fixation(s, _pm(s), 15, poll=f.get)), {"until": "Rest"}
    if name == "letter":
        return (lambda s, f: nback.run_block(s, _pm(s), [("W", False)], test="pre", block_index=0,
                                             poll=f.get)), {"until": "W"}
    if name == "end":
        return (lambda s, f: experiment.show_end_screen(s, 5)), {"until": "Session complete"}
    if name == "pause":
        def run(screen, feed):
            pm = _pm(screen)
            pm.toggle()
            pm.handle_pause_loop()
        return run, {"until": "PAUSED"}
    if name == "flowers":
        def run(screen, feed):
            random.seed(3)
            flower_game.run_rest(screen, _pm(screen), _Log())
        return run, {"until": "Picked", "which": 120, "dt": SLOW_DT}
    raise KeyError(name)


def kind_scene(problem):
    return (lambda s, f: kind_screen.draw(s, problem, forward=True)), {"until": "Pilot or study"}


def setup_scene(place, title, dropdowns_of, keys, click_start):
    def run(screen, feed):
        dropdowns = dropdowns_of()
        if click_start:
            start, _ = menu.layout(dropdowns, *screen.get_size())
            raw = None
            clicks = []
            box = next(d.rect for d in dropdowns if d.key == "calibration_type")
            for _ in range(2):   # Tap -> Manual -> Saved timings: asks for a preset that isn't there
                clicks.append(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=box.center))
            clicks.append(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=start.center))
            feed.script = {0: clicks}
        menu.run_dropdown_screen(screen, title, dropdowns, keys,
                                 check=menu.setup_problem if click_start else (lambda c: None), place=place)
    return run, {"until": title}


def demographics_scene(index, error, describe):
    def run(screen, feed):
        form = demographics.Form()
        form.index = index
        if error:
            form.error = "Please enter your age as a whole number from 18 to 99."
        if describe:
            form.selected = len(form.options()) - 2
            form.text = "a very long description of my own words " * 3
        fonts = (pygame.font.SysFont(None, 52), pygame.font.SysFont(None, 38), pygame.font.SysFont(None, 28))
        demographics.draw(screen, form, demographics.layout(form, *screen.get_size()), fonts)
    return run, {"until": "Question"}


def _build():
    scenes = []

    def add(name, pair):
        scenes.append((name, pair[0], pair[1]))

    for t in ("normal", "ujjayi"):
        add(f"breathing {t}", condition_scene(t))
    for speed in ("normal", "slow"):
        for extreme in (False, True):
            add(f"manual calibration {speed}{' longest numbers' if extreme else ''}", manual_scene(speed, extreme))
    for trials in (5, 20):
        for stage in ("intro", "recording", "results"):
            if stage == "recording" and trials == 20:
                continue
            add(f"tap calibration {stage} {trials}", tap_scene(stage, trials))
    for name, sub in (
        ("Calibration - Normal Breathing", None),
        ("Calibration - Slow Breathing", None),
        ("Calibration complete. Ready to begin experiment.",
         'Timings saved as "Participant 14 slow and normal, 2027-01-12".   Researcher: press SPACE to begin'),
        ("Quick test: slow breathing, ujjayi", "Press SPACE to start"),
        ("Breathing calibration: find a comfortable, slowish breath", None),
        ("Voice cues unavailable", "Cue files missing from dev_only/voice_clips: breathe_in.wav, hold.wav, breathe_out.wav"
                                   "  --  SPACE: continue without voice   Esc: quit"),
    ):
        add(f"wait screen: {name}", start_scene(name, sub) if sub else start_scene(name))
    for n in (1, 2):
        rules = nback.instructions(n)
        add(f"n-back instructions {n} practice", instruction_scene(rules + ["", "First, a short practice."]))
        add(f"n-back instructions {n} part 1", instruction_scene([f"{n}-back test - part 1"] + rules))
    add("meditation instructions", instruction_scene(nback_protocol.MEDITATION_INSTRUCTIONS))
    add("questionnaire instructions", instruction_scene(nback_protocol.DEMOGRAPHICS_INSTRUCTIONS))
    for name in ("fixation", "letter", "end", "pause", "flowers"):
        add(name, simple_scene(name))
    add("pilot or study", kind_scene(None))
    add("pilot or study with a problem", kind_scene(LONG_PROBLEM + "\nClick Study session to check again."))
    for place in (PILOT, STUDY):
        add(f"setup {place.kind}", setup_scene(place, "Experiment Setup",
                                               lambda: menu.build_dropdowns(["Pilot 4 slow"]), menu.CHOICE_KEYS, False))
        add(f"setup {place.kind} with a problem", setup_scene(
            place, "Experiment Setup", lambda: menu.build_dropdowns([]), menu.CHOICE_KEYS, True))
        add(f"n-back setup {place.kind}", setup_scene(place, "n-back + Meditation Setup",
                                                      nback_protocol.build_dropdowns, nback_protocol.CHOICE_KEYS, False))
    for i in range(len(config.DEMOGRAPHIC_QUESTIONS)):
        add(f"questionnaire {i + 1}", demographics_scene(i, False, False))
    add("questionnaire 1 with an error", demographics_scene(0, True, False))
    add("questionnaire 2 own words", demographics_scene(1, False, True))
    return scenes


SCENES = _build()
