"""Pilot and study data are kept apart, and a study session is never lost.

The study folder holds the only copy of real participants' data. Everything
here uses made-up folders; tests/__init__.py keeps the real one out of reach.
"""

import contextlib
import io
import os
import shutil
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import experiment  # noqa: E402
import kind_screen  # noqa: E402
import launcher  # noqa: E402
import main as main_mod  # noqa: E402
import menu  # noqa: E402
import nback_protocol as protocol  # noqa: E402
import presets  # noqa: E402
import session_files  # noqa: E402
import session_kind  # noqa: E402
import session_log  # noqa: E402
import share_session  # noqa: E402
import study_folder  # noqa: E402
from logger import Logger  # noqa: E402
from tests import PROJECT  # noqa: E402

ID = "STUDY-20270105101500"
TIMINGS = {"slow": (3.0, 4.0, 0.0, 0.0)}


class Folders(unittest.TestCase):
    """home (the program's folder, with pilot data), study and rescue, all made up."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home, self.study, self.rescue = (os.path.join(tmp.name, n) for n in ("home", "study", "rescue"))
        self.pilot = os.path.join(self.home, "data")
        os.makedirs(self.pilot)
        os.mkdir(self.study)
        self.place = session_kind.Place("study", self.study, os.path.join(self.study, "timing_presets"),
                                        self.rescue)

    def name_folder(self, text):
        with open(os.path.join(self.home, study_folder.FILE_NAME), "w", encoding="utf-8") as fh:
            fh.write(text)
        with mock.patch.dict(os.environ):
            del os.environ[study_folder.IGNORE_ENV]
            return study_folder.usable(self.home)


class TestNamingTheStudyFolder(Folders):
    def test_one_line_names_it(self):
        for text in (self.study, f'"{self.study}"\n\n', "﻿" + self.study + "/\n"):
            self.assertEqual(self.name_folder(text), (self.study, None), text)

    def test_anything_else_is_refused_with_the_file_to_change(self):
        """Catches a session starting in a wrong or guessed place, above all
        among the pilot data."""
        for text in ("", "Data", f"{self.study}\n{self.home}", self.pilot, self.home,
                     os.path.dirname(self.home)):
            folder, problem = self.name_folder(text)
            self.assertIsNone(folder, text)
            self.assertIn(study_folder.FILE_NAME, problem)

    def test_a_missing_folder_is_noticed_not_made(self):
        """Catches an unplugged disk coming back as an empty look-alike."""
        os.rmdir(self.study)
        folder, problem = self.name_folder(self.study)
        self.assertIsNone(folder)
        self.assertIn("isn't there", problem)
        with self.assertRaises(OSError):
            self.place.session_folder(ID)
        with self.assertRaises(presets.PresetError):
            presets.save(ID, TIMINGS, folder=self.place.preset_dir)
        self.assertFalse(os.path.exists(self.study))


class TestTestsStayOut(unittest.TestCase):
    def test_no_test_sees_the_named_folder(self):
        self.assertEqual(os.environ.get(study_folder.IGNORE_ENV), "1")
        self.assertIsNone(study_folder.usable()[0])

    def test_no_test_can_change_the_pilot_data(self):
        """Catches the guard in tests/__init__.py going deaf: a test that forgot
        its temporary folder would then write among the pilot sessions."""
        target = os.path.join(PROJECT, "data", "guard_check")
        for change in (lambda: open(target, "w"), lambda: os.mkdir(target), lambda: os.remove(target),
                       lambda: os.rename(__file__, target)):
            with self.assertRaisesRegex(PermissionError, "real data"):
                change()

    def test_no_test_can_look_at_the_pilot_data_or_the_naming_file(self):
        """Catches the guard letting a test read the real data folder (pilot recordings) or the file
        that names the study folder: every test uses made-up recordings, whatever is on disk."""
        data = os.path.join(PROJECT, "data")
        for look in (lambda: open(os.path.join(data, "any_session_main.csv")),
                     lambda: open(os.path.join(data, "any_session_main.csv"), "rb"),
                     lambda: os.listdir(data), lambda: list(os.scandir(data)),
                     lambda: open(os.path.join(PROJECT, study_folder.FILE_NAME))):
            with self.assertRaisesRegex(PermissionError, "real data"):
                look()


class TestTheFilesSayWhichKind(Folders):
    def header_of(self, place, session_id):
        log = Logger(session_id, main_mod.session_header(place, (1440, 900)),
                     output_dir=place.session_folder(session_id), rescue_root=place.rescue_root)
        log.log_main("session_start")
        log.close()
        return session_log.read_session(log.main_path), open(log.main_path, encoding="utf-8").read()

    def test_name_first_lines_and_reader_agree(self):
        """Catches a study file that can't be told from a pilot's, or a personal
        path that would travel with every shared file."""
        study, text = self.header_of(self.place, self.place.session_id("20270105101500"))
        self.assertTrue(os.path.basename(study.path).startswith("STUDY-"))
        self.assertEqual((study.kind, study.participant_id), ("study", ID))
        self.assertEqual(text.splitlines()[:2], [f"# Participant,{ID}", "# session_kind,study"])
        self.assertNotIn(self.study, text)
        pilot_place = session_kind.pilot(self.pilot)
        pilot, _ = self.header_of(pilot_place, pilot_place.session_id("20270105101500"))
        self.assertEqual((pilot.kind, pilot.participant_id), ("pilot", "20270105101500"))
        self.assertEqual(os.path.dirname(pilot.path), self.pilot)
        self.assertEqual(pilot.header["OUTPUT_DIR"], "data")

    def test_files_from_before_still_read_and_are_pilots(self):
        """An old header, frozen: no session_kind, no screen size."""
        path = os.path.join(self.pilot, "20250101100000_main.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("# Participant,20250101100000\n# OUTPUT_DIR,data\n\n"
                     "timestamp_iso,elapsed_s,event_type,condition,phase,value\n"
                     "2026-10-16T13:37:28,1.000,rest_start,rest,,\n2026-10-16T13:40:28,181.000,rest_end,rest,,score=3\n")
        session = session_log.read_session(path)
        self.assertEqual(session.kind, "pilot")
        self.assertEqual([e.duration_s for e in session_log.epochs(session)], [180.0])

    def test_a_session_is_never_written_over(self):
        for place in (session_kind.pilot(self.pilot), self.place):
            self.header_of(place, ID)
            with self.assertRaisesRegex(SystemExit, "did not start"):
                main_mod.open_logger(place, ID, {})


class TestLosingTheStudyFolder(Folders):
    def start(self):
        self.folder = self.place.session_folder(ID)
        log = Logger(ID, {"session_kind": "study"}, output_dir=self.folder, rescue_root=self.rescue)
        table = log.open_table("demographics", ["question", "answer"])
        log.log_main("first")
        table.write(question="major", answer="Łódź studies")
        return log, table

    def rows(self, path):
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def test_the_whole_session_goes_on_elsewhere(self):
        """Catches an answer lost when the disk is unplugged or the folder moved
        in the middle of a session, in any of the session's files."""
        log, table = self.start()
        os.rename(self.study, self.study + " moved")
        table.write(question="age", answer="30")
        log.log_main("last")
        log.close()
        self.assertEqual(log.moved_to, os.path.join(self.rescue, ID))
        main = self.rows(log.main_path)
        for word in ("# session_kind,study", "first", "study_folder_lost", "last"):
            self.assertEqual(main.count(word), 1, word)
        answers = self.rows(os.path.join(log.moved_to, f"{ID}_demographics.csv"))
        self.assertIn("Łódź studies", answers)
        self.assertIn("age,30", answers)
        self.assertFalse(os.path.exists(self.study))
        self.assertEqual(session_files.rescued(self.rescue), [ID])

    def test_rows_that_only_seemed_saved_are_noticed_at_the_end(self):
        log, _ = self.start()
        with open(log.main_path, "w"):
            pass
        log.close()
        self.assertIn("first", self.rows(os.path.join(self.rescue, ID, f"{ID}_main.csv")))

    def test_an_earlier_rescue_is_left_alone(self):
        os.makedirs(os.path.join(self.rescue, ID))
        log, _ = self.start()
        shutil.rmtree(self.study)
        log.log_main("last")
        self.assertEqual(log.moved_to, os.path.join(self.rescue, ID + "_2"))
        self.assertEqual(os.listdir(os.path.join(self.rescue, ID)), [])

    def test_with_both_places_gone_the_session_goes_on_and_is_saved_at_the_end(self):
        """Catches a participant's session breaking off because the rescue
        folder failed too, and its rows forgotten."""
        with open(self.rescue, "w"):
            pass                              # a file where the rescue folder should be
        log, _ = self.start()
        shutil.rmtree(self.study)
        log.log_main("second")
        self.assertIsNone(log.moved_to)
        os.remove(self.rescue)
        log.close()
        main = self.rows(log.main_path)
        self.assertIn("first", main)
        self.assertIn("second", main)

    def test_a_session_that_went_well_leaves_nothing_there(self):
        log, _ = self.start()
        log.close()
        self.assertFalse(os.path.exists(self.rescue))

    def test_the_researcher_is_told_where_it_is_even_after_esc(self):
        """Catches a moved session ending like any other: nobody would look for it."""
        log, _ = self.start()
        shutil.rmtree(self.study)
        log.log_main("last")
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as end:
            try:
                raise SystemExit              # what Esc does
            finally:
                main_mod.finish(log)
        self.assertEqual(end.exception.code, session_files.EXIT_RESCUED)
        message = launcher.failure_message("It", end.exception.code, err.getvalue())
        self.assertIn(log.moved_to, message)
        self.assertNotIn("error", message)
        self.assertIn(ID, launcher.waiting_text(self.rescue))
        for i in range(9):
            os.mkdir(os.path.join(self.rescue, f"{ID}_{i + 2}"))
        self.assertIn("10 study session(s)", launcher.waiting_text(self.rescue))
        self.assertLess(launcher.waiting_text(self.rescue).count(ID), 4)   # a list that can't fill the menu
        self.assertEqual(launcher.waiting_text(self.study), "")


class TestChoosing(unittest.TestCase):
    PILOT = session_kind.pilot("data")
    STUDY = session_kind.Place("study", "/somewhere/Data", "/somewhere/Data/timing_presets", "/r")

    def setUp(self):
        pygame.init()
        self.screen = pygame.display.set_mode((1280, 720))
        self.rects = kind_screen.button_rects(1280, 720)

    def click(self, pos):
        return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)

    def key(self, key, mod=0):
        return pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod)

    def choose(self, *events, came_from=None, found=None):
        looked = mock.Mock(return_value=found or (self.STUDY, None))
        queue = [[e] for e in events]
        place = kind_screen.choose(self.screen, self.PILOT, came_from, looked, lambda: queue.pop(0))
        return place, looked.call_count, len(queue)

    def test_only_a_click_on_a_kind_chooses_it(self):
        """Catches a default, or a stray key, starting the wrong kind; and the
        study folder being looked at before anyone asked for it."""
        stray = (self.key(pygame.K_RETURN), self.key(pygame.K_SPACE), self.click((5, 5)),
                 self.key(pygame.K_RIGHTBRACKET, pygame.KMOD_META))
        self.assertEqual(self.choose(*stray, self.click(self.rects["pilot"].center)), (self.PILOT, 0, 0))
        self.assertEqual(self.choose(*stray, self.click(self.rects["study"].center)), (self.STUDY, 1, 0))

    def test_an_unusable_study_folder_never_falls_back_to_pilot(self):
        place, looked, _ = self.choose(self.click(self.rects["study"].center),
                                       self.click(self.rects["study"].center),
                                       self.click(self.rects["pilot"].center), found=(None, "It isn't there."))
        self.assertEqual((place, looked), (self.PILOT, 2))

    def test_back_and_forward_between_the_two_screens(self):
        seen = []

        def choose(screen, pilot, came_from):
            seen.append(came_from)
            return self.STUDY if came_from is None else self.PILOT

        answers = [None, {"a": 1}]
        with mock.patch.object(kind_screen, "choose", choose):
            got = kind_screen.set_up(self.screen, self.PILOT, lambda s, place: answers.pop(0))
        self.assertEqual((got, seen), ((self.PILOT, {"a": 1}), [None, "study"]))
        forward = self.key(pygame.K_RIGHTBRACKET, pygame.KMOD_META)
        self.assertEqual(self.choose(forward, came_from="study")[0], self.STUDY)
        for back in (self.click(kind_screen.nav_rects()["Back"].center),
                     self.key(pygame.K_LEFTBRACKET, pygame.KMOD_META)):
            pygame.event.clear()
            pygame.event.post(back)
            self.assertIsNone(menu.run_dropdown_screen(
                self.screen, "T", protocol.build_dropdowns(), protocol.CHOICE_KEYS, place=self.STUDY))

    def test_everything_fits_on_small_and_large_screens(self):
        for w, h in ((1152, 720), (1280, 720), (1440, 900), (1920, 1080)):
            screen = pygame.Rect(0, 0, w, h)
            kinds = list(kind_screen.button_rects(w, h).values())
            dropdowns = menu.build_dropdowns([])
            start, top = menu.layout(dropdowns, w, h)
            title = pygame.Rect(0, top - 92, w, 44)
            band = pygame.Rect(0, 0, w, kind_screen.BAND_H)
            for rects in (kinds, [d.rect for d in dropdowns] + [start, title, band]):
                for i, a in enumerate(rects):
                    self.assertTrue(screen.contains(a), (w, h, a))
                    self.assertEqual(a.collidelist(rects[i + 1:]), -1, (w, h, a))
            self.assertLess(start.bottom, h - 40 - 13)      # the hint's top
            self.assertFalse(any(r.collidelist(kinds) >= 0 for r in kind_screen.nav_rects().values()))
            self.assertGreaterEqual(min(d.rect.left for d in dropdowns), 200 * min(1, w / 1260))

    def test_a_long_reason_is_shown_whole(self):
        lines = kind_screen.wrap("The folder isn't there:\n/" + "x" * 50 + " end", len, 20)
        self.assertLessEqual(max(map(len, lines)), 20)
        self.assertEqual("".join(lines).replace(" ", ""), "Thefolderisn'tthere:/" + "x" * 50 + "end")


class TestWholeStudySession(Folders):
    def test_everything_lands_in_the_study_folder(self):
        """Catches any file of a study session -- trials, answers, events, the saved
        breathing pace -- going to the pilot folder, or pilots' saved paces being
        offered to a study."""
        pilot_presets = os.path.join(self.pilot, "timing_presets")
        presets.save("pilot pace", TIMINGS, folder=pilot_presets)
        before = sorted(os.walk(self.home))
        choices = {"nback_n": 2, "technique": "regular", "voice_cues": False}
        with mock.patch.object(protocol, "OUTPUT_DIR", self.pilot), \
             mock.patch.object(presets, "PRESET_DIR", pilot_presets), \
             mock.patch.object(kind_screen, "choose", lambda *a: self.place), \
             mock.patch.object(protocol, "run_dropdown_screen", lambda *a, **k: choices), \
             mock.patch.object(protocol, "calibrate", lambda *a: TIMINGS["slow"]), \
             mock.patch.object(experiment, "wait_for_start", lambda *a, **k: None), \
             mock.patch.object(protocol.nback, "show_instructions", lambda *a, **k: None), \
             mock.patch.object(protocol.nback, "run_block", lambda *a, **k: []), \
             mock.patch.object(protocol.nback, "run_test", lambda *a, **k: None), \
             mock.patch.object(protocol, "run_condition", lambda *a, **k: None), \
             mock.patch.object(protocol.demographics.Form, "done", True), \
             mock.patch.object(protocol.demographics.Form, "rows", lambda self: [("age", "30")]), \
             mock.patch.object(experiment, "show_end_screen", lambda *a, **k: None):
            self.assertEqual(protocol.main(), 0)
            offered = menu.presets.list_names(self.place.preset_dir)
        self.assertEqual(sorted(os.walk(self.home)), before)
        self.assertFalse(os.path.exists(self.rescue))
        session = next(n for n in os.listdir(self.study) if n.startswith("STUDY-"))
        self.assertEqual(sorted(os.listdir(os.path.join(self.study, session))),
                         sorted(f"{session}_{n}" for n in ("main.csv", "flowers.csv", "nback.csv",
                                                           "demographics.csv", "events.tsv")))
        self.assertEqual(offered, [session])

    def test_the_setup_screen_offers_only_its_own_kinds_timings(self):
        presets.save("study pace", TIMINGS, folder=self.place.preset_dir)
        with mock.patch.object(presets, "PRESET_DIR", os.path.join(self.pilot, "timing_presets")), \
             mock.patch.object(menu, "run_dropdown_screen") as shown:
            presets.save("pilot pace", TIMINGS)
            for place, own, other in ((self.place, "study pace", "pilot pace"),
                                      (session_kind.pilot("data"), "pilot pace", "study pace")):
                menu.run_menu(None, place)
                options = next(d for d in shown.call_args.args[2] if d.key == "timing_preset").options
                self.assertEqual(options, [(own, own)])
                check = shown.call_args.args[4]
                saved = {"calibration_type": "saved", "rest_first": False, "slow_first": None,
                         "ujjayi_first": False, "speeds": "slow"}
                self.assertIsNone(check({**saved, "timing_preset": own}))
                self.assertIsNotNone(check({**saved, "timing_preset": other}))


class TestSharing(Folders):
    def setUp(self):
        super().setUp()
        self.folder = self.place.session_folder(ID)
        self.target = os.path.join(self.pilot, "shared_from_study")
        self.files = {}
        for name, text in ((f"{ID}_main.csv", "main"), (f"{ID}_nback.csv", "trials"),
                           (f"{ID}_demographics.csv", "x"), ("RESCUED.txt", "/Users/someone"),
                           ("renamed.csv", f"# Participant,{ID}\n\ntimestamp_iso,elapsed_s,question,answer\nt,1,age,30\n")):
            self.files[name] = os.path.join(self.folder, name)
            with open(self.files[name], "w", encoding="utf-8") as fh:
                fh.write(text)

    def test_the_questionnaire_never_comes_along_unasked(self):
        """Catches answers about a person copied by name, or under another name."""
        files, personal = share_session.split(self.files.values())
        self.assertEqual([os.path.basename(p) for p in files], [f"{ID}_main.csv", f"{ID}_nback.csv"])
        self.assertEqual([os.path.basename(p) for p in personal], [f"{ID}_demographics.csv", "renamed.csv"])

    def test_only_the_picked_files_and_never_over_another(self):
        picked = [self.files[f"{ID}_main.csv"], self.files[f"{ID}_nback.csv"]]
        self.assertEqual(share_session.copy(share_session.plan(picked[:1], self.target)), 1)
        self.assertEqual(os.listdir(os.path.join(self.target, ID)), [f"{ID}_main.csv"])
        mine = os.path.join(self.target, ID, f"{ID}_nback.csv")
        with open(mine, "w") as fh:
            fh.write("my notes")
        copies = share_session.plan(picked, self.target)
        self.assertEqual([c.state for c in copies], ["same", "different"])
        self.assertIn("NOT copied", share_session.describe(copies))
        self.assertEqual(share_session.copy(copies), 0)
        with open(mine) as fh:
            self.assertEqual(fh.read(), "my notes")

    def test_copies_go_into_the_ignored_data_folder(self):
        self.assertEqual(os.path.commonpath([share_session.TARGET, os.path.join(PROJECT, "data")]),
                         os.path.join(PROJECT, "data"))

    def test_no_to_the_second_question_copies_the_rest(self):
        """The action as the menu runs it, with the windows answered by hand."""
        from tkinter import filedialog, messagebox

        with mock.patch.object(share_session, "TARGET", self.target), \
             mock.patch.object(study_folder, "usable", return_value=(self.study, None)), \
             mock.patch.object(filedialog, "askopenfilenames", return_value=tuple(self.files.values())), \
             mock.patch.object(messagebox, "askyesno", return_value=False) as asked, \
             mock.patch.object(share_session, "ConfirmDialog") as dialog:
            dialog.return_value.confirmed = True
            share_session.run(None)
        self.assertEqual(asked.call_args.kwargs["default"], "no")
        self.assertEqual(sorted(os.listdir(os.path.join(self.target, ID))),
                         [f"{ID}_main.csv", f"{ID}_nback.csv"])


class TestStartMenuFolders(unittest.TestCase):
    def test_file_windows_start_at_the_pilot_data_or_beside_it(self):
        """Catches a missing pilot folder handed to macOS, which would then open
        the last folder used: possibly the study folder."""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(launcher, "WORK_DIR", tmp):
            self.assertEqual(launcher.pilot_folder(), tmp)
            os.mkdir(os.path.join(tmp, "data"))
            self.assertEqual(launcher.pilot_folder(), os.path.join(tmp, "data"))


if __name__ == "__main__":
    unittest.main()
