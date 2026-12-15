"""Contracts for the end-of-session demographics questionnaire.

Answers are the only record of who took part; a lost, shifted or silently
blank answer cannot be recovered after the participant leaves. The form is
driven with synthetic pygame events through `poll`, as the 2-back loop is.
"""

import csv
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import config  # noqa: E402
import demographics  # noqa: E402
from demographics import Form  # noqa: E402
from logger import Logger  # noqa: E402

DECLINE = config.DEMOGRAPHICS_DECLINE
QUESTIONS = [
    {"key": "age", "prompt": "Age?", "kind": "number", "min": 18, "max": 99},
    {"key": "gender", "prompt": "Gender?", "kind": "choice",
     "options": ["Woman", "Man", "Self-describe"], "describe": "Self-describe"},
    {"key": "major", "prompt": "Major?", "kind": "text", "max_chars": 10},
]


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="")


def text(t):
    return pygame.event.Event(pygame.TEXTINPUT, text=t)


ENTER = key(pygame.K_RETURN)


def click(rect):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center)


def drive(form, events, size=(1280, 900)):
    for e in events:
        demographics.handle(form, e, demographics.layout(form, *size))
    return form


class TestAnswers(unittest.TestCase):
    def test_typed_and_chosen_answers_are_recorded_against_their_questions(self):
        """Catches an answer landing on the wrong question (an off-by-one in the
        question index would shift every answer down a row)."""
        form = drive(Form(QUESTIONS), [text("2"), text("4"), ENTER,
                                       key(pygame.K_2), ENTER,
                                       text("Psych"), ENTER])
        self.assertTrue(form.done)
        self.assertEqual(form.rows(), [("age", "24"), ("gender", "Man"), ("major", "Psych")])

    def test_every_question_can_be_declined(self):
        form = Form(QUESTIONS)
        for _ in QUESTIONS:
            form.select(len(form.options()) - 1)
            self.assertTrue(form.submit())
        self.assertEqual([a for _, a in form.rows()], [DECLINE] * 3)

    def test_nothing_entered_does_not_move_on(self):
        """Catches Enter skipping a question with a blank answer, which would
        read as missing data nobody chose."""
        for q in QUESTIONS:
            with self.subTest(q=q["key"]):
                form = Form([q])
                self.assertFalse(form.submit())
                self.assertTrue(form.error)
                self.assertFalse(form.done)

    def test_age_must_be_a_number_in_range(self):
        form = Form(QUESTIONS[:1])
        form.type("1x7")
        self.assertEqual(form.text, "17")          # letters are not typed into a number
        self.assertFalse(form.submit())
        self.assertIn("18 to 99", form.error)
        form.backspace(), form.backspace()
        form.type("100")
        self.assertFalse(form.submit())
        form.text = "99"
        self.assertTrue(form.submit())

    def test_typing_takes_back_a_decline(self):
        form = Form(QUESTIONS[:1])
        form.select(0)
        form.type("30")
        self.assertIsNone(form.selected)
        form.submit()
        self.assertEqual(form.answers["age"], "30")

    def test_self_description_needs_text_and_is_kept_beside_the_category(self):
        form = Form(QUESTIONS[1:2])
        form.select(2)
        self.assertTrue(form.wants_text())
        self.assertFalse(form.submit())
        drive(form, [text("Agender"), ENTER])
        self.assertEqual(form.rows(), [("gender", "Self-describe"),
                                       ("gender_self_described", "Agender")])

    def test_number_keys_go_into_the_box_once_it_is_open(self):
        """Catches typing "2" in a self-description switching the chosen option."""
        form = drive(Form(QUESTIONS[1:2]), [key(pygame.K_3), text("2"), key(pygame.K_2)])
        self.assertEqual((form.selected, form.text), (2, "2"))

    def test_back_shows_the_earlier_answer_and_a_new_one_replaces_it(self):
        """Catches Back losing what was typed, or a corrected answer leaving its
        old self-description behind in the file."""
        form = Form(QUESTIONS)
        drive(form, [text("40"), ENTER, key(pygame.K_3), text("X"), ENTER])
        form.back()
        self.assertEqual((form.selected, form.text), (2, "X"))
        form.back()
        self.assertEqual(form.text, "40")
        drive(form, [ENTER, key(pygame.K_UP), key(pygame.K_UP), ENTER, text("Bio"), ENTER])
        self.assertEqual(form.rows(), [("age", "40"), ("gender", "Woman"), ("major", "Bio")])

    def test_arrow_keys_reach_every_answer(self):
        """Catches the keyboard getting stuck: with the self-describe box open,
        number keys type into it, so the arrows are the only way off it."""
        form = drive(Form(QUESTIONS[1:2]), [key(pygame.K_DOWN)])
        self.assertEqual(form.selected, 0)
        drive(form, [key(pygame.K_DOWN)] * 10)
        self.assertEqual(form.selected_option(), DECLINE)
        age = drive(Form(QUESTIONS[:1]), [text("5"), key(pygame.K_DOWN)])
        self.assertEqual(age.selected_option(), DECLINE)
        drive(age, [key(pygame.K_UP), text("0")])
        self.assertEqual((age.selected, age.text), (None, "0"))

    def test_text_answers_are_capped(self):
        form = Form(QUESTIONS[2:])
        form.type("x" * 50)
        self.assertEqual(len(form.text), 10)


class TestScreen(unittest.TestCase):
    def test_clicking_an_option_then_next(self):
        form = Form(QUESTIONS[1:2])
        rects = demographics.layout(form, 1280, 900)
        options, _, back, nxt = rects
        demographics.handle(form, click(options[0]), rects)
        self.assertEqual(form.selected, 0)
        self.assertTrue(demographics.handle(form, click(nxt), rects))
        self.assertEqual(form.answers, {"gender": "Woman"})

    def test_back_button_returns_to_the_previous_question(self):
        form = drive(Form(QUESTIONS), [text("30"), ENTER])
        rects = demographics.layout(form, 1280, 900)
        demographics.handle(form, click(rects[2]), rects)
        self.assertEqual((form.index, form.text), (0, "30"))

    def test_everything_fits_on_a_small_display(self):
        """Catches the longest question's buttons running off a 1280x800 screen."""
        for q in config.DEMOGRAPHIC_QUESTIONS:
            form = Form([q])
            form.selected = None
            options, box, back, nxt = demographics.layout(form, 1280, 800)
            bottom = max(r.bottom for r in options + [box])
            self.assertLess(bottom, nxt.top - 40, q["key"])

    def test_escape_quits(self):
        with mock.patch.object(demographics.pygame, "quit"), self.assertRaises(SystemExit):
            drive(Form(QUESTIONS), [key(config.KEY_QUIT)])


class TestQuestionnaire(unittest.TestCase):
    def test_answers_are_written_to_their_own_file_and_logged(self):
        """Catches the answers not reaching disk, or landing in the main log
        where they could not be stored separately."""
        pygame.display.init()
        pygame.font.init()
        screen = pygame.display.set_mode((1280, 900))
        script = [[text("3"), text("3"), ENTER], [key(pygame.K_1), ENTER],
                  [text("Neuro"), ENTER]]
        with tempfile.TemporaryDirectory() as tmp:
            log = Logger("P1", {}, output_dir=tmp)
            got = demographics.run_questionnaire(screen, log, poll=lambda: script.pop(0),
                                                 questions=QUESTIONS)
            log.close()
            with open(os.path.join(tmp, "P1_demographics.csv"), newline="") as fh:
                rows = list(csv.reader(fh))
            with open(os.path.join(tmp, "P1_main.csv")) as fh:
                main = fh.read()
        self.assertEqual(got, {"age": "33", "gender": "Woman", "major": "Neuro"})
        self.assertEqual(rows[2], ["timestamp_iso", "elapsed_s"] + demographics.TABLE_COLUMNS)
        self.assertEqual([r[2:] for r in rows[3:]], [["age", "33"], ["gender", "Woman"],
                                                     ["major", "Neuro"]])
        self.assertIn("demographics_start", main)
        self.assertIn("demographics_end", main)
        self.assertNotIn("Neuro", main)


class TestConfiguredQuestions(unittest.TestCase):
    def test_the_five_requested_questions_in_order(self):
        self.assertEqual([q["key"] for q in config.DEMOGRAPHIC_QUESTIONS],
                         ["age", "gender", "handedness", "meditation_experience", "major"])

    def test_every_question_is_well_formed(self):
        """Catches a question the form cannot finish: an unknown kind, a choice
        with no options, a describe option that is not among them, a bad range."""
        for q in config.DEMOGRAPHIC_QUESTIONS:
            with self.subTest(q=q["key"]):
                self.assertIn(q["kind"], ("number", "choice", "text"))
                if q["kind"] == "choice":
                    self.assertTrue(q["options"])
                    self.assertNotIn(DECLINE, q["options"])  # it is added once, last
                    if "describe" in q:
                        self.assertIn(q["describe"], q["options"])
                if q["kind"] == "number":
                    self.assertLess(q["min"], q["max"])


if __name__ == "__main__":
    unittest.main()
