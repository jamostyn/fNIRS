"""Read a task session's log and turn it into timed epochs.

Standard library only: the task uses this to write each session's events file
when it ends, and the analysis uses it to line a session up with an Oxysoft
recording. The session log (<id>_main.csv) is the single source; the events
file is an export of it, so any session -- including ones recorded before this
existed -- can be exported again:

    /usr/local/bin/python3.11 session_log.py data/<id>_main.csv [...]

Epochs come from matched start/end events (condition_start/condition_end,
rest_start/rest_end, nback_block_start/nback_block_end, ...). An epoch whose
end was never logged (the session was quit) runs to the last logged event and
is marked incomplete.
"""

import csv
import os
import re
import statistics
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import timings

# start event -> (end events, how to name the epoch)
PAIRS = {
    "calibration_start": (("calibration_locked",), "condition"),
    "tap_calibration_start": (("tap_calibration_accepted", "tap_calibration_redo"), "condition"),
    "condition_start": (("condition_end",), "condition"),
    "rest_start": (("rest_end",), "rest"),
    "nback_practice_start": (("nback_practice_end",), "nback_practice"),
    "nback_block_start": (("nback_block_end",), "condition"),
    "meditation_start": (("meditation_end",), "meditation"),
    "demographics_start": (("demographics_end",), "demographics"),
    "pause_on": (("pause_off",), "pause"),
}
EVENTS_SUFFIX = "_events.tsv"
EVENTS_COLUMNS = ["onset", "duration", "trial_type", "onset_clock", "block", "complete", "detail"]
KEY_VALUE = re.compile(r"(\w+)=([^,|]*)")


class NotASessionLog(ValueError):
    """The file is not shaped like a task session's _main.csv."""


@dataclass(frozen=True)
class Event:
    elapsed_s: float
    clock: datetime
    event_type: str
    condition: str
    phase: str
    value: str


@dataclass(frozen=True)
class Epoch:
    trial_type: str
    onset_s: float
    duration_s: float
    onset_clock: datetime
    block: int | None = None
    complete: bool = True
    detail: dict = field(default_factory=dict)
    value: str = ""

    @property
    def end_s(self):
        return self.onset_s + self.duration_s


@dataclass(frozen=True)
class Session:
    path: str
    participant_id: str
    header: dict
    events: list
    clock_at_zero: datetime | None  # wall-clock time of elapsed_s = 0; None if no events
    clock_spread_s: float       # how far rows disagree about it (clock adjusted mid-session?)

    @property
    def kind(self):
        """"pilot" or "study". Files from before 2026-12-14 don't say: all are pilots."""
        return self.header.get("session_kind", "pilot")


def read_session(path):
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        rows = list(csv.reader(fh))
    header, data_start = {}, None
    for i, row in enumerate(rows):
        if not row:
            data_start = i + 2  # blank divider, then the column-name row
            break
        if row[0].startswith("# "):
            header[row[0][2:]] = row[1] if len(row) > 1 else ""
    if data_start is None or data_start - 1 >= len(rows) or rows[data_start - 1][:3] != \
            ["timestamp_iso", "elapsed_s", "event_type"]:
        raise NotASessionLog(f"{os.path.basename(path)} is not a session _main.csv")

    events = []
    for row in rows[data_start:]:
        if len(row) < 3:
            continue
        try:
            clock, elapsed = datetime.fromisoformat(row[0]), float(row[1])
        except ValueError:
            continue
        cells = row + [""] * (6 - len(row))
        events.append(Event(elapsed, clock, cells[2], cells[3], cells[4], cells[5]))
    participant_id = header.get("Participant", os.path.basename(path).split("_")[0])
    if not events:  # quit before anything happened: a valid, empty session
        return Session(str(path), participant_id, header, [], None, 0.0)

    # Each row pairs a wall-clock time with seconds since the session began, so
    # every row implies when "0" was. The median is robust to a clock change.
    zeros = [(e.clock - timedelta(seconds=e.elapsed_s)).timestamp() for e in events]
    zero = statistics.median(zeros)
    return Session(
        path=str(path),
        participant_id=participant_id,
        header=header,
        events=events,
        clock_at_zero=datetime.fromtimestamp(zero),
        clock_spread_s=max(zeros) - min(zeros),
    )


def parse_value(value):
    """'block=3' or 'inhale=1.50,exhale=2.50,bpm=15.0' -> dict of strings."""
    return {k: v.strip() for k, v in KEY_VALUE.findall(value or "")}


def epochs(session):
    """Every epoch in the session, in onset order.

    Breathing conditions inside a meditation are dropped as duplicates (the
    meditation epoch covers the same time). Fixation between consecutive 2-back
    blocks of the same test becomes its own epoch.
    """
    if not session.events:
        return []
    found, open_ = [], {}
    last = session.events[-1].elapsed_s
    for e in session.events:
        if e.event_type in PAIRS:
            open_[(e.event_type, e.condition)] = e
            continue
        for start_type, (end_types, naming) in PAIRS.items():
            if e.event_type in end_types and (start_type, e.condition) in open_:
                start = open_.pop((start_type, e.condition))
                kind = e.event_type if start_type == "tap_calibration_start" else None
                found.append(_epoch(session, start, e.elapsed_s, naming, True, kind, e.value))
                break
    for start in open_.values():
        found.append(_epoch(session, start, last, PAIRS[start.event_type][1], False, None))

    found = _drop_conditions_inside_meditation(found)
    found += _fixations(session, found)
    return sorted(found, key=lambda ep: (ep.onset_s, ep.trial_type))


def _epoch(session, start, end_s, naming, complete, end_type, end_value=""):
    # End events carry results the start cannot know (a rest's flower score);
    # the start's values win where both name the same key.
    detail = {**parse_value(end_value), **parse_value(start.value)}
    if naming == "condition":
        trial_type = start.condition
        if end_type == "tap_calibration_redo":
            trial_type += "_redone"
    else:
        trial_type = naming
    if naming == "meditation":
        detail.setdefault("breathing", start.condition)
    block = int(detail["block"]) if detail.get("block", "").isdigit() else None
    return Epoch(trial_type, start.elapsed_s, end_s - start.elapsed_s,
                 session.clock_at_zero + timedelta(seconds=start.elapsed_s),
                 block, complete, detail, start.value)


def _drop_conditions_inside_meditation(found):
    meditations = [m for m in found if m.trial_type == "meditation"]
    breathing = {f"{s}_{t}" for s in timings.SPEEDS for t in timings.TECHNIQUES}

    def inside(ep):
        return ep.trial_type in breathing and any(
            m.onset_s <= ep.onset_s and ep.end_s <= m.end_s + 1e-6 for m in meditations)
    return [ep for ep in found if not inside(ep)]


def _fixations(session, found):
    blocks = sorted((ep for ep in found if ep.trial_type.startswith("nback_")
                     and ep.trial_type != "nback_practice" and ep.block is not None),
                    key=lambda ep: ep.onset_s)
    out = []
    for a, b in zip(blocks, blocks[1:]):
        if a.trial_type == b.trial_type and b.block == a.block + 1 and b.onset_s > a.end_s:
            out.append(Epoch(f"{a.trial_type}_fixation", a.end_s, b.onset_s - a.end_s,
                             session.clock_at_zero + timedelta(seconds=a.end_s), a.block))
    return out


def read_table(path):
    """An extra session table such as <id>_nback.csv, as a list of dicts."""
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        rows = list(csv.reader(fh))
    try:
        start = next(i for i, r in enumerate(rows) if not r) + 1
    except StopIteration:
        raise NotASessionLog(f"{os.path.basename(path)} has no blank divider") from None
    columns = rows[start]
    return [dict(zip(columns, r)) for r in rows[start + 1:] if r]


def events_path(main_path):
    return main_path[:-len("_main.csv")] + EVENTS_SUFFIX if main_path.endswith("_main.csv") \
        else os.path.splitext(main_path)[0] + EVENTS_SUFFIX


def write_events(main_path):
    """Write <id>_events.tsv beside the session log; returns its path.

    BIDS-style: onset and duration in seconds from the session's start, a
    trial_type, plus the wall-clock onset that fNIRS alignment needs.
    """
    session = read_session(main_path)
    path = events_path(main_path)
    with open(path, "w", newline="") as fh:
        writer = csv.writer(fh, delimiter="\t")
        writer.writerow(EVENTS_COLUMNS)
        for ep in epochs(session):
            writer.writerow([f"{ep.onset_s:.3f}", f"{ep.duration_s:.3f}", ep.trial_type,
                             ep.onset_clock.isoformat(timespec="milliseconds"),
                             "n/a" if ep.block is None else ep.block,
                             "yes" if ep.complete else "no", ep.value or "n/a"])
    return path


def export_events_quietly(main_path):
    """write_events for use at session shutdown: never raises, reports on stderr.
    A failed export must not mask the real reason a session ended."""
    try:
        return write_events(main_path)
    except Exception as err:  # noqa: BLE001 -- shutdown path; the log itself is intact
        print(f"Could not write the events file for {main_path}: {err}", file=sys.stderr)
        return None


def main(argv):
    if not argv:
        print("Usage: python session_log.py <session_main.csv> [...]", file=sys.stderr)
        return 2
    status = 0
    for path in argv:
        try:
            print(write_events(path))
        except (OSError, NotASessionLog) as err:
            print(f"{path}: {err}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
