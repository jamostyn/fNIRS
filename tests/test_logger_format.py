"""Contracts for the CSV output format.

These two files are the entire record of a session. Oxysoft alignment is done
offline against their timestamps, so a format change that a human would shrug
at can make a participant's data unreadable by whatever script parses it later.
"""

import csv
import os
import tempfile
import unittest

from logger import Logger

MAIN_COLUMNS = ["timestamp_iso", "elapsed_s", "event_type", "condition", "phase", "value"]
FLOWER_COLUMNS = ["timestamp_iso", "elapsed_s", "event_type", "flower_id", "x", "y"]


def read_rows(path):
    with open(path, newline="") as fh:
        return list(csv.reader(fh))


def split_header_block(rows):
    """Return (comment_rows, header_row, data_rows) using the blank-line divider."""
    blank = next(i for i, r in enumerate(rows) if r == [])
    return rows[:blank], rows[blank + 1], rows[blank + 2:]


class LoggerTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.logger = Logger("20260918120000", {"EXAMPLE_PARAM": 42}, output_dir=self.tmp.name)
        self.addCleanup(self.logger.close)


class TestFileCreation(LoggerTestCase):
    def test_both_csvs_are_created_on_construction(self):
        """Catches: the flower file only being created once a flower spawns, so a
        session with no rest period produces a half-complete record."""
        self.assertTrue(os.path.exists(self.logger.main_path))
        self.assertTrue(os.path.exists(self.logger.flower_path))

    def test_filenames_carry_the_participant_id(self):
        """Catches: a naming change that breaks pairing of the two files, or
        overwrites a previous participant's data."""
        self.assertTrue(os.path.basename(self.logger.main_path).startswith("20260918120000"))
        self.assertTrue(os.path.basename(self.logger.flower_path).startswith("20260918120000"))
        self.assertNotEqual(self.logger.main_path, self.logger.flower_path)

    def test_output_directory_is_created_if_missing(self):
        """Catches: a crash on a fresh clone where data/ does not exist yet --
        which would fail at session start, after the participant is already seated."""
        nested = os.path.join(self.tmp.name, "does", "not", "exist")
        lg = Logger("20260918120001", {}, output_dir=nested)
        self.addCleanup(lg.close)
        self.assertTrue(os.path.isdir(nested))


class TestMainCsvShape(LoggerTestCase):
    def test_config_snapshot_is_written_as_comment_rows(self):
        """Catches: config values landing in the data region, where a parser would
        read them as events."""
        comments, _, _ = split_header_block(read_rows(self.logger.main_path))
        self.assertTrue(all(row[0].startswith("#") for row in comments))
        self.assertIn(["# EXAMPLE_PARAM", "42"], comments)

    def test_participant_id_is_the_first_comment_row(self):
        """Catches: losing the participant ID from the file contents, leaving the
        filename as the only identifier."""
        comments, _, _ = split_header_block(read_rows(self.logger.main_path))
        self.assertEqual(comments[0], ["# Participant", "20260918120000"])

    def test_header_row_columns_are_exact_and_ordered(self):
        """Catches: a column rename or reorder. Any analysis script indexing by
        position would silently read the wrong field."""
        _, header, _ = split_header_block(read_rows(self.logger.main_path))
        self.assertEqual(header, MAIN_COLUMNS)

    def test_a_blank_line_separates_config_from_the_header(self):
        """Catches: removal of the divider that parsers use to find where the data
        region begins."""
        rows = read_rows(self.logger.main_path)
        self.assertIn([], rows)


class TestFlowerCsvShape(LoggerTestCase):
    def test_header_row_columns_are_exact_and_ordered(self):
        """Catches: a column rename or reorder in the mini-game record."""
        _, header, _ = split_header_block(read_rows(self.logger.flower_path))
        self.assertEqual(header, FLOWER_COLUMNS)


class TestEventRows(LoggerTestCase):
    def test_logged_event_lands_in_the_data_region_with_all_columns(self):
        """Catches: a row written with the wrong arity, which shifts every later
        field by one column for that row only."""
        self.logger.log_main("condition_start", condition="slow_ujjayi", phase="", value="bpm=12")
        _, _, data = split_header_block(read_rows(self.logger.main_path))
        self.assertEqual(len(data), 1)
        self.assertEqual(len(data[0]), len(MAIN_COLUMNS))
        row = dict(zip(MAIN_COLUMNS, data[0]))
        self.assertEqual(row["event_type"], "condition_start")
        self.assertEqual(row["condition"], "slow_ujjayi")
        self.assertEqual(row["value"], "bpm=12")

    def test_flower_event_records_coordinates(self):
        """Catches: x and y being dropped or swapped, which would make spawn
        positions unrecoverable for any spatial analysis."""
        self.logger.log_flower("pick", 7, 640, 480)
        _, _, data = split_header_block(read_rows(self.logger.flower_path))
        row = dict(zip(FLOWER_COLUMNS, data[0]))
        self.assertEqual(row["flower_id"], "7")
        self.assertEqual(row["x"], "640")
        self.assertEqual(row["y"], "480")

    def test_elapsed_seconds_increase_monotonically(self):
        """Catches: a wall-clock source that can jump backwards (NTP correction,
        DST). elapsed_s is what Oxysoft alignment depends on."""
        for i in range(5):
            self.logger.log_main(f"event_{i}")
        _, _, data = split_header_block(read_rows(self.logger.main_path))
        elapsed = [float(r[1]) for r in data]
        self.assertEqual(elapsed, sorted(elapsed))

    def test_rows_are_flushed_immediately(self):
        """Catches: buffered writes losing the tail of a session if the researcher
        force-quits or the machine dies mid-run."""
        self.logger.log_main("session_start")
        _, _, data = split_header_block(read_rows(self.logger.main_path))
        self.assertEqual(len(data), 1)

    def test_commas_in_a_value_do_not_break_the_row(self):
        """Catches: hand-rolled CSV writing. Event values routinely contain commas
        (e.g. 'inhale=1.40,exhale=2.20'), which must be quoted, not split."""
        self.logger.log_main("condition_start", value="inhale=1.40,exhale=2.20,bpm=16.7")
        _, _, data = split_header_block(read_rows(self.logger.main_path))
        self.assertEqual(len(data[0]), len(MAIN_COLUMNS))
        self.assertEqual(data[0][5], "inhale=1.40,exhale=2.20,bpm=16.7")


class TestClose(LoggerTestCase):
    def test_close_is_idempotent(self):
        """Catches: a double-close raising during the finally block in main.py and
        masking the real exception that caused the shutdown."""
        self.logger.close()
        self.logger.close()


if __name__ == "__main__":
    unittest.main()
