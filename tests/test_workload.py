"""Parsing tests: valid datasets load, invalid files fail with clear errors."""
import os
import tempfile
import unittest

from tests.helpers import DATA, fixture
from memsim import workload as wlio
from memsim.errors import SimulatorError, TraceParseError


class TestValidFiles(unittest.TestCase):
    def test_every_dataset_loads(self):
        files = [f for f in os.listdir(DATA) if f.endswith((".txt", ".json"))]
        self.assertGreaterEqual(len(files), 5)
        for f in files:
            with self.subTest(f=f):
                wl = wlio.load(os.path.join(DATA, f))
                self.assertGreater(len(wl.events), 0)

    def test_comments_blank_lines_and_case(self):
        wl = wlio.parse_text("# c\n\nmemory 100  # total\nalloc p1 10\nfree p1\ncompact\n")
        self.assertEqual([str(e) for e in wl.events], ["ALLOC p1 10", "FREE p1", "COMPACT"])

    def test_json_processes_shorthand(self):
        wl = wlio.parse_json('{"mode":"fixed","partitions":[10,20],'
                             '"processes":[{"pid":"A","size":5}]}')
        self.assertEqual(wl.mode, "fixed")
        self.assertEqual(wl.alloc_count, 1)

    def test_round_trip(self):
        wl = wlio.generate(30, 512, 8, 64, 0.4, seed=3)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "w.txt")
            wlio.save(wl, p)
            again = wlio.load(p)
        self.assertEqual([str(e) for e in wl.events], [str(e) for e in again.events])

    def test_generator_is_deterministic(self):
        a = wlio.generate(50, seed=1)
        b = wlio.generate(50, seed=1)
        c = wlio.generate(50, seed=2)
        self.assertEqual([str(e) for e in a.events], [str(e) for e in b.events])
        self.assertNotEqual([str(e) for e in a.events], [str(e) for e in c.events])

    def test_boundary_exact_file(self):
        wl = wlio.load(fixture("boundary_exact.txt"))
        self.assertEqual(wl.memory, 1024)


class TestInvalidFiles(unittest.TestCase):
    CASES = {
        "invalid_negative.txt": "greater than 0",
        "invalid_duplicate.txt": "allocated twice",
        "invalid_command.txt": "unknown command",
        "invalid_free_before_alloc.txt": "before ALLOC",
        "invalid_both_modes.txt": "not both",
        "invalid_empty.txt": "MEMORY",
        "invalid_json.json": "invalid JSON",
        "invalid_fixed_compact.txt": "COMPACT is not allowed",
        "invalid_float.txt": "integer",
    }

    def test_each_invalid_file(self):
        for name, msg in self.CASES.items():
            with self.subTest(name=name):
                with self.assertRaises(TraceParseError) as ctx:
                    wlio.load(fixture(name))
                self.assertIn(msg, str(ctx.exception))

    def test_error_reports_line_number(self):
        with self.assertRaises(TraceParseError) as ctx:
            wlio.load(fixture("invalid_command.txt"))
        self.assertEqual(ctx.exception.line_no, 2)

    def test_missing_file(self):
        with self.assertRaises(SimulatorError):
            wlio.load("no/such/file.txt")

    def test_wrong_arg_counts(self):
        for text in ("MEMORY\n", "MEMORY 1 2\n", "MEMORY 10\nALLOC P1\n",
                     "MEMORY 10\nFREE\n", "MEMORY 10\nALLOC P1 5\nCOMPACT now\n"):
            with self.subTest(text=text), self.assertRaises(TraceParseError):
                wlio.parse_text(text)

    def test_unit_larger_than_memory(self):
        with self.assertRaises(SimulatorError):
            wlio.parse_text("MEMORY 10\nUNIT 20\nALLOC A 1\n")

    def test_bad_json_shapes(self):
        for text in ('[]', '{"mode":"paged","memory":10,"events":[["ALLOC","A",1]]}',
                     '{"memory":10,"events":[["ALLOC","A"]]}',
                     '{"memory":10,"events":["ALLOC A 1"]}',
                     '{"mode":"fixed","partitions":[],"events":[["ALLOC","A",1]]}'):
            with self.subTest(text=text), self.assertRaises(TraceParseError):
                wlio.parse_json(text)

    def test_generator_rejects_bad_ranges(self):
        for kwargs in ({"min_size": 100, "max_size": 10}, {"free_prob": 1.0},
                       {"n_alloc": 0}, {"memory": -1}, {"max_size": 5000}):
            with self.subTest(kwargs=kwargs), self.assertRaises(SimulatorError):
                wlio.generate(**kwargs)


if __name__ == "__main__":
    unittest.main()
