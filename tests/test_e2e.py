"""End-to-end tests for v0.1-07 (compile/run pipeline) and v0.1-08 (guessing game)."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUESSING_GAME = ROOT / "examples" / "guessing_game.jn"


def _run_cli(args, stdin_text: str = "") -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "compiler.cli", *args],
        cwd=str(ROOT),
        input=stdin_text,
        capture_output=True,
        text=True,
    )


class TestEndToEnd(unittest.TestCase):
    def test_passing_arithmetic_control_flow_and_eval_order(self) -> None:
        src = """
fn main() {
    let mut i = 1
    let mut sum = 0
    while i <= 5 {
        sum = sum + i
        i = i + 1
    }
    print(sum)
    print(read_int() - read_int())
    let int = -9223372036854775808
    print(int)
    print(true)
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            prog = Path(tmp) / "prog.jn"
            prog.write_text(src, encoding="utf-8")
            res = _run_cli(["run", str(prog)], stdin_text="10\n3\n")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(
                res.stdout.splitlines(),
                ["15", "7", "-9223372036854775808", "true"],
            )

    def test_failing_compile_error_and_runtime_divide_by_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.jn"
            bad.write_text("fn main() {\n let x = 1\n x = 2\n}\n", encoding="utf-8")
            res = _run_cli(["run", str(bad)])
            self.assertEqual(res.returncode, 1)
            self.assertIn("immutable", res.stderr)
            self.assertNotIn("Traceback", res.stderr)

            div0 = Path(tmp) / "div0.jn"
            div0.write_text("fn main() {\n let a = 10\n let b = 0\n print(a / b)\n}\n", encoding="utf-8")
            res2 = _run_cli(["run", str(div0)])
            self.assertEqual(res2.returncode, 1)
            self.assertIn("division by zero", res2.stderr)

    def test_passing_guessing_game_interactive_binary_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("guessing_game.exe" if os.name == "nt" else "guessing_game")
            build_res = _run_cli(["build", str(GUESSING_GAME), "-o", str(exe)])
            self.assertEqual(build_res.returncode, 0, build_res.stderr)
            self.assertTrue(exe.is_file())

            with subprocess.Popen(
                [str(exe)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            ) as proc:
                assert proc.stdin is not None and proc.stdout is not None
                lo, hi = 1, 100
                steps = 0
                found = False
                while steps < 10:
                    mid = (lo + hi) // 2
                    proc.stdin.write(f"{mid}\n")
                    proc.stdin.flush()
                    line = proc.stdout.readline().strip()
                    steps += 1
                    if line == "Too low":
                        lo = mid + 1
                    elif line == "Too high":
                        hi = mid - 1
                    elif line == "Correct!":
                        found = True
                        break
                    else:
                        self.fail(f"unexpected output from guessing game: {line!r}")

                self.assertTrue(found)
                stderr = proc.stderr.read() if proc.stderr else ""
                rc = proc.wait(timeout=5)
                self.assertEqual(rc, 0, stderr)

    def test_failing_guessing_game_invalid_input(self) -> None:
        res = _run_cli(["run", str(GUESSING_GAME)], stdin_text="not_a_number\n")
        self.assertEqual(res.returncode, 1)
        self.assertIn("expected an integer", res.stderr)


if __name__ == "__main__":
    unittest.main()
