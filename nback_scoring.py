"""n-back scoring: pure functions, standard library only. The rules do not
depend on the level: a trial's target flag already says what was correct.

Shared by the task (nback.py, which runs the trials) and the analysis
(integrating n-back results with fNIRS), so the scoring rules have one home.
The layer rule keeps pygame out of the analysis, which is why this is not in
nback.py.
"""

import statistics

MATCH, NONMATCH = "match", "nonmatch"


def is_correct(is_target, response):
    return response == (MATCH if is_target else NONMATCH)


def dprime(hits, targets, false_alarms, nontargets):
    """Sensitivity with the log-linear correction (add 0.5 to each count, 1 to
    each total), so a perfect score gives a finite value instead of infinity."""
    z = statistics.NormalDist().inv_cdf
    hit_rate = (hits + 0.5) / (targets + 1)
    fa_rate = (false_alarms + 0.5) / (nontargets + 1)
    return z(hit_rate) - z(fa_rate)


def record_from_row(row):
    """A trial record back from a row of <id>_nback.csv, where the task wrote
    booleans as True/False and missing values as empty cells. Raises
    ValueError on a row the task could not have written."""
    def flag(name):
        if row[name] not in ("True", "False"):
            raise ValueError(f"{name}={row[name]!r} is not True/False")
        return row[name] == "True"
    response = row["response"] or None
    if response not in (None, MATCH, NONMATCH):
        raise ValueError(f"response={response!r}")
    return {"test": row["test"], "block": int(row["block"]), "trial": int(row["trial"]),
            "n": int(row["n"]),
            "is_target": flag("is_target"), "response": response, "correct": flag("correct"),
            "rt_ms": float(row["rt_ms"]) if row["rt_ms"] else None, "paused": flag("paused")}


def summarize(trials):
    """Scores for a list of trial records. Trials interrupted by a pause are
    excluded (their timing is meaningless); no-response trials count as wrong
    and are reported separately as omissions."""
    used = [t for t in trials if not t["paused"]]
    targets = [t for t in used if t["is_target"]]
    nontargets = [t for t in used if not t["is_target"]]
    hits = sum(t["response"] == MATCH for t in targets)
    false_alarms = sum(t["response"] == MATCH for t in nontargets)
    correct_rts = [t["rt_ms"] for t in used if t["correct"] and t["rt_ms"] is not None]
    return {
        "trials": len(used),
        "excluded_paused": len(trials) - len(used),
        "hits": hits,
        "misses": len(targets) - hits,
        "false_alarms": false_alarms,
        "correct_rejections": sum(t["response"] == NONMATCH for t in nontargets),
        "omissions": sum(t["response"] is None for t in used),
        "hit_rate": hits / len(targets) if targets else None,
        "false_alarm_rate": false_alarms / len(nontargets) if nontargets else None,
        "dprime": dprime(hits, len(targets), false_alarms, len(nontargets)),
        "accuracy": sum(t["correct"] for t in used) / len(used) if used else None,
        "mean_rt_correct_ms": statistics.fmean(correct_rts) if correct_rts else None,
    }


def format_summary(label, s):
    def f(v, spec):
        return "" if v is None else format(v, spec)
    return (f"test={label},trials={s['trials']},excluded_paused={s['excluded_paused']},"
            f"hits={s['hits']},misses={s['misses']},false_alarms={s['false_alarms']},"
            f"correct_rejections={s['correct_rejections']},omissions={s['omissions']},"
            f"hit_rate={f(s['hit_rate'], '.3f')},false_alarm_rate={f(s['false_alarm_rate'], '.3f')},"
            f"dprime={s['dprime']:.3f},accuracy={f(s['accuracy'], '.3f')},"
            f"mean_rt_correct_ms={f(s['mean_rt_correct_ms'], '.1f')}")
