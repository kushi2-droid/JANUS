"""Tests for v0.4-03: v0.4 built-ins wired through compiler, CLI, and browser runner."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from compiler.cli import _compile_c_to_exe, compile_to_c
from compiler.diagnostics import JanusError
from web.runner import run_janus


class TestV04Builtins(unittest.TestCase):
    def test_passing_files_read_line_args_time_math_and_zero_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fpath = str((Path(tmp) / "note.txt").resolve()).replace("\\", "/")
            src = f"""
fn main() {{
    let path = "{fpath}"
    print(file_exists(path))
    match write_file(path, "alpha\\n") {{
        ok(_) => print("wrote")
        err(e) => print(e)
    }}
    match append_file(path, "beta") {{
        ok(_) => print("appended")
        err(e) => print(e)
    }}
    print(file_exists(path))
    match read_file(path) {{
        ok(text) => print(text)
        err(e) => print(e)
    }}
    match read_file("{fpath}.missing") {{
        ok(_) => print("unexpected")
        err(_) => print("missing_ok")
    }}
    match read_line() {{
        ok(line) => print("line=" + line)
        err(e) => print("err=" + e)
    }}
    match read_line() {{
        ok(line) => print("line=" + line)
        err(e) => print("err=" + e)
    }}
    let args = cli_args()
    print(len(args))
    for a in args {{
        print(a)
    }}
    print(now_ms() > 1000000000000)
    print(monotonic_ms() >= 0)
    print(abs_i64(-12))
    print(min_i64(3, 8))
    print(max_i64(3, 8))
    print(sqrt(16.0))
    print(pow(2.0, 4.0))
    print(floor(2.9))
    print(ceil(2.1))
}}
"""
            expected = (
                "false\nwrote\nappended\ntrue\nalpha\nbeta\nmissing_ok\n"
                "line=hi\nerr=EOF\n2\nadd\ntask\ntrue\ntrue\n12\n3\n8\n4\n16\n2\n3\n"
            )
            c_code = compile_to_c(src, "v04_bi.jn")
            exe = Path(tmp) / ("v04_bi.exe" if os.name == "nt" else "v04_bi")
            _compile_c_to_exe(c_code, exe, check_leaks=True)
            proc = subprocess.run([str(exe), "add", "task"], input="hi\n", capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, expected)

            # Browser runner parity with in-memory FS
            bres = run_janus(src, "hi\n", "v04_bi.jn", cli_args=["add", "task"], mem_fs={})
            self.assertTrue(bres["ok"], bres["stderr"])
            self.assertEqual(bres["stdout"], expected)

            # CLI `run prog.jn -- arg1 arg2`
            cli_file = Path(tmp) / "args_cli.jn"
            cli_file.write_text('fn main() {\n    for a in cli_args() {\n        print(a)\n    }\n}\n', encoding="utf-8")
            cli_proc = subprocess.run(
                [sys.executable, "-m", "compiler.cli", "run", str(cli_file), "--", "one", "two"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(cli_proc.returncode, 0, cli_proc.stderr)
            self.assertEqual(cli_proc.stdout, "one\ntwo\n")

    def test_failing_bad_builtin_args(self) -> None:
        bad = [
            'fn main() { print(read_file(123)) }\n',
            'fn main() { print(write_file("a")) }\n',
            'fn main() { print(read_line("x")) }\n',
            'fn main() { print(cli_args(1)) }\n',
            'fn main() { print(sqrt(4)) }\n',
            'fn main() { print(abs_i64(4.0)) }\n',
        ]
        for src in bad:
            with self.assertRaises(JanusError):
                compile_to_c(src, "bad.jn")


if __name__ == "__main__":
    unittest.main()
