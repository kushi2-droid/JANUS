"""Tests for v0.3-01: f64 and char types, conversions, and helpers."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from compiler.checker import TypeChecker
from compiler.cli import _compile_c_to_exe, compile_to_c
from compiler.diagnostics import JanusError
from compiler.lexer import Lexer
from compiler.parser import Parser


def _run_jn(source: str, check_leaks: bool = True) -> subprocess.CompletedProcess:
    c_code = compile_to_c(source, "test_v03_types.jn")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / ("prog.exe" if os.name == "nt" else "prog")
        _compile_c_to_exe(c_code, exe, check_leaks=check_leaks)
        return subprocess.run([str(exe)], capture_output=True, text=True)


def _err(source: str) -> str:
    try:
        prog = Parser(Lexer(source, "err.jn").tokenize()).parse()
        TypeChecker().check(prog)
    except JanusError as exc:
        return exc.format()
    raise AssertionError("expected JanusError")


class TestV03F64AndChar(unittest.TestCase):
    def test_passing_f64_arithmetic_ieee_div_zero_and_char_helpers(self) -> None:
        src = """
fn main() {
    let pi: f64 = 3.14
    let r = to_f64(2)
    let area = pi * r * r
    print(area)
    print(to_i64(area))
    print(1.0 / 0.0)
    let c: char = '7'
    print(c)
    print(is_digit(c))
    print(char_to_i64(c) - char_to_i64('0'))
    let s = "hi9"
    print("at2={char_at(s, 2)} digit={is_digit(char_at(s, 2))}")
    let mut sum = 0
    for i in 0..4 {
        sum = sum + i
    }
    print(sum)
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout.splitlines(),
            ["12.56", "12", "inf", "7", "true", "7", "at2=9 digit=true", "6"],
        )

    def test_failing_implicit_mix_bad_char_and_oob_char_at(self) -> None:
        self.assertIn("requires matching", _err("fn main() {\n let x = 1 + 2.5\n}\n"))
        self.assertIn("requires matching", _err("fn main() {\n let x = 1.0 % 2.0\n}\n"))
        self.assertIn("empty char", _err("fn main() {\n let c = ''\n}\n"))
        self.assertIn("exactly one", _err("fn main() {\n let c = 'ab'\n}\n"))
        self.assertIn("unknown escape", _err(r"fn main() {\n let c = '\q'\n}\n".replace(r"\n", "\n")))

        oob = 'fn main() {\n let s = "abc"\n print(char_at(s, 5))\n}\n'
        res = _run_jn(oob, check_leaks=False)
        self.assertEqual(res.returncode, 1)
        self.assertIn("out of bounds", res.stderr)

        nan_trap = "fn main() {\n print(to_i64(1.0 / 0.0))\n}\n"
        res2 = _run_jn(nan_trap, check_leaks=False)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("NaN or infinite", res2.stderr)


if __name__ == "__main__":
    unittest.main()
