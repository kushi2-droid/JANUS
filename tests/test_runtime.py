"""Tests for v0.1-02: C11 runtime checked math, print, read_int, and random."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME_C = ROOT / "runtime" / "jn_runtime.c"
RUNTIME_INC = ROOT / "runtime"


def _compile_and_run_c(source: str, stdin_text: str = "") -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as tmp:
        c_file = Path(tmp) / "driver.c"
        exe_file = Path(tmp) / ("driver.exe" if os.name == "nt" else "driver")
        c_file.write_text(source, encoding="utf-8")
        compile_res = subprocess.run(
            [
                "gcc",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                f"-I{RUNTIME_INC}",
                str(c_file),
                str(RUNTIME_C),
                "-o",
                str(exe_file),
            ],
            capture_output=True,
            text=True,
        )
        if compile_res.returncode != 0:
            raise AssertionError(f"C compile failed:\n{compile_res.stderr}")
        return subprocess.run(
            [str(exe_file)],
            input=stdin_text,
            capture_output=True,
            text=True,
        )


class TestC11Runtime(unittest.TestCase):
    def test_passing_checked_math_print_read_and_random(self) -> None:
        source = """
#include <assert.h>
#include <limits.h>
#include "jn_runtime.h"

int main(void) {
    jn_runtime_init();
    jn_print_i64(jn_i64_add(40, 2));
    jn_print_i64(jn_i64_sub(10, 15));
    jn_print_i64(jn_i64_mul(6, 7));
    jn_print_i64(jn_i64_neg(5));
    jn_print_i64(jn_i64_div(20, 4));
    jn_print_i64(jn_i64_mod(20, 6));
    jn_print_bool(true);
    jn_print_bool(false);
    jn_print_str("hello runtime");
    jn_print_i64(jn_read_int());
    int64_t r = jn_random(1, 5);
    assert(r >= 1 && r <= 5);
    return 0;
}
"""
        res = _compile_and_run_c(source, stdin_text="  -123  \n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout.splitlines(),
            ["42", "-5", "42", "-5", "5", "2", "true", "false", "hello runtime", "-123"],
        )

    def test_failing_overflow_div_zero_and_bad_input_trap(self) -> None:
        cases = [
            ("jn_i64_add(INT64_MAX, 1);", "", "integer overflow"),
            ("jn_i64_mul(INT64_MIN, -1);", "", "integer overflow"),
            ("jn_i64_div(10, 0);", "", "division by zero"),
            ("jn_i64_mod(10, 0);", "", "modulo by zero"),
            ("jn_i64_neg(INT64_MIN);", "", "integer overflow"),
            ("jn_read_int();", "abc\n", "expected an integer"),
            ("jn_read_int();", "", "unexpected end of input"),
            ("jn_random(10, 5);", "", "min is greater than max"),
        ]
        for stmt, stdin_text, expected in cases:
            with self.subTest(stmt=stmt):
                source = f"""
#include <limits.h>
#include "jn_runtime.h"

int main(void) {{
    jn_runtime_init();
    (void){stmt}
    return 0;
}}
"""
                res = _compile_and_run_c(source, stdin_text=stdin_text)
                self.assertEqual(res.returncode, 1)
                self.assertIn(expected, res.stderr)


if __name__ == "__main__":
    unittest.main()
