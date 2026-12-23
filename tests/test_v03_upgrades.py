"""Tests for generic struct literals (Box<T> { ... }) and weak 'none' support."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from compiler.cli import _compile_c_to_exe, compile_to_c
from compiler.diagnostics import JanusError
from web.runner import run_janus


def _run_both(source: str, expected_stdout: str) -> None:
    c_code = compile_to_c(source, "upgrade.jn")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / ("upgrade.exe" if os.name == "nt" else "upgrade")
        _compile_c_to_exe(c_code, exe, check_leaks=True)
        proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
        assert proc.returncode == 0, f"native failed: {proc.stderr}"
        assert proc.stdout == expected_stdout, f"native mismatch: {proc.stdout!r} != {expected_stdout!r}"

    bres = run_janus(source, "", "upgrade.jn")
    assert bres["ok"], f"browser failed: {bres['stderr']}"
    assert bres["stdout"] == expected_stdout, f"browser mismatch: {bres['stdout']!r} != {expected_stdout!r}"


class TestV03Upgrades(unittest.TestCase):
    def test_passing_generic_struct_literals(self) -> None:
        src = """
struct Box<T> {
    value: T
}

struct Pair<A, B> {
    first: A
    second: B
}

fn wrap<T>(item: T) -> Box<T> {
    return Box<T> { value: item }
}

fn main() {
    let num_box = Box<i64> { value: 42 }
    let text_box = Box<String> { value: "ready" }
    let pair = Pair<String, i64> { first: "port", second: 8080 }
    let wrapped = wrap<f64>(19.5)
    let boxes: [Box<String>] = [text_box, Box<String> { value: "done" }]

    print(num_box.value)
    print(text_box.value)
    print("{pair.first}: {pair.second}")
    print(wrapped.value)
    for b in boxes {
        print(b.value)
    }
}
"""
        _run_both(src, "42\nready\nport: 8080\n19.5\nready\ndone\n")

    def test_failing_generic_struct_literals(self) -> None:
        bad_cases = [
            (
                "struct Point {\n    x: i64\n}\nfn main() {\n    let p = Point<i64> { x: 1 }\n}\n",
                "does not take type arguments",
            ),
            (
                "struct Box<T> {\n    value: T\n}\nfn main() {\n    let b = Box<i64, String> { value: 1 }\n}\n",
                "expects 1 type argument",
            ),
            (
                "struct Box<T> {\n    value: T\n}\nfn main() {\n    let b = Box<i64> { value: \"wrong\" }\n}\n",
                "field",
            ),
        ]
        for src, needle in bad_cases:
            with self.assertRaises(JanusError) as ctx:
                compile_to_c(src, "bad.jn")
            self.assertIn(needle, ctx.exception.message.lower())

    def test_passing_weak_none_init_and_assign(self) -> None:
        src = """
struct Node {
    name: String
    weak parent: Node
}

fn describe(label: String, w: weak Node) {
    print("{label} alive: {is_alive(w)}")
    match weak_upgrade(w) {
        some(p) => print("{label} parent: {p.name}")
        none => print("{label} parent: none")
    }
}

fn main() {
    let root = Node { name: "root", parent: none }
    let mut child = Node { name: "child", parent: none }
    describe("initial", child.parent)

    child.parent = root
    describe("linked", child.parent)

    child.parent = none
    describe("cleared", child.parent)
}
"""
        _run_both(
            src,
            "initial alive: false\ninitial parent: none\n"
            "linked alive: true\nlinked parent: root\n"
            "cleared alive: false\ncleared parent: none\n",
        )

    def test_failing_weak_get_on_none_traps(self) -> None:
        src = """
struct Node {
    name: String
    weak parent: Node
}

fn main() {
    let root = Node { name: "root", parent: none }
    let p = weak_get(root.parent)
    print(p.name)
}
"""
        c_code = compile_to_c(src, "trap_weak_none.jn")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("trap.exe" if sys.platform == "win32" else "trap")
            _compile_c_to_exe(c_code, exe, check_leaks=False)
            proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("weak_get failed", proc.stderr)

        bres = run_janus(src, "", "trap_weak_none.jn")
        self.assertFalse(bres["ok"])
        self.assertIn("weak_get failed", bres["stderr"])


if __name__ == "__main__":
    unittest.main()
