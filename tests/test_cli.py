"""CLI and menu tests: exit codes and graceful handling of bad input."""
import io
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tests.helpers import ROOT, data, fixture
import main


class TestCLI(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(ROOT, "main.py"), *args],
                              capture_output=True, text=True, cwd=ROOT, timeout=120,
                              env={**os.environ})

    def test_classic(self):
        p = self.run_cli("classic")
        self.assertEqual(p.returncode, 0)
        self.assertIn("Best Fit", p.stdout)

    def test_bad_file_gives_exit_code_2(self):
        p = self.run_cli("run", "-f", fixture("invalid_negative.txt"))
        self.assertEqual(p.returncode, 2)
        self.assertIn("greater than 0", p.stderr)

    def test_bad_strategy_gives_exit_code_2(self):
        p = self.run_cli("run", "-f", data("dynamic_basic.txt"), "-s", "buddy")
        self.assertEqual(p.returncode, 2)
        self.assertIn("unknown strategy", p.stderr)

    def test_missing_file(self):
        self.assertEqual(self.run_cli("compare", "-f", "nope.txt").returncode, 2)


class TestMenu(unittest.TestCase):
    def drive(self, answers):
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=answers), redirect_stdout(out):
            rc = main.menu()
        return rc, out.getvalue()

    def test_invalid_option_then_exit(self):
        rc, out = self.drive(["42", "abc", "0"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.count("Invalid option"), 2)

    def test_manual_mode_recovers_from_errors(self):
        rc, out = self.drive(["5", "d", "best", "100", "1",
                              "a P1 50", "a P1 10", "a P2 -3", "f ghost", "zzz",
                              "a P2 60", "c", "q", "0"])
        self.assertEqual(rc, 0)
        self.assertIn("already holds memory", out)
        self.assertIn("greater than 0", out)
        self.assertIn("does not hold any memory", out)
        self.assertIn("unknown command", out)
        self.assertIn("NOT allocated", out)

    def test_ctrl_d_exits_cleanly(self):
        rc, out = self.drive(EOFError())
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
