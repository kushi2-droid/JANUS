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
        self.assertEqual(len(program.body.statements), 3)
        let_min = program.body.statements[0]
        self.assertIsInstance(let_min, LetStmt)
        self.assertIsInstance(let_min.value, IntLit)
        self.assertEqual(let_min.value.value, -9223372036854775808)

        let_x = program.body.statements[1]
        self.assertIsInstance(let_x.value, BinaryOp)
        self.assertEqual(let_x.value.op, "+")
        self.assertEqual(let_x.value.right.op, "*")

        loop = program.body.statements[2]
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

        with self.assertRaises(JanusError) as ctx4:
            _parse("fn helper() {\n}\n")
        self.assertIn("only 'fn main()'", ctx4.exception.message)


if __name__ == "__main__":
    unittest.main()
