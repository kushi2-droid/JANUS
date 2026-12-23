"""Tests for v0.1-05: JANUS type checker, scoping, and mutability rules."""

import unittest

from compiler.checker import TypeChecker
from compiler.diagnostics import JanusError
from compiler.lexer import Lexer
from compiler.parser import Parser


def _check(src: str, file: str = "test.jn"):
    prog = Parser(Lexer(src, file).tokenize()).parse()
    return TypeChecker().check(prog)


class TestTypeChecker(unittest.TestCase):
    def test_passing_guessing_game_and_annotations(self) -> None:
        src = """
fn main() {
    let mut guess: i64 = 0
    let secret = random(1, 100)
    let done: bool = false
    while guess != secret {
        guess = read_int()
        if guess < secret {
            print("Too low")
        } else if guess > secret {
            print("Too high")
        }
    }
    print(done)
    print("Correct!")
}
"""
        result = _check(src)
        self.assertGreater(len(result.expr_types), 0)

    def test_failing_immutability_type_mismatch_shadowing_and_builtins(self) -> None:
        with self.assertRaises(JanusError) as ctx1:
            _check("fn main() {\n let x = 1\n x = 2\n}\n")
        self.assertIn("immutable", ctx1.exception.message)
        self.assertIn("let mut x", ctx1.exception.fix or "")

        with self.assertRaises(JanusError) as ctx2:
            _check("fn main() {\n if 1 {\n print(1)\n }\n}\n")
        self.assertIn("must have type 'bool'", ctx2.exception.message)

        # v0.2: Strings are first-class ARC-managed values.
        _check('fn main() {\n let s = "hi"\n print(s)\n}\n')

        with self.assertRaises(JanusError) as ctx3:
            _check("fn main() {\n let xs = []\n}\n")
        self.assertIn("requires a type annotation", ctx3.exception.message)

        with self.assertRaises(JanusError) as ctx4:
            _check("fn main() {\n let x = 1\n if true {\n let x = 2\n }\n}\n")
        self.assertIn("shadowing is forbidden", ctx4.exception.message)

        with self.assertRaises(JanusError) as ctx5:
            _check("fn main() {\n let r = random(1)\n}\n")
        self.assertIn("expects 2 arguments", ctx5.exception.message)


if __name__ == "__main__":
    unittest.main()
