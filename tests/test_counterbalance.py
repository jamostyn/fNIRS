"""Contracts for trial-order construction.

The order returned here IS the experiment protocol. A silent change to it
mis-assigns conditions for every participant run after the change, and the
CSV would still look well-formed -- nothing downstream would catch it.
"""

import unittest

from counterbalance import build_order, order_to_str

ALL_COMBOS = [
    (rf, sf, uf)
    for rf in (False, True)
    for sf in (False, True)
    for uf in (False, True)
]


def conditions(order):
    return [t for t in order if t["type"] == "condition"]


def rests(order):
    return [t for t in order if t["type"] == "rest"]


class TestTrialCounts(unittest.TestCase):
    def test_every_combo_has_exactly_four_conditions(self):
        """Catches: a loop bound or block-duplication bug that drops or repeats a
        condition, leaving a participant with 3 or 5 breathing trials."""
        for rf, sf, uf in ALL_COMBOS:
            with self.subTest(rest_first=rf, slow_first=sf, ujjayi_first=uf):
                self.assertEqual(len(conditions(build_order(rf, sf, uf))), 4)

    def test_all_four_conditions_are_distinct(self):
        """Catches: a wiring bug that runs e.g. slow_ujjayi twice and never runs
        slow_regular, which would destroy the within-subject design."""
        expected = {
            ("normal", "regular"),
            ("normal", "ujjayi"),
            ("slow", "regular"),
            ("slow", "ujjayi"),
        }
        for rf, sf, uf in ALL_COMBOS:
            with self.subTest(rest_first=rf, slow_first=sf, ujjayi_first=uf):
                got = {(c["speed"], c["technique"]) for c in conditions(build_order(rf, sf, uf))}
                self.assertEqual(got, expected)

    def test_rest_count_depends_on_rest_first(self):
        """Catches: an off-by-one in rest placement. rest_first must add a leading
        rest (4 total) and must NOT also add a trailing one (that would be 5, and
        would extend every session by 3 minutes)."""
        for sf, uf in [(a, b) for a in (False, True) for b in (False, True)]:
            with self.subTest(slow_first=sf, ujjayi_first=uf):
                self.assertEqual(len(rests(build_order(False, sf, uf))), 3)
                self.assertEqual(len(rests(build_order(True, sf, uf))), 4)

    def test_rest_first_never_ends_on_rest(self):
        """Catches: a trailing rest sneaking in. Design decision (a) was
        R-C-R-C-R-C-R-C: opening rest, no closing rest."""
        for sf, uf in [(a, b) for a in (False, True) for b in (False, True)]:
            with self.subTest(slow_first=sf, ujjayi_first=uf):
                order = build_order(True, sf, uf)
                self.assertEqual(order[0]["type"], "rest")
                self.assertEqual(order[-1]["type"], "condition")


class TestBlockStructure(unittest.TestCase):
    def test_speed_blocks_are_contiguous(self):
        """Catches: interleaving of speeds (e.g. normal, slow, normal, slow). Both
        normal conditions must run together, then both slow -- the blocked design
        the researcher specified."""
        for rf, sf, uf in ALL_COMBOS:
            with self.subTest(rest_first=rf, slow_first=sf, ujjayi_first=uf):
                speeds = [c["speed"] for c in conditions(build_order(rf, sf, uf))]
                self.assertIn(speeds, (["normal"] * 2 + ["slow"] * 2,
                                       ["slow"] * 2 + ["normal"] * 2))

    def test_slow_first_controls_which_block_leads(self):
        """Catches: an inverted boolean. slow_first=True must start with slow."""
        for rf, uf in [(a, b) for a in (False, True) for b in (False, True)]:
            with self.subTest(rest_first=rf, ujjayi_first=uf):
                self.assertEqual(conditions(build_order(rf, True, uf))[0]["speed"], "slow")
                self.assertEqual(conditions(build_order(rf, False, uf))[0]["speed"], "normal")

    def test_technique_alternates_within_every_block(self):
        """Catches: two same-technique conditions back to back. the researcher specified
        technique always alternates; it never repeats inside a speed block."""
        for rf, sf, uf in ALL_COMBOS:
            with self.subTest(rest_first=rf, slow_first=sf, ujjayi_first=uf):
                techs = [c["technique"] for c in conditions(build_order(rf, sf, uf))]
                self.assertNotEqual(techs[0], techs[1])
                self.assertNotEqual(techs[2], techs[3])

    def test_ujjayi_first_applies_to_both_blocks_identically(self):
        """Catches: independent per-block technique ordering. the researcher explicitly
        rejected that design -- one ujjayi_first decision governs both blocks."""
        for rf, sf in [(a, b) for a in (False, True) for b in (False, True)]:
            with self.subTest(rest_first=rf, slow_first=sf):
                techs = [c["technique"] for c in conditions(build_order(rf, sf, True))]
                self.assertEqual(techs, ["ujjayi", "regular", "ujjayi", "regular"])
                techs = [c["technique"] for c in conditions(build_order(rf, sf, False))]
                self.assertEqual(techs, ["regular", "ujjayi", "regular", "ujjayi"])


class TestNoAdjacentConditions(unittest.TestCase):
    def test_conditions_are_always_separated_by_rest(self):
        """Catches: a missing rest between conditions, which would run two 3-min
        breathing trials back to back with no washout -- contaminating the fNIRS
        signal for the second one."""
        for rf, sf, uf in ALL_COMBOS:
            with self.subTest(rest_first=rf, slow_first=sf, ujjayi_first=uf):
                types = [t["type"] for t in build_order(rf, sf, uf)]
                for i in range(len(types) - 1):
                    self.assertFalse(
                        types[i] == "condition" and types[i + 1] == "condition",
                        msg=f"adjacent conditions at index {i}: {types}",
                    )


class TestOrderToStr(unittest.TestCase):
    def test_all_eight_orderings_are_unique_strings(self):
        """Catches: two different counterbalance settings producing the same
        protocol, which would mean the setup menu has redundant options and
        counterbalancing is not actually balanced."""
        strs = {order_to_str(build_order(*c)) for c in ALL_COMBOS}
        self.assertEqual(len(strs), 8)

    def test_string_labels_every_trial(self):
        """Catches: order_to_str silently dropping trials, which is what gets
        written to the CSV header as the authoritative record of what was run."""
        for rf, sf, uf in ALL_COMBOS:
            with self.subTest(rest_first=rf, slow_first=sf, ujjayi_first=uf):
                order = build_order(rf, sf, uf)
                self.assertEqual(len(order_to_str(order).split(" -> ")), len(order))


if __name__ == "__main__":
    unittest.main()
