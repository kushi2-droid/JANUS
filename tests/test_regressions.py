"""Regression tests for reported JANUS compiler and runtime bugs."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from compiler.cli import _compile_c_to_exe, compile_to_c


def _run_jn(source: str, stdin_text: str = "", check_leaks: bool = True) -> subprocess.CompletedProcess:
    c_code = compile_to_c(source, "repro.jn")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / ("repro.exe" if os.name == "nt" else "repro")
        _compile_c_to_exe(c_code, exe, check_leaks=check_leaks)
        return subprocess.run([str(exe)], input=stdin_text, capture_output=True, text=True, timeout=30)


class TestRegressions(unittest.TestCase):
    def test_bug2_no_leak_on_try_in_partial_expressions(self) -> None:
        src = """
struct P {
    a: String
    b: i64
}

struct Box {
    label: String
}

impl Box {
    fn take(self, x: String, y: i64) -> i64 {
        return y
    }
}

fn bad_res() -> Result<i64, String> {
    return err("no")
}

fn bad_opt() -> i64? {
    return none
}

fn bad_str() -> Result<String, String> {
    return err("no")
}

fn two(x: String, y: i64) -> i64 {
    return y
}

fn repro_struct() -> Result<i64, String> {
    let p = P { a: "hello", b: bad_res()? }
    return ok(p.b)
}

fn repro_call() -> i64? {
    return two("x", bad_opt()?)
}

fn repro_list() -> Result<i64, String> {
    let xs = ["one", "two", bad_str()?]
    return ok(len(xs))
}

fn repro_concat() -> Result<String, String> {
    return ok("prefix-" + bad_str()?)
}

fn repro_interp() -> Result<String, String> {
    return ok("prefix-{"mid"}-{bad_str()?}")
}

fn repro_method() -> Result<i64, String> {
    let b = Box { label: "box" }
    return ok(b.take("arg", bad_res()?))
}

fn main() {
    match repro_struct() { ok(v) => print(v), err(e) => print(e) }
    match repro_call() { some(v) => print(v), none => print("none") }
    match repro_list() { ok(v) => print(v), err(e) => print(e) }
    match repro_concat() { ok(v) => print(v), err(e) => print(e) }
    match repro_interp() { ok(v) => print(v), err(e) => print(e) }
    match repro_method() { ok(v) => print(v), err(e) => print(e) }
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.splitlines(), ["no", "none", "no", "no", "no", "no"])

    def test_bug3_non_recursive_drop_million_nodes(self) -> None:
        src = """
struct Node {
    next: Node?
}

fn main() {
    let mut head: Node? = none
    for i in 0..1000000 {
        head = Node { next: head }
    }
    print("built")
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "built")


if __name__ == "__main__":
    unittest.main()
