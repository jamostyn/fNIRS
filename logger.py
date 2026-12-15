"""A session's CSV files, one row per event, saved the moment it happens.

Pilot sessions write straight to files that stay open; study sessions write
through session_files.py, which survives losing the study folder.
"""

import csv
import os
import time
from datetime import datetime

from session_files import SessionFiles


class Logger:
    def __init__(self, participant_id, config_snapshot, output_dir="data", rescue_root=None):
        """rescue_root: where the session goes on if output_dir is lost (study
        sessions; output_dir must then exist). None: a pilot or test run."""
        self.participant_id = participant_id
        self._dir = output_dir
        self._safe = SessionFiles(output_dir, rescue_root) if rescue_root else None
        self._loss_logged = False
        if not self._safe:
            os.makedirs(output_dir, exist_ok=True)
        self.session_start = time.monotonic()
        self._tables = []

        self.main_file = self._open("main")
        self.main_writer = csv.writer(self.main_file)
        self.main_writer.writerow(["# Participant", participant_id])
        for key, value in config_snapshot.items():
            self.main_writer.writerow([f"# {key}", value])
        self.main_writer.writerow([])
        self.main_writer.writerow(
            ["timestamp_iso", "elapsed_s", "event_type", "condition", "phase", "value"]
        )
        self.main_file.flush()

        self.flower_file = self._open("flowers")
        self.flower_writer = csv.writer(self.flower_file)
        self.flower_writer.writerow(["# Participant", participant_id])
        self.flower_writer.writerow([])
        self.flower_writer.writerow(
            ["timestamp_iso", "elapsed_s", "event_type", "flower_id", "x", "y"]
        )
        self.flower_file.flush()

    def _open(self, suffix):
        """A new file of this session. One that is already there is refused, never
        written over: it could be another participant's only copy."""
        if self._safe:
            return self._safe.open(f"{self.participant_id}_{suffix}.csv")
        return open(self._path(suffix), "x", newline="", encoding="utf-8")

    def _path(self, suffix):
        name = f"{self.participant_id}_{suffix}.csv"
        return self._safe.path(name) if self._safe else os.path.join(self._dir, name)

    @property
    def main_path(self):
        return self._path("main")

    @property
    def flower_path(self):
        return self._path("flowers")

    @property
    def moved_to(self):
        """The rescue folder this session had to go to, or None."""
        return self._safe.moved_to if self._safe else None

    def open_table(self, suffix, columns):
        """An extra CSV, <id>_<suffix>.csv, sharing this session's clock.

        Each row is prefixed with the same timestamp_iso and elapsed_s as the
        main file, so rows line up across files. Flushed per row, like the rest.
        """
        table = Table(self._open(suffix), self._path(suffix), self.participant_id, columns,
                      self.session_start)
        self._tables.append(table)
        return table

    def log_main(self, event_type, condition="", phase="", value=""):
        ts = datetime.now().isoformat()
        elapsed = time.monotonic() - self.session_start
        self.main_writer.writerow(
            [ts, f"{elapsed:.3f}", event_type, condition, phase, value]
        )
        self.main_file.flush()
        if self.moved_to and not self._loss_logged:
            self._loss_logged = True   # marks the whole copy apart from the broken-off one
            self.log_main("study_folder_lost")

    def log_flower(self, event_type, flower_id, x, y):
        ts = datetime.now().isoformat()
        elapsed = time.monotonic() - self.session_start
        self.flower_writer.writerow(
            [ts, f"{elapsed:.3f}", event_type, flower_id, x, y]
        )
        self.flower_file.flush()

    def close(self):
        """Close the files; for a study session also make sure every row is on the
        disk (raises OSError if it can be saved nowhere at all)."""
        for table in self._tables:
            table.close()
        try:
            self.main_file.close()
        except Exception:
            pass
        try:
            self.flower_file.close()
        except Exception:
            pass
        if self._safe:
            self._safe.check()


class Table:
    """One extra CSV with its own columns, opened by Logger.open_table."""

    def __init__(self, file, path, participant_id, columns, session_start):
        self.path = path
        self.columns = list(columns)
        self._start = session_start
        self._file = file
        self._writer = csv.writer(self._file)
        self._writer.writerow(["# Participant", participant_id])
        self._writer.writerow([])
        self._writer.writerow(["timestamp_iso", "elapsed_s"] + self.columns)
        self._file.flush()

    def write(self, **fields):
        unknown = set(fields) - set(self.columns)
        if unknown:
            raise KeyError(f"{os.path.basename(self.path)} has no column(s) {sorted(unknown)}")
        ts = datetime.now().isoformat()
        elapsed = time.monotonic() - self._start
        self._writer.writerow([ts, f"{elapsed:.3f}"] + [fields.get(c, "") for c in self.columns])
        self._file.flush()

    def close(self):
        try:
            self._file.close()
        except Exception:
            pass
