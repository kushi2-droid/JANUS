"""Tests for v0.5-02: extern fn, unsafe blocks, and --include / --link CLI flags."""

import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from compiler.cli import RUNTIME_DIR, RUNTIME_SOURCES, _compile_c_to_exe, compile_to_c, find_c_compiler, main as cli_main
from compiler.diagnostics import JanusError
from web.runner import run_janus


class TestV05FFI(unittest.TestCase):
    def test_passing_extern_sin_and_cli_flags(self) -> None:
        src = """
extern fn sin(x: f64) -> f64

fn main() {
    unsafe {
        let y = sin(0.0)
        print(y)
    }
}
"""
        c_code = compile_to_c(src, "ffi_sin.jn")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("ffi_sin.exe" if os.name == "nt" else "ffi_sin")
            _compile_c_to_exe(c_code, exe, check_leaks=True, include_dirs=[tmp], link_libs=["m"])
            proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "0\n")

            jn_file = Path(tmp) / "ffi_sin.jn"
            jn_file.write_text(src, encoding="utf-8")
            out_exe = Path(tmp) / ("cli_sin.exe" if os.name == "nt" else "cli_sin")
            rc = cli_main(["build", str(jn_file), "-o", str(out_exe), "--include", tmp, "--link", "m"])
            self.assertEqual(rc, 0)
            proc2 = subprocess.run([str(out_exe)], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            self.assertEqual(proc2.stdout, "0\n")

    def test_passing_extern_string_and_scalars_no_leak(self) -> None:
        src = """
extern fn jn_ext_add(a: i32, b: i32) -> i32
extern fn jn_ext_echo(msg: String) -> String

fn main() {
    unsafe {
        let s = jn_ext_add(to_i32(19), to_i32(23))
        let g = jn_ext_echo("hello-" + "ffi")
        print(s)
        print(g)
    }
}
"""
        helper_c = """
#include <stdint.h>
int32_t jn_ext_add(int32_t a, int32_t b) { return a + b; }
const char *jn_ext_echo(const char *msg) { return msg; }
"""
        c_code = compile_to_c(src, "ffi_str.jn").replace(
            "    jn_uf_main();\n    return 0;",
            "    jn_arc_reset_counters();\n"
            "    jn_uf_main();\n"
            "    if (jn_arc_live_allocs() != 0) {\n"
            '        jn_runtime_trap("memory leak detected at program exit");\n'
            "    }\n"
            "    return 0;",
        )
        cc = find_c_compiler()
        with tempfile.TemporaryDirectory() as tmp:
            main_c = Path(tmp) / "main.c"
            ext_c = Path(tmp) / "ext.c"
            exe = Path(tmp) / ("ffi_str.exe" if os.name == "nt" else "ffi_str")
            main_c.write_text(c_code, encoding="utf-8")
            ext_c.write_text(helper_c, encoding="utf-8")
            cmd = [
                cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-DJN_GAME_HEADLESS",
                f"-I{RUNTIME_DIR}", str(main_c), str(ext_c),
                *[str(s) for s in RUNTIME_SOURCES], "-o", str(exe),
            ]
            if os.name != "nt":
                cmd.append("-lm")
            res = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "42\nhello-ffi\n")

    def test_failing_extern_outside_unsafe_and_browser_trap(self) -> None:
        outside = """
extern fn sin(x: f64) -> f64
fn main() {
    print(sin(0.0))
}
"""
        with self.assertRaises(JanusError) as ctx:
            compile_to_c(outside, "bad_ffi.jn")
        self.assertIn("unsafe", str(ctx.exception))

        in_closure = """
extern fn sin(x: f64) -> f64
fn main() {
    unsafe {
        let f = |x: f64| sin(x)
        print(f(0.0))
    }
}
"""
        with self.assertRaises(JanusError) as ctx2:
            compile_to_c(in_closure, "bad_clos.jn")
        self.assertIn("unsafe", str(ctx2.exception))

        bad_abi = """
extern fn take_list(xs: [i64]) -> i64
fn main() {
    unsafe {
        print(take_list([1]))
    }
}
"""
        with self.assertRaises(JanusError) as ctx3:
            compile_to_c(bad_abi, "bad_abi.jn")
        self.assertIn("C ABI", str(ctx3.exception))

        valid = """
extern fn sin(x: f64) -> f64
fn main() {
    unsafe {
        print(sin(0.0))
    }
}
"""
        bres = run_janus(valid, "", "ffi_sin.jn")
        self.assertFalse(bres["ok"])
        self.assertIn("not available in the browser", bres["stderr"])

        stderr = io.StringIO()
        with patch("sys.stderr", stderr):
            rc = cli_main(["build", "missing.jn", "--link"])
        self.assertEqual(rc, 1)
        self.assertIn("--link", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
