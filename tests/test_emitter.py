"""Tests for v0.1-06: C11 emitter prefixing and evaluation order."""

import unittest

from compiler.checker import TypeChecker
from compiler.emitter import CEmitter
from compiler.lexer import Lexer
from compiler.parser import Parser


def _emit(src: str) -> str:
    prog = Parser(Lexer(src, "test.jn").tokenize()).parse()
    checked = TypeChecker().check(prog)
    return CEmitter(checked).emit(prog)


class TestEmitter(unittest.TestCase):
    def test_passing_jn_prefixing_and_left_to_right_temporaries(self) -> None:
        src = """
fn main() {
    let int = read_int() - read_int()
    print(int)
}
"""
        c_code = _emit(src)
        # C keyword 'int' is safely prefixed as 'jn_u_int' (disjoint from temps and runtime).
        self.assertIn("int64_t jn_u_int =", c_code)
        # Both read_int() calls are hoisted into separate ordered temporaries.
        self.assertEqual(c_code.count("jn_read_int()"), 2)
        self.assertIn("jn_i64_sub(", c_code)
        self.assertIn("jn_print_i64(jn_u_int);", c_code)

    def test_failing_to_depend_on_c_eval_order_in_while_and_else_if(self) -> None:
        src = """
fn main() {
    let mut x = 0
    while x < 2 {
        if x == 0 {
            print("zero")
        } else if read_int() == 1 {
            print("one")
        }
        x = x + 1
    }
}
"""
        c_code = _emit(src)
        # 'else if' condition must be emitted inside the else block so it short-circuits properly.
        self.assertIn("} else {\n", c_code)
        self.assertIn("while (1) {", c_code)
        self.assertIn("if (!(", c_code)


if __name__ == "__main__":
    unittest.main()
