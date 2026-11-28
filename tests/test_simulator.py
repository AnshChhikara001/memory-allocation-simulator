"""End-to-end tests of the simulation engine, metrics and analysis output."""
import os
import tempfile
import unittest

from tests.helpers import data, fixture
from memsim import analysis, workload as wlio
from memsim.simulator import Simulator, compare


class TestSimulator(unittest.TestCase):
    def test_classic_fixed_counts(self):
        res = {r.short: r for r in compare(wlio.load(data("classic_fixed.json")))}
        self.assertEqual(res["BF"].allocated, 4)
        self.assertEqual(res["FF"].allocated, 3)
        self.assertEqual(res["WF"].allocated, 3)
        self.assertEqual(res["BF"].final.internal_frag, 433)

    def test_free_of_failed_allocation_is_skipped(self):
        wl = wlio.parse_text("MEMORY 100\nALLOC A 80\nALLOC B 50\nFREE B\nFREE A\n")
        r = Simulator(wl, "first").run()
        self.assertEqual((r.allocated, r.failed, r.skipped_frees), (1, 1, 1))
        self.assertEqual(r.final.free, 100)

    def test_compact_on_fail_recovers(self):
        wl = wlio.parse_text("MEMORY 1000\n" + "".join(f"ALLOC P{i} 200\n" for i in range(5)) +
                             "FREE P1\nFREE P3\nALLOC X 300\n")
        plain = Simulator(wl, "first").run()
        cmp_ = Simulator(wl, "first", compact_on_fail=True).run()
        self.assertEqual(plain.ext_frag_failures, 1)
        self.assertEqual(cmp_.failed, 0)
        self.assertEqual(cmp_.compactions, 1)
        self.assertEqual(cmp_.rows[-1].outcome, "ok+cmp")

    def test_strict_mode_invariants_on_random_workloads(self):
        for seed in range(15):
            wl = wlio.generate(150, 1024, 1, 300, 0.45, seed=seed, unit=8)
            for s in ("first", "best", "worst", "next"):
                with self.subTest(seed=seed, s=s):
                    r = Simulator(wl, s, compact_on_fail=(seed % 2 == 0),
                                  record_maps=False, strict=True).run()
                    self.assertEqual(r.allocated + r.failed, r.requests)

    def test_metrics_are_in_range(self):
        for r in compare(wlio.load(data("random_large.txt")), record_maps=False):
            s = r.summary()
            self.assertTrue(0 <= s["success_rate_pct"] <= 100)
            self.assertTrue(0 <= s["avg_external_frag_pct"] <= 100)
            self.assertTrue(0 <= s["peak_utilisation_pct"] <= 100)

    def test_boundary_exact_fill(self):
        r = Simulator(wlio.load(fixture("boundary_exact.txt")), "best").run()
        self.assertEqual(r.failed, 0)
        self.assertEqual(r.final.free, 0)


class TestAnalysisOutput(unittest.TestCase):
    def test_table_csv_json_traces(self):
        results = compare(wlio.load(data("dynamic_basic.txt")))
        text = analysis.table(results, "t")
        for name in ("First Fit", "Best Fit", "Worst Fit", "Next Fit"):
            self.assertIn(name, text)
        with tempfile.TemporaryDirectory() as d:
            analysis.write_csv(results, os.path.join(d, "a.csv"))
            analysis.write_json(results, os.path.join(d, "a.json"))
            paths = analysis.write_traces(results, d)
            self.assertEqual(len(paths), 4)
            with open(os.path.join(d, "a.csv")) as fh:
                self.assertEqual(len(fh.read().strip().splitlines()), 5)

    def test_best_by_names_winner(self):
        results = compare(wlio.load(data("classic_fixed.json")))
        self.assertEqual(analysis.best_by(results)["most allocations"], "Best Fit")

    def test_benchmark_collects_one_value_per_seed(self):
        stats = analysis.benchmark([1, 2, 3], 40, 512, 8, 96, 0.4)
        self.assertEqual(set(stats), {"First Fit", "Best Fit", "Worst Fit", "Next Fit"})
        for d in stats.values():
            self.assertTrue(all(len(v) == 3 for v in d.values()))
        self.assertIn("+/-", analysis.benchmark_table(stats))

    @unittest.skipUnless(analysis.charts_available(), "matplotlib not installed")
    def test_charts_written(self):
        results = compare(wlio.load(data("dynamic_basic.txt")))
        with tempfile.TemporaryDirectory() as d:
            for fn in (analysis.chart_comparison, analysis.chart_timeline,
                       analysis.chart_memory_maps):
                p = os.path.join(d, fn.__name__ + ".png")
                self.assertTrue(fn(results, p, "t"))
                self.assertGreater(os.path.getsize(p), 1000)


if __name__ == "__main__":
    unittest.main()
