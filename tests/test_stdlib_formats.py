"""Tests for v0.4-05: stdlib/csv.jn and stdlib/json.jn."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from compiler.cli import _compile_c_to_exe, compile_to_c
from web.runner import run_janus


def _run_both(src: str, expected: str) -> None:
    c_code = compile_to_c(src, "fmt_test.jn")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / ("fmt_test.exe" if os.name == "nt" else "fmt_test")
        _compile_c_to_exe(c_code, exe, check_leaks=True)
        proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
        assert proc.returncode == 0, f"native failed: {proc.stderr}"
        assert proc.stdout == expected, f"native mismatch:\n{proc.stdout!r}\nvs\n{expected!r}"

    bres = run_janus(src, "", "fmt_test.jn")
    assert bres["ok"], f"browser failed: {bres['stderr']}"
    assert bres["stdout"] == expected, f"browser mismatch:\n{bres['stdout']!r}\nvs\n{expected!r}"


class TestStdlibFormats(unittest.TestCase):
    def test_passing_csv_roundtrip_and_quotes(self) -> None:
        src = """
import "csv"

fn main() {
    let raw = "name,note\\nAda,\\"likes, math\\"\\nLinus,\\"said \\"\\"hi\\"\\"\\"\\n"
    match csv.parse_csv(raw) {
        ok(rows) => {
            print(len(rows))
            print(rows[1][1])
            print(rows[2][1])
            print(csv.format_csv(rows))
        }
        err(e) => print("err: " + e)
    }
}
"""
        _run_both(
            src,
            '3\nlikes, math\nsaid "hi"\nname,note\nAda,"likes, math"\nLinus,"said ""hi"""\n\n',
        )

    def test_failing_bad_csv(self) -> None:
        src = """
import "csv"

fn main() {
    match csv.parse_csv("a,\\"unclosed") {
        ok(_) => print("bad")
        err(_) => print("csv_err_ok")
    }
}
"""
        _run_both(src, "csv_err_ok\n")

    def test_passing_json_roundtrip_and_nested(self) -> None:
        src = r"""
import "json"

fn main() {
    let raw = "[{{\"id\":1,\"title\":\"buy milk\",\"done\":false,\"extra\":null}},{{\"id\":2.5,\"title\":\"line\\n2\",\"done\":true}}]"
    match json.parse_json(raw) {
        ok(val) => {
            match val {
                json.Json.Arr(items) => {
                    print(len(items))
                    print(json.stringify_json(items[0]))
                }
                _ => print("not_arr")
            }
        }
        err(e) => print("err: " + e)
    }
}
"""
        c_code = compile_to_c(src, "json_test.jn")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("json_test.exe" if os.name == "nt" else "json_test")
            _compile_c_to_exe(c_code, exe, check_leaks=True)
            proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = proc.stdout.strip().splitlines()
            self.assertEqual(lines[0], "2")
            import json as py_json

            parsed = py_json.loads(lines[1])
            self.assertEqual(parsed, {"id": 1, "title": "buy milk", "done": False, "extra": None})

    def test_failing_bad_json(self) -> None:
        src = r"""
import "json"

fn main() {
    match json.parse_json("{{\"a\": }}") {
        ok(_) => print("bad")
        err(_) => print("json_err1")
    }
    match json.parse_json("123 trailing") {
        ok(_) => print("bad")
        err(_) => print("json_err2")
    }
}
"""
        _run_both(src, "json_err1\njson_err2\n")


if __name__ == "__main__":
    unittest.main()
