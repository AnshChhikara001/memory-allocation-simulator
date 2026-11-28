"""Memory manager behaviour: split, coalesce, compaction, fragmentation, boundaries."""
import unittest

from tests.helpers import data  # noqa: F401
from memsim.errors import (DuplicateProcessError, InvalidInputError,
                           UnknownProcessError)
from memsim.fragmentation import is_external_frag_failure
from memsim.memory import DynamicMemory, FixedPartitionMemory


class TestDynamic(unittest.TestCase):
    def setUp(self):
        self.mem = DynamicMemory(1000, "first")

    def tearDown(self):
        self.mem.check_invariants()

    def test_split_creates_leftover_hole(self):
        self.mem.allocate("A", 300)
        self.assertEqual([(b.start, b.size, b.pid) for b in self.mem.blocks],
                         [(0, 300, "A"), (300, 700, None)])

    def test_exact_fill_leaves_no_hole(self):
        r = self.mem.allocate("A", 1000)
        self.assertTrue(r.success)
        self.assertEqual(self.mem.stats().holes, 0)
        self.assertEqual(self.mem.stats().external_frag_pct, 0.0)

    def test_one_kb_over_capacity_fails(self):
        r = self.mem.allocate("A", 1001)
        self.assertFalse(r.success)
        self.assertFalse(r.external_frag_failure)

    def test_minimum_request(self):
        self.assertTrue(self.mem.allocate("A", 1).success)

    def test_coalesce_with_both_neighbours(self):
        for p in "ABC":
            self.mem.allocate(p, 100)
        self.mem.free("A")
        self.mem.free("C")                 # C merges with tail hole
        self.mem.free("B")                 # B merges with A-hole and C-hole
        self.assertEqual(len(self.mem.blocks), 1)
        self.assertTrue(self.mem.blocks[0].is_free)

    def test_external_fragmentation_detected(self):
        for p in "ABCDE":
            self.mem.allocate(p, 200)
        self.mem.free("B")
        self.mem.free("D")                 # two 200 KB holes, 400 KB free
        r = self.mem.allocate("X", 300)
        self.assertFalse(r.success)
        self.assertTrue(r.external_frag_failure)
        self.assertEqual(self.mem.stats().external_frag_pct, 50.0)

    def test_compaction_merges_holes_and_keeps_data(self):
        for p in "ABCDE":
            self.mem.allocate(p, 200)
        self.mem.free("B")
        self.mem.free("D")
        moved = self.mem.compact()
        self.assertEqual(moved, 400)       # C and E moved down
        self.assertEqual(self.mem.stats().holes, 1)
        self.assertEqual(self.mem.stats().largest_hole, 400)
        self.assertEqual(sorted(self.mem.processes()), ["A", "C", "E"])
        self.assertTrue(self.mem.allocate("X", 300).success)

    def test_compaction_on_empty_and_full_memory(self):
        self.assertEqual(self.mem.compact(), 0)
        self.mem.allocate("A", 1000)
        self.assertEqual(self.mem.compact(), 0)

    def test_allocation_unit_gives_internal_fragmentation(self):
        mem = DynamicMemory(1024, "first", unit=64)
        r = mem.allocate("A", 65)
        self.assertEqual(r.allocated, 128)
        self.assertEqual(mem.stats().internal_frag, 63)

    def test_duplicate_pid_rejected(self):
        self.mem.allocate("A", 10)
        with self.assertRaises(DuplicateProcessError):
            self.mem.allocate("A", 10)

    def test_free_unknown_pid(self):
        with self.assertRaises(UnknownProcessError):
            self.mem.free("ghost")

    def test_double_free(self):
        self.mem.allocate("A", 10)
        self.mem.free("A")
        with self.assertRaises(UnknownProcessError):
            self.mem.free("A")

    def test_pid_can_be_reused_after_free(self):
        self.mem.allocate("A", 10)
        self.mem.free("A")
        self.assertTrue(self.mem.allocate("A", 20).success)

    def test_reset(self):
        self.mem.allocate("A", 500)
        self.mem.reset()
        self.assertEqual(self.mem.stats().free, 1000)


class TestInvalidSizes(unittest.TestCase):
    def test_bad_requests(self):
        mem = DynamicMemory(100)
        for bad in (0, -5, "abc", "12.5", 3.7, True, None, ""):
            with self.subTest(bad=bad), self.assertRaises(InvalidInputError):
                mem.allocate("P", bad)

    def test_bad_pids(self):
        mem = DynamicMemory(100)
        for bad in ("", "has space", "x" * 17, None, 42, "p$"):
            with self.subTest(bad=bad), self.assertRaises(InvalidInputError):
                mem.allocate(bad, 10)

    def test_bad_memory_and_unit(self):
        for total, unit in ((0, 1), (-1, 1), ("big", 1), (100, 0), (100, 200)):
            with self.subTest(total=total, unit=unit), self.assertRaises(InvalidInputError):
                DynamicMemory(total, "first", unit)

    def test_numeric_strings_are_accepted(self):
        mem = DynamicMemory("1024", "best", " 4 ")
        self.assertEqual(mem.allocate("P1", "100").allocated, 100)


class TestFixed(unittest.TestCase):
    def test_whole_partition_given(self):
        mem = FixedPartitionMemory([100, 200], "first")
        r = mem.allocate("A", 150)
        self.assertEqual((r.start, r.allocated), (100, 200))
        self.assertEqual(mem.stats().internal_frag, 50)
        mem.check_invariants()

    def test_partitions_are_never_merged(self):
        mem = FixedPartitionMemory([100, 100], "first")
        self.assertFalse(mem.allocate("A", 150).success)
        self.assertTrue(is_external_frag_failure(mem.blocks, 150))

    def test_free_keeps_partition(self):
        mem = FixedPartitionMemory([100, 100], "first")
        mem.allocate("A", 10)
        mem.free("A")
        self.assertEqual(len(mem.blocks), 2)

    def test_compaction_not_supported(self):
        with self.assertRaises(InvalidInputError):
            FixedPartitionMemory([100]).compact()

    def test_bad_partitions(self):
        for bad in ([], [0], [100, -1], "100", None):
            with self.subTest(bad=bad), self.assertRaises((InvalidInputError, TypeError)):
                FixedPartitionMemory(bad)


if __name__ == "__main__":
    unittest.main()
