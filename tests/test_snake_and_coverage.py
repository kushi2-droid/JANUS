"""Tests for v0.2-08 (coverage harness) and v0.2-09 (Terminal Snake game)."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from compiler.cli import _compile_c_to_exe, compile_to_c
from compiler.coverage import run_coverage

ROOT = Path(__file__).resolve().parent.parent
SNAKE_JN = ROOT / "games" / "snake.jn"


class TestSnakeAndCoverage(unittest.TestCase):
    def test_passing_snake_compiles_runs_headless_with_zero_leaks(self) -> None:
        source = SNAKE_JN.read_text(encoding="utf-8")
        c_code = compile_to_c(source, str(SNAKE_JN))
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("snake.exe" if os.name == "nt" else "snake")
            _compile_c_to_exe(c_code, exe, check_leaks=True)
            # Without input, snake moves right from x=12 to wall x=23 in 11 ticks (~1.3s),
            # then exits cleanly with term_restore() and zero ARC leaks.
            res = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("Game Over! Final Score:", res.stdout)

    def test_passing_coverage_harness_runs_real_tasks(self) -> None:
        results, passed_total = run_coverage(check_leaks=True)
        self.assertGreaterEqual(len(results), 6)
        failures = [r for r in results if not r.passed]
        self.assertEqual(failures, [], f"coverage failures: {failures}")
        self.assertEqual(passed_total, len(results))


if __name__ == "__main__":
    unittest.main()
