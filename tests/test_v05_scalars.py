"""Tests for v0.5-01: i32, u8, and f32 scalar types and explicit conversions."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from compiler.cli import _compile_c_to_exe, compile_to_c
from compiler.diagnostics import JanusError
from web.runner import run_janus


def _run_both(src: str, expected: str) -> None:
    c_code = compile_to_c(src, "scalars.jn")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / ("scalars.exe" if os.name == "nt" else "scalars")
        _compile_c_to_exe(c_code, exe, check_leaks=True)
        proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
        assert proc.returncode == 0, proc.stderr
        assert proc.stdout == expected, f"native: {proc.stdout!r} != {expected!r}"
    bres = run_janus(src, "", "scalars.jn")
    assert bres["ok"], bres["stderr"]
    assert bres["stdout"] == expected, f"browser: {bres['stdout']!r} != {expected!r}"


class TestV05Scalars(unittest.TestCase):
    def test_passing_i32_u8_f32_arithmetic_and_conversions(self) -> None:
        src = """
struct Color {
    r: u8
    g: u8
    b: u8
    a: u8
}

fn main() {
    let x: i32 = to_i32(100)
    let y: i32 = to_i32(-25)
    let r: u8 = to_u8(200)
    let g: u8 = to_u8(50)
    let f: f32 = to_f32(3.5)
    let c = Color { r: r, g: g, b: to_u8(0), a: to_u8(255) }

    print(x + y)
    print(to_i64(x - y))
    print(r + g)
    print(f * to_f32(2.0))
    print("rgba({c.r},{c.g},{c.b},{c.a})")
}
"""
        _run_both(src, "75\n125\n250\n7\nrgba(200,50,0,255)\n")

    def test_failing_implicit_mix_and_range_traps(self) -> None:
        with self.assertRaises(JanusError):
            compile_to_c("fn main() {\n    let a: i32 = to_i32(1)\n    let b: i64 = 2\n    print(a + b)\n}\n", "mix.jn")

        with self.assertRaises(JanusError):
            compile_to_c("fn main() {\n    let a: u8 = to_u8(1)\n    print(-a)\n}\n", "neg_u8.jn")

        trap_u8 = "fn main() {\n    let bad: u8 = to_u8(256)\n    print(bad)\n}\n"
        c_code = compile_to_c(trap_u8, "trap_u8.jn")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("trap_u8.exe" if os.name == "nt" else "trap_u8")
            _compile_c_to_exe(c_code, exe, check_leaks=False)
            proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("u8 range", proc.stderr)
        bres = run_janus(trap_u8, "", "trap_u8.jn")
        self.assertFalse(bres["ok"])
        self.assertIn("u8 range", bres["stderr"])


if __name__ == "__main__":
    unittest.main()
