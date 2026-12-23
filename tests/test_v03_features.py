"""Comprehensive v0.3 tests: enum/match, T?, Result/?, Map/Set, methods/interfaces, generics, closures, and zero-leak ARC."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from compiler.checker import TypeChecker
from compiler.cli import _compile_c_to_exe, compile_to_c
from compiler.diagnostics import JanusError
from compiler.lexer import Lexer
from compiler.monomorph import monomorphize
from compiler.parser import Parser


def _run_jn(source: str, stdin_text: str = "", check_leaks: bool = True) -> subprocess.CompletedProcess:
    c_code = compile_to_c(source, "test_v03.jn")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / ("prog.exe" if os.name == "nt" else "prog")
        _compile_c_to_exe(c_code, exe, check_leaks=check_leaks)
        return subprocess.run([str(exe)], input=stdin_text, capture_output=True, text=True)


def _err(source: str) -> str:
    try:
        prog = monomorphize(Parser(Lexer(source, "err.jn").tokenize()).parse())
        TypeChecker().check(prog)
    except JanusError as exc:
        return exc.format()
    raise AssertionError("expected JanusError")


class TestV03Features(unittest.TestCase):
    def test_passing_recursive_enum_and_exhaustive_match(self) -> None:
        src = """
enum Expr {
    Num(i64)
    Add(Expr, Expr)
    Neg(Expr)
}

fn eval(e: Expr) -> i64 {
    return match e {
        Expr.Num(n) => n
        Expr.Add(a, b) => eval(a) + eval(b)
        Expr.Neg(x) => -eval(x)
    }
}

fn main() {
    let tree = Expr.Add(Expr.Num(50), Expr.Neg(Expr.Num(8)))
    print(eval(tree))
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "42")

    def test_passing_optionals_result_try_and_weak_upgrade(self) -> None:
        src = """
struct Item {
    label: String
}
struct Ref {
    weak target: Item
}

fn safe_div(a: i64, b: i64) -> Result<i64, String> {
    if b == 0 {
        return err("division by zero")
    }
    return ok(a / b)
}

fn compute(a: i64, b: i64) -> Result<i64, String> {
    let first = safe_div(a, b)?
    let second = safe_div(first, 2)?
    return ok(second + 1)
}

fn maybe_double(x: i64?) -> i64? {
    let v = x?
    return v * 2
}

fn main() {
    match compute(20, 2) {
        ok(v) => print(v)
        err(e) => print(e)
    }
    match compute(20, 0) {
        ok(v) => print(v)
        err(e) => print(e)
    }
    let a: i64? = maybe_double(7)
    print(unwrap(a))
    let b: i64? = maybe_double(none)
    print(is_some(b))

    let item = Item { label: "alive" }
    let r = Ref { target: item }
    match weak_upgrade(r.target) {
        some(it) => print(it.label)
        none => print("gone")
    }
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.splitlines(), ["6", "division by zero", "14", "false", "alive"])

    def test_passing_map_and_set_with_string_keys_and_zero_leaks(self) -> None:
        src = """
fn main() {
    let mut counts: Map<String, i64> = map_new()
    map_set(counts, "alpha", 1)
    map_set(counts, "beta", 2)
    map_set(counts, "alpha", 10)
    print(len(counts))
    match map_get(counts, "alpha") {
        some(v) => print(v)
        none => print(-1)
    }
    print(map_has(counts, "gamma"))
    map_remove(counts, "beta")
    print(len(counts))
    let keys = map_keys(counts)
    print(keys[0])

    let mut seen: Set<String> = set_new()
    set_add(seen, "x")
    set_add(seen, "x")
    set_add(seen, "y")
    print(len(seen))
    print(set_has(seen, "y"))
    set_remove(seen, "x")
    let items = set_items(seen)
    print(items[0])
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.splitlines(), ["2", "10", "false", "1", "alpha", "2", "true", "y"])

    def test_passing_methods_and_dynamic_interface_dispatch(self) -> None:
        src = """
interface Shape {
    fn area(self) -> i64
}

struct Rect {
    w: i64
    h: i64
}

struct Square {
    side: i64
}

impl Rect {
    fn scale(mut self, factor: i64) {
        self.w = self.w * factor
        self.h = self.h * factor
    }
}

impl Shape for Rect {
    fn area(self) -> i64 {
        return self.w * self.h
    }
}

impl Shape for Square {
    fn area(self) -> i64 {
        return self.side * self.side
    }
}

fn main() {
    let mut r = Rect { w: 2, h: 3 }
    r.scale(2)
    let shapes: [Shape] = [r, Square { side: 5 }]
    let mut total = 0
    for s in shapes {
        total = total + s.area()
    }
    print(total)
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "49")

    def test_passing_generics_and_closures_with_capture(self) -> None:
        src = """
fn pick_first<T>(a: T, b: T) -> T {
    return a
}

fn apply_all(xs: [i64], f: fn(i64) -> i64) -> [i64] {
    let mut out: [i64] = []
    for x in xs {
        push(out, f(x))
    }
    return out
}

fn main() {
    print(pick_first<i64>(10, 20))
    print(pick_first<String>("yes", "no"))
    let mult = 3
    let nums = [1, 2, 3, 4]
    let scaled = apply_all(nums, |n: i64| n * mult)
    for v in scaled {
        print(v)
    }
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.splitlines(), ["10", "yes", "3", "6", "9", "12"])

    def test_failing_v03_compile_errors(self) -> None:
        self.assertIn(
            "non-exhaustive",
            _err("enum E {\n A\n B\n}\nfn main() {\n let x = E.A\n let n = match x {\n E.A => 1\n }\n}\n"),
        )
        self.assertIn(
            "enclosing function to return",
            _err("fn f() -> Result<i64, String> {\n return ok(1)\n}\nfn main() {\n let x = f()?\n}\n"),
        )
        self.assertIn(
            "missing method",
            _err("interface I {\n fn go(self)\n}\nstruct S {\n x: i64\n}\nimpl I for S {\n}\nfn main() {\n}\n"),
        )
        self.assertIn(
            "Map key type",
            _err("fn main() {\n let mut m: Map<f64, i64> = map_new()\n}\n"),
        )


if __name__ == "__main__":
    unittest.main()
