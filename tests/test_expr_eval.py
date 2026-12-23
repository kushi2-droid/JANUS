"""Tests for v0.3-09: Expression evaluator milestone (examples/expr_eval.jn)."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from compiler.cli import _compile_c_to_exe, compile_to_c

ROOT = Path(__file__).resolve().parent.parent
EXPR_EVAL = ROOT / "examples" / "expr_eval.jn"


class TestExprEvalMilestone(unittest.TestCase):
    def test_passing_expr_eval_and_zero_leaks(self) -> None:
        src = EXPR_EVAL.read_text(encoding="utf-8")
        c_code = compile_to_c(src, str(EXPR_EVAL))
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("expr_eval.exe" if os.name == "nt" else "expr_eval")
            _compile_c_to_exe(c_code, exe, check_leaks=True)
            res = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(
                res.stdout.splitlines(),
                [
                    "2 + 3 * 4 = 14",
                    "(2 + 3) * 4 = 20",
                    "-1.5 + 4.5 * 2 = 7.5",
                    "10 / (2 + 3) = 2",
                    "10 / 0 -> error: division by zero",
                    "(1 + 2 -> error: mismatched parentheses: expected ')'",
                    "1 + $ -> error: unexpected character '$'",
                ],
            )


if __name__ == "__main__":
    unittest.main()
