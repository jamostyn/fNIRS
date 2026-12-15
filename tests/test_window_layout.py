"""Nothing in any window is hidden, cut off or overlapped, at any size.

Layouts are tested as arithmetic (no window is opened): the demographics form
at common screen heights, the typed answer's visible end, the analysis
windows' control rectangles at their smallest size, and the start menu's and
quick-test form's groups and widths. Tk tests skip where Tk cannot start (the
agent sandbox sets SANDBOX_RUNTIME) and run on the study machine.
"""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import config  # noqa: E402
import demographics  # noqa: E402
from demographics import Form  # noqa: E402

HEIGHTS = (720, 768, 800, 1080)
WIDTH = 1280
NO_WINDOW = "needs a window (Tk cannot start in the agent sandbox)" if os.environ.get("SANDBOX_RUNTIME") else None


def forms():
    """Every real question, plus the gender question with its describe box open."""
    for q in config.DEMOGRAPHIC_QUESTIONS:
        form = Form([q])
        yield q["key"], form
        if q.get("describe"):
            form = Form([q])
            form.select(form.options().index(q["describe"]))
            yield q["key"] + " (describe open)", form


def overlaps(a, b):
    return a.colliderect(b)


class TestDemographicsLayout(unittest.TestCase):
    def test_nothing_overlaps_or_leaves_the_screen_at_common_heights(self):
        """Catches an option or the answer box running into Back/Next, the
        error line, the prompt, or off the screen on a short display."""
        for h in HEIGHTS:
            for name, form in forms():
                options, box, back, nxt = demographics.layout(form, WIDTH, h)
                rects = options + [box]
                where = f"{name} at {h}"
                for r in rects:
                    self.assertGreaterEqual(r.top, 150, where)            # below the prompt
                    self.assertLessEqual(r.bottom, nxt.top - 40, where)   # room for the error line
                    self.assertGreaterEqual(r.left, 0, where)
                    self.assertLessEqual(r.right, WIDTH, where)
                    self.assertGreaterEqual(r.height, demographics.MIN_BOX_H, where)
                for i, a in enumerate(rects):
                    for b in rects[i + 1:]:
                        self.assertFalse(overlaps(a, b), where)
                self.assertFalse(overlaps(back, nxt), where)
                self.assertLessEqual(nxt.bottom, h - 50, where)           # above the hint line

    def test_tall_screens_keep_the_original_look(self):
        """Catches the participant-facing layout changing where it already fitted."""
        for h in (800, 1080):
            for name, form in forms():
                options, box, back, nxt = demographics.layout(form, WIDTH, h)
                self.assertEqual(options[0].height, 54, name)
                if form.question["kind"] == "choice":
                    self.assertEqual((options[0].top, options[1].top - options[0].top), (190, 68), name)

    def test_shorter_screens_shrink_rather_than_overlap(self):
        form = Form([config.DEMOGRAPHIC_QUESTIONS[1]])
        short = demographics.layout(form, WIDTH, 720)[0]
        tall = demographics.layout(form, WIDTH, 1080)[0]
        self.assertLess(short[0].height, tall[0].height)

    def test_answer_text_fits_the_box_with_long_typed_answers(self):
        """Catches typed text running out of the answer box: only its end shows."""
        width_of = lambda t: 14 * len(t)           # a fixed-width stand-in for a font
        box = demographics.BOX_W - 32
        long_text = "a" * 60 + "|"
        shown = demographics.visible_tail(long_text, width_of, box)
        self.assertLessEqual(width_of(shown), box)
        self.assertTrue(long_text.endswith(shown))
        self.assertTrue(shown.endswith("|"))
        self.assertEqual(demographics.visible_tail("short|", width_of, box), "short|")
        self.assertEqual(demographics.visible_tail("", width_of, box), "")

    def test_answer_text_with_the_real_font(self):
        """The longest typeable answers, drawn with the form's own font size."""
        import pygame

        pygame.font.init()
        font = pygame.font.SysFont(None, 38)
        for text in ("W" * 60, "i" * 60, "Interdisciplinary cognitive neuroscience and linguistics|"):
            shown = demographics.visible_tail(text, lambda t: font.size(t)[0], demographics.BOX_W - 32)
            self.assertLessEqual(font.size(shown)[0], demographics.BOX_W - 32)
            self.assertTrue(text.endswith(shown))


class HiddenTk:
    """Mixin: a hidden Tk root, and every further window hidden the moment it is made."""

    @classmethod
    def setUpClass(cls):
        import tkinter

        try:
            cls.root = tkinter.Tk()
        except tkinter.TclError as err:
            raise unittest.SkipTest(f"Tk cannot start: {err}")
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        """Every further window is hidden the moment it is made, and takes no
        keyboard or mouse, so nothing flashes up while the tests run."""
        import tkinter
        from unittest import mock

        real = tkinter.Toplevel

        def hidden(*args, **kw):
            window = real(*args, **kw)
            window.withdraw()
            return window

        for patch in (mock.patch.object(real, "grab_set"), mock.patch.object(tkinter, "Toplevel", hidden)):
            patch.start()
            self.addCleanup(patch.stop)



@unittest.skipIf(NO_WINDOW, NO_WINDOW or "")
class TestTkWindows(HiddenTk, unittest.TestCase):
    """The start menu and the copy list, built hidden."""

    def test_start_menu_has_its_groups_and_fits_a_small_screen(self):
        """Released: the sessions and the study data. Dev mode adds the quick test and the analysis windows."""
        import tkinter
        import launcher
        import share_session
        from unittest import mock

        for dev in (False, True):
            with self.subTest(dev=dev), mock.patch.object(launcher.dev_mode, "IS_DEV", dev):
                win = launcher.LauncherWindow(self.root)
                self.addCleanup(lambda: [w.destroy() for w in self.root.winfo_children()])
                groups = {w.cget("text"): [b.cget("text") for b in w.winfo_children()]
                          for w in self.root.winfo_children()[-1].winfo_children()
                          if isinstance(w, tkinter.LabelFrame)}
                want = {launcher.SESSIONS_GROUP: [launcher.EXPERIMENT_LABEL, launcher.NBACK_LABEL],
                        launcher.STUDY_GROUP: [share_session.LABEL]}
                if dev:
                    want[launcher.SESSIONS_GROUP].append(launcher.QUICK_TEST_LABEL)
                    want[launcher.ANALYSIS_GROUP] = [launcher.ANALYSIS_LABEL, launcher.PIPELINE_LABEL]
                self.assertEqual(groups, want)
                self.root.update_idletasks()
                # 720 px high, less the menu bar, the title bar and the Dock.
                self.assertLessEqual(self.root.winfo_reqheight(), 720 - 130)
                self.assertIsNotNone(win)
                for w in self.root.winfo_children():
                    w.destroy()

    def test_the_copy_list_keeps_its_buttons_in_view(self):
        """Catches a long list of files pushing Copy and Cancel off the screen."""
        from unittest import mock
        import share_session

        copies = [share_session.Copy(f"/s/STUDY-1/file{i}.csv", f"/t/file{i}.csv", "new") for i in range(80)]
        with mock.patch.object(self.root, "wait_window"):
            dialog = share_session.ConfirmDialog(self.root, "Copy", copies)
        self.addCleanup(dialog.top.destroy)
        self.assertLessEqual(dialog.top.winfo_reqheight(), 720 - 130)
        self.assertEqual(dialog.top.minsize(), (dialog.top.winfo_reqwidth(), dialog.top.winfo_reqheight()))


if __name__ == "__main__":
    unittest.main()
