"""Tests for v0.1-03: JANUS lexer."""

import unittest

from compiler.diagnostics import JanusError
from compiler.lexer import Lexer


class TestLexer(unittest.TestCase):
    def test_passing_keywords_literals_comments_and_crlf(self) -> None:
        src = (
            "// comment line\r\n"
            "fn main() {\r\n"
            "    let mut x: i64 = 42 // trailing comment\r\n"
            '    print("hi\\n\\t\\"\\\\")\r\n'
            "    if x != 0 {\r\n"
            "        x = x - 1\r\n"
            "    }\r\n"
            "}\r\n"
        )
        tokens = Lexer(src, "test.jn").tokenize()
        kinds = [t.kind for t in tokens if t.kind != "NEWLINE"]
        self.assertEqual(
            kinds,
            [
                "FN", "IDENT", "LPAREN", "RPAREN", "LBRACE",
                "LET", "MUT", "IDENT", "COLON", "IDENT", "EQ", "INT",
                "IDENT", "LPAREN", "STRING", "RPAREN",
                "IF", "IDENT", "NEQ", "INT", "LBRACE",
                "IDENT", "EQ", "IDENT", "MINUS", "INT",
                "RBRACE",
                "RBRACE",
                "EOF",
            ],
        )
        str_tok = next(t for t in tokens if t.kind == "STRING")
        self.assertEqual(str_tok.value, 'hi\n\t"\\')

    def test_failing_semicolon_unterminated_string_and_bad_escape(self) -> None:
        with self.assertRaises(JanusError) as ctx1:
            Lexer("let x = 1;", "semi.jn").tokenize()
        self.assertIn("semicolons are not used", ctx1.exception.message)
        self.assertEqual((ctx1.exception.line, ctx1.exception.column), (1, 10))

        with self.assertRaises(JanusError) as ctx2:
            Lexer('print("unterminated\n', "str.jn").tokenize()
        self.assertIn("unterminated string literal", ctx2.exception.message)

        with self.assertRaises(JanusError) as ctx3:
            Lexer(r'print("bad \q escape")', "esc.jn").tokenize()
        self.assertIn("unknown escape sequence", ctx3.exception.message)

        with self.assertRaises(JanusError) as ctx4:
            Lexer("let x = 1_000", "num.jn").tokenize()
        self.assertIn("underscores in integer literals", ctx4.exception.message)


if __name__ == "__main__":
    unittest.main()
