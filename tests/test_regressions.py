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

    def test_bug4_closure_nested_locals_for_and_match_not_captured(self) -> None:
        src = """
enum Opt {
    SomeVal(i64)
    Empty
}

fn main() {
    let f = |x: i64| -> i64 {
        if x > 0 {
            let y = x + 1
            return y
        }
        return 0
    }
    let g = |n: i64| -> i64 {
        let mut total = 0
        for i in 0..n {
            total = total + i
        }
        return total
    }
    let h = |o: Opt| -> i64 {
        return match o {
            Opt.SomeVal(v) => v * 2
            Opt.Empty => 0
        }
    }
    print(f(5))
    print(g(5))
    print(h(Opt.SomeVal(7)))
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.splitlines(), ["6", "10", "14"])

    def test_bug5_closure_argument_coercion(self) -> None:
        src = """
interface Label {
    fn text(self) -> String
}

struct Tag {
    name: String
}

impl Label for Tag {
    fn text(self) -> String {
        return self.name
    }
}

fn main() {
    let f = |x: i64?| is_some(x)
    print(f(5))
    let g = |l: Label| l.text()
    print(g(Tag { name: "coerced" }))
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.splitlines(), ["true", "coerced"])

    def test_bug6_no_name_collisions_with_temps_or_runtime(self) -> None:
        src = """
fn print_i64(x: i64) -> i64 {
    return x + 1
}

fn main() {
    let tmp_0 = "a"
    let tmp_1 = "b"
    print(tmp_0 + tmp_1)
    print(print_i64(41))
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.splitlines(), ["ab", "42"])

    def test_bug7_trigraph_question_mark_escaped(self) -> None:
        src = 'fn main() {\n    print("what??!")\n    print("a??=b??/c")\n}\n'
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.splitlines(), ["what??!", "a??=b??/c"])

    def test_bug8_deeply_nested_parentheses_report_diagnostic(self) -> None:
        from compiler.diagnostics import JanusError
        from compiler.lexer import Lexer
        from compiler.parser import Parser

        deep = "fn main() {\n    let x = " + ("(" * 500) + "1" + (")" * 500) + "\n    print(x)\n}\n"
        with self.assertRaises(JanusError) as ctx:
            Parser(Lexer(deep, "deep.jn").tokenize()).parse()
        self.assertIn("nesting", ctx.exception.message.lower())

    def test_wildcard_only_match_compiles_and_runs(self) -> None:
        src = """
fn main() {
    let x = 5
    let y = match x {
        _ => 99
    }
    print(y)
}
"""
        res = _run_jn(src, check_leaks=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "99\n")

    def test_deeply_nested_blocks_report_diagnostic(self) -> None:
        from compiler.diagnostics import JanusError
        from compiler.lexer import Lexer
        from compiler.parser import Parser

        deep = "fn main() {\n" + ("if true {\n" * 400) + "let x = 1\n" + ("}\n" * 400) + "}\n"
        with self.assertRaises(JanusError) as ctx:
            Parser(Lexer(deep, "deep_block.jn").tokenize()).parse()
        self.assertIn("nesting", ctx.exception.message.lower())

    def test_deeply_nested_types_report_diagnostic(self) -> None:
        from compiler.diagnostics import JanusError
        from compiler.lexer import Lexer
        from compiler.parser import Parser

        for src in (
            "fn main() {\n    let x: " + ("[" * 400) + "i64" + ("]" * 400) + " = []\n}\n",
            "fn main() {\n    let x: i64" + ("?" * 400) + " = none\n}\n",
        ):
            with self.assertRaises(JanusError) as ctx:
                Parser(Lexer(src, "deep_type.jn").tokenize()).parse()
            self.assertIn("nesting", ctx.exception.message.lower())


if __name__ == "__main__":
    unittest.main()
