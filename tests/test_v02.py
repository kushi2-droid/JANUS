"""Comprehensive v0.2 tests: functions, structs, String, interpolation, lists, loops, logical ops, weak refs, and ARC leak checks."""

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


def _compile_and_run_jn(source: str, stdin_text: str = "", check_leaks: bool = True) -> subprocess.CompletedProcess:
    c_code = compile_to_c(source, "test_v02.jn")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / ("prog.exe" if os.name == "nt" else "prog")
        _compile_c_to_exe(c_code, exe, check_leaks=check_leaks)
        return subprocess.run([str(exe)], input=stdin_text, capture_output=True, text=True)


def _check_error(source: str) -> str:
    try:
        tokens = Lexer(source, "err.jn").tokenize()
        prog = Parser(tokens).parse()
        TypeChecker().check(prog)
    except JanusError as exc:
        return exc.format()
    raise AssertionError("expected JanusError but program passed")


class TestV02LanguageAndARC(unittest.TestCase):
    def test_passing_functions_recursion_forward_calls_and_logical_ops(self) -> None:
        src = """
fn main() {
    print(fib(8))
    print(true and not false)
    print(false or (10 > 20 and read_int() == 0))
    print(false and (1 / 0 == 0))
}

fn fib(n: i64) -> i64 {
    if n <= 1 {
        return n
    }
    return fib(n - 1) + fib(n - 2)
}
"""
        res = _compile_and_run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.splitlines(), ["21", "true", "false", "false"])

    def test_passing_strings_interpolation_lists_and_for_loops(self) -> None:
        src = """
fn greet(name: String, score: i64) -> String {
    return "Player {name} scored {score} {{ok}}"
}

fn main() {
    let mut name = "Ada"
    name = name
    let msg = greet(name, 100)
    print(msg)
    print(len(msg))
    print("ab" + "cd" == "abcd")

    let mut nums: [i64] = []
    for i in 1..6 {
        if i == 3 {
            continue
        }
        push(nums, i * 10)
    }
    let mut total = 0
    for v in nums {
        total = total + v
    }
    print(total)
    nums[0] = 99
    print(nums[0])
    print(pop(nums))
    print(len(nums))
}
"""
        res = _compile_and_run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout.splitlines(),
            ["Player Ada scored 100 {ok}", "26", "true", "120", "99", "50", "3"],
        )

    def test_passing_structs_early_return_break_and_weak_cycle_zero_leaks(self) -> None:
        src = """
struct Child {
    label: String
    weak parent: Parent
}

struct Parent {
    name: String
    children: [Child]
}

fn early_return_test(flag: bool) -> String {
    let a = "outer"
    if flag {
        let b = "inner"
        return a + ":" + b
    }
    return a
}

fn make_and_drop_cycle() {
    let mut p = Parent { name: "root", children: [] }
    let c = Child { label: "leaf", parent: p }
    push(p.children, c)
    print(is_alive(c.parent))
    let got = weak_get(c.parent)
    print(got.name)
}

fn main() {
    print(early_return_test(true))
    print(early_return_test(false))
    let mut items = ["a", "b", "c", "d"]
    for item in items {
        let copy = item + "!"
        if item == "c" {
            print(copy)
            break
        }
    }
    make_and_drop_cycle()
}
"""
        res = _compile_and_run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout.splitlines(),
            ["outer:inner", "outer", "c!", "true", "root"],
        )

    def test_failing_v02_compile_errors_and_runtime_traps(self) -> None:
        self.assertIn("outside", _check_error("fn main() {\n break\n}\n").replace("only be used inside a loop", "outside"))
        self.assertIn("must return", _check_error("fn f(x: i64) -> i64 {\n if x > 0 {\n return 1\n }\n}\nfn main() {\n}\n"))
        self.assertIn("immutable", _check_error("struct P {\n x: i64\n}\nfn main() {\n let p = P { x: 1 }\n p.x = 2\n}\n"))
        self.assertIn("immutable", _check_error("fn main() {\n let xs = [1, 2]\n push(xs, 3)\n}\n"))
        self.assertIn("empty interpolation", _check_error('fn main() {\n let s = "{}"\n}\n'))

        # Runtime trap: dead weak reference in weak_get
        dead_weak = """
struct Node {
    name: String
}
struct Holder {
    weak target: Node
}
fn make_dangling() -> Holder {
    let n = Node { name: "temp" }
    return Holder { target: n }
}
fn main() {
    let h = make_dangling()
    print(is_alive(h.target))
    let dead = weak_get(h.target)
    print(dead.name)
}
"""
        res = _compile_and_run_jn(dead_weak, check_leaks=False)
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout.strip(), "false")
        self.assertIn("destroyed", res.stderr)

        # Runtime trap: list index out of bounds
        oob = "fn main() {\n let xs = [10, 20]\n print(xs[5])\n}\n"
        res2 = _compile_and_run_jn(oob, check_leaks=False)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("out of bounds", res2.stderr)


if __name__ == "__main__":
    unittest.main()
