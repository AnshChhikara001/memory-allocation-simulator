"""Valid-input tests: each strategy picks the hole the textbook says it should."""
import unittest

from tests.helpers import data  # noqa: F401  (sets sys.path)
from memsim.errors import InvalidInputError
from memsim.memory import DynamicMemory, FixedPartitionMemory
from memsim.models import Block
from memsim.strategies import get_strategy

PARTS = [100, 500, 200, 300, 600]
PROCS = [("P1", 212), ("P2", 417), ("P3", 112), ("P4", 426)]


def holes(*sizes):
    """Block list with free holes of the given sizes separated by 10 KB used blocks."""
    blocks, addr = [], 0
    for i, s in enumerate(sizes):
        blocks.append(Block(addr, s))
        addr += s
        blocks.append(Block(addr, 10, f"X{i}", 10))
        addr += 10
    return blocks


class TestChoose(unittest.TestCase):
    def test_first_fit_takes_lowest_address(self):
        idx, _ = get_strategy("first").choose(holes(50, 300, 200, 400), 150)
        self.assertEqual(idx, 2)          # the 300 KB hole (index 2 in block list)

    def test_best_fit_takes_smallest_fitting(self):
        idx, _ = get_strategy("best").choose(holes(50, 300, 200, 400), 150)
        self.assertEqual(idx, 4)          # the 200 KB hole

    def test_worst_fit_takes_largest(self):
        idx, _ = get_strategy("worst").choose(holes(50, 300, 200, 400), 150)
        self.assertEqual(idx, 6)          # the 400 KB hole

    def test_best_fit_exact_match_stops_early(self):
        idx, examined = get_strategy("best").choose(holes(150, 150, 400), 150)
        self.assertEqual((idx, examined), (0, 1))

    def test_ties_go_to_lowest_address(self):
        self.assertEqual(get_strategy("best").choose(holes(200, 200), 100)[0], 0)
        self.assertEqual(get_strategy("worst").choose(holes(200, 200), 100)[0], 0)

    def test_no_hole_returns_none(self):
        for s in ("first", "best", "worst", "next"):
            idx, examined = get_strategy(s).choose(holes(50, 60), 100)
            self.assertIsNone(idx, s)
            self.assertEqual(examined, 2, s)

    def test_next_fit_resumes_after_last_allocation(self):
        mem = DynamicMemory(1000, "next")
        mem.allocate("A", 100)
        mem.allocate("B", 100)
        mem.free("A")                      # hole at 0..100
        r = mem.allocate("C", 50)          # next fit continues at the top
        self.assertEqual(r.start, 200)
        ff = DynamicMemory(1000, "first")
        ff.allocate("A", 100); ff.allocate("B", 100); ff.free("A")
        self.assertEqual(ff.allocate("C", 50).start, 0)

    def test_next_fit_wraps_around(self):
        mem = DynamicMemory(300, "next")
        mem.allocate("A", 100); mem.allocate("B", 100); mem.allocate("C", 100)
        mem.free("A")
        self.assertEqual(mem.allocate("D", 100).start, 0)

    def test_aliases(self):
        for alias, name in [("FF", "First Fit"), ("bf", "Best Fit"),
                            ("worst-fit", "Worst Fit"), ("NF", "Next Fit")]:
            self.assertEqual(get_strategy(alias).name, name)

    def test_unknown_strategy(self):
        for bad in ("", "  ", "buddy", None, 3):
            with self.assertRaises(InvalidInputError):
                get_strategy(bad)


class TestTextbookFixed(unittest.TestCase):
    """Silberschatz exercise, fixed partitions (no splitting)."""

    def place(self, strategy):
        mem = FixedPartitionMemory(PARTS, strategy)
        return [mem.allocate(p, s) for p, s in PROCS], mem

    def test_first_fit(self):
        res, _ = self.place("first")
        self.assertEqual([r.allocated for r in res[:3]], [500, 600, 200])
        self.assertFalse(res[3].success)

    def test_best_fit_places_all(self):
        res, mem = self.place("best")
        self.assertEqual([r.allocated for r in res], [300, 500, 200, 600])
        self.assertEqual(mem.stats().internal_frag, 88 + 83 + 88 + 174)

    def test_worst_fit(self):
        res, _ = self.place("worst")
        self.assertEqual([r.allocated for r in res[:3]], [600, 500, 300])
        self.assertFalse(res[3].success)


class TestTextbookDynamic(unittest.TestCase):
    """Same exercise with variable partitions: holes are split."""

    def place(self, strategy):
        # Holes 100,500,200,300,600 separated by 1 KB OS blocks.
        mem = DynamicMemory(1704, strategy)
        for i, s in enumerate(PARTS):
            mem.allocate(f"H{i}", s)
            if i < 4:
                mem.allocate(f"K{i}", 1)
        for i in range(5):
            mem.free(f"H{i}")
        return [mem.allocate(p, s) for p, s in PROCS], mem

    def test_first_fit(self):
        res, mem = self.place("first")
        self.assertEqual([r.start for r in res[:3]], [101, 1104, 313])
        self.assertFalse(res[3].success)

    def test_best_fit(self):
        res, _ = self.place("best")
        self.assertTrue(all(r.success for r in res))
        self.assertEqual([r.start for r in res], [803, 101, 602, 1104])

    def test_worst_fit(self):
        res, _ = self.place("worst")
        self.assertEqual([r.start for r in res[:3]], [1104, 101, 1316])
        self.assertFalse(res[3].success)


if __name__ == "__main__":
    unittest.main()
