"""Tests for v0.1-04: JANUS AST and parser."""

import unittest

from compiler.ast_nodes import BinaryOp, IfStmt, IntLit, LetStmt, WhileStmt
from compiler.diagnostics import JanusError
from compiler.lexer import Lexer
from compiler.parser import Parser


def _parse(src: str, file: str = "test.jn"):
    return Parser(Lexer(src, file).tokenize()).parse()


class TestParser(unittest.TestCase):
    def test_passing_precedence_control_flow_and_int64_min(self) -> None:
        src = """
fn main() {
    let min_val: i64 = -9223372036854775808
    let mut x = 1 + 2 * 3
    while x > 0 {
        if x == 7 {
            print("seven")
        } else if x > 3 {
            print(x)
        } else {
            print(false)
        }
        x = x - 1
    }
}
"""
        program = _parse(src)
        self.assertEqual(len(program.functions), 1)
        self.assertEqual(len(program.functions[0].body.statements), 3)
        let_min = program.functions[0].body.statements[0]
        self.assertIsInstance(let_min, LetStmt)
        self.assertIsInstance(let_min.value, IntLit)
        self.assertEqual(let_min.value.value, -9223372036854775808)

        let_x = program.functions[0].body.statements[1]
        self.assertIsInstance(let_x.value, BinaryOp)
        self.assertEqual(let_x.value.op, "+")
        self.assertEqual(let_x.value.right.op, "*")

        loop = program.functions[0].body.statements[2]
        self.assertIsInstance(loop, WhileStmt)
        if_stmt = loop.body.statements[0]
        self.assertIsInstance(if_stmt, IfStmt)
        self.assertEqual(len(if_stmt.branches), 2)
        self.assertIsNotNone(if_stmt.else_block)

    def test_failing_else_newline_missing_brace_and_unary_plus(self) -> None:
        with self.assertRaises(JanusError) as ctx1:
            _parse("fn main() {\n if true {\n }\n else {\n }\n}\n")
        self.assertIn("same line", ctx1.exception.message)

        with self.assertRaises(JanusError) as ctx2:
            _parse("fn main() {\n let x = 1\n")
        self.assertIn("unclosed block", ctx2.exception.message)

        with self.assertRaises(JanusError) as ctx3:
            _parse("fn main() {\n let x = +1\n}\n")
        self.assertIn("unary '+'", ctx3.exception.message)

        # v0.2: helper functions parse cleanly; bare statements at top level fail cleanly.
        helper_prog = _parse("fn helper() {\n}\n")
        self.assertEqual(helper_prog.functions[0].name, "helper")
        with self.assertRaises(JanusError) as ctx4:
            _parse("let x = 1\n")
        self.assertIn("expected top-level", ctx4.exception.message)

    def test_passing_braceless_single_statement_if_else_and_dangling_else(self) -> None:
        from compiler.ast_nodes import AssignStmt, ExprStmt, ReturnStmt

        src = """
fn sign(x: i64) -> i64 {
    if x < 0 return -1 else if x == 0 return 0 else return 1
}

fn multiline(x: i64) -> i64 {
    if x < 0
        return -10
    else if x == 0
        return 0
    else
        return 10
}

fn mixed(x: i64) -> i64 {
    if x == 1 {
        return 100
    } else return 200
}

fn main() {
    let mut r = 0
    let a = false
    let b = true
    if a if b r = 1 else r = 2
    print(r)

    let mut s = 0
    if true if false s = 1 else s = 2 else s = 3
    print(s)

    let mut t = 0
    if false if true t = 1 else t = 2 else t = 3
    print(t)

    if true return else print("skipped")
}
"""
        prog = _parse(src)
        sign_if = prog.functions[0].body.statements[0]
        self.assertIsInstance(sign_if, IfStmt)
        self.assertEqual(len(sign_if.branches), 2)
        self.assertIsInstance(sign_if.branches[0][1].statements[0], ReturnStmt)
        self.assertIsInstance(sign_if.branches[1][1].statements[0], ReturnStmt)
        self.assertIsInstance(sign_if.else_block.statements[0], ReturnStmt)

        multi_if = prog.functions[1].body.statements[0]
        self.assertIsInstance(multi_if, IfStmt)
        self.assertEqual(len(multi_if.branches), 2)
        self.assertIsNotNone(multi_if.else_block)

        mixed_if = prog.functions[2].body.statements[0]
        self.assertIsInstance(mixed_if, IfStmt)
        self.assertIsInstance(mixed_if.else_block.statements[0], ReturnStmt)

        # Dangling else binds to the nearest preceding 'if' (inner 'if b').
        outer_if = prog.functions[3].body.statements[3]
        self.assertIsInstance(outer_if, IfStmt)
        self.assertIsNone(outer_if.else_block)
        inner_if = outer_if.branches[0][1].statements[0]
        self.assertIsInstance(inner_if, IfStmt)
        self.assertIsNotNone(inner_if.else_block)
        self.assertIsInstance(inner_if.branches[0][1].statements[0], AssignStmt)
        self.assertIsInstance(inner_if.else_block.statements[0], AssignStmt)

        # Triple chain binds middle 'else' to inner 'if', final 'else' to outer 'if'.
        triple_outer = prog.functions[3].body.statements[6]
        self.assertIsInstance(triple_outer, IfStmt)
        self.assertIsNotNone(triple_outer.else_block)
        triple_inner = triple_outer.branches[0][1].statements[0]
        self.assertIsInstance(triple_inner, IfStmt)
        self.assertIsNotNone(triple_inner.else_block)

        # Void return before 'else'.
        void_if = prog.functions[3].body.statements[11]
        self.assertIsInstance(void_if, IfStmt)
        self.assertIsInstance(void_if.branches[0][1].statements[0], ReturnStmt)
        self.assertIsNone(void_if.branches[0][1].statements[0].value)
        self.assertIsInstance(void_if.else_block.statements[0], ExprStmt)

    def test_passing_braceless_if_e2e_native_and_browser(self) -> None:
        import os
        from pathlib import Path
        import subprocess
        import tempfile
        from compiler.cli import _compile_c_to_exe, compile_to_c
        from web.runner import run_janus

        src = """
fn classify(x: i64) -> i64 {
    if x < 0 return -1 else if x == 0 return 0 else return 1
}

fn dangling(a: bool, b: bool) -> i64 {
    let mut out = 0
    if a if b out = 1 else out = 2
    return out
}

fn multi(x: i64) -> String {
    if x > 0
        return "pos"
    else
        return "nonpos"
}

fn main() {
    print(classify(-5))
    print(classify(0))
    print(classify(9))
    print(dangling(false, true))
    print(dangling(true, false))
    print(dangling(true, true))
    print(multi(3))
    print(multi(0))
    if true let tmp = "arc_ok"
}
"""
        expected = "-1\n0\n1\n0\n2\n1\npos\nnonpos\n"
        c_code = compile_to_c(src, "braceless.jn")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("braceless.exe" if os.name == "nt" else "braceless")
            _compile_c_to_exe(c_code, exe, check_leaks=True)
            proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, expected)

        bres = run_janus(src, "", "braceless.jn")
        self.assertTrue(bres["ok"], bres["stderr"])
        self.assertEqual(bres["stdout"], expected)

    def test_failing_braceless_if_else_cases(self) -> None:
        bad_cases = [
            ("fn main() {\n    if true\n}\n", "expected statement"),
            ("fn main() {\n    if true\n        else print(1)\n}\n", "found 'else'"),
            ("fn main() {\n    if true print(1) else\n}\n", "expected statement"),
            ("fn main() {\n    if true print(1) else print(2) else print(3)\n}\n", "expected newline"),
            ("fn main() {\n    if true { print(1) else print(2) }\n}\n", "expected newline"),
            ("fn main() {\n    " + ("if true " * 400) + "print(1)\n}\n", "nesting"),
        ]
        for src, needle in bad_cases:
            with self.assertRaises(JanusError, msg=src) as ctx:
                _parse(src)
            self.assertIn(needle, ctx.exception.message.lower())


if __name__ == "__main__":
    unittest.main()
