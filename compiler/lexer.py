"""Lexer for JANUS v0.1 source files."""

from dataclasses import dataclass
from typing import List

from compiler.diagnostics import JanusError

KEYWORDS = {
    "fn",
    "let",
    "mut",
    "if",
    "else",
    "while",
    "true",
    "false",
}

STRING_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "\\": "\\",
    '"': '"',
}

TWO_CHAR_TOKENS = {
    "==": "EQEQ",
    "!=": "NEQ",
    "<=": "LTE",
    ">=": "GTE",
}

ONE_CHAR_TOKENS = {
    "+": "PLUS",
    "-": "MINUS",
    "*": "STAR",
    "/": "SLASH",
    "%": "PERCENT",
    "<": "LT",
    ">": "GT",
    "=": "EQ",
    "(": "LPAREN",
    ")": "RPAREN",
    "{": "LBRACE",
    "}": "RBRACE",
    ":": "COLON",
    ",": "COMMA",
}


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    file: str
    line: int
    column: int


class Lexer:
    """Converts JANUS source text into a flat list of Tokens."""

    def __init__(self, source: str, file: str = "<input>") -> None:
        self.source = source
        self.file = file
        self.length = len(source)
        self.pos = 0
        self.line = 1
        self.column = 1

    def _peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        if idx >= self.length:
            return ""
        return self.source[idx]

    def _advance(self) -> str:
        ch = self.source[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return ch

    def _read_string(self, start_line: int, start_col: int) -> Token:
        # Opening quote already consumed.
        chars: List[str] = []
        while True:
            ch = self._peek()
            if ch == "" or ch == "\n" or ch == "\r":
                raise JanusError(
                    self.file,
                    start_line,
                    start_col,
                    "unterminated string literal",
                    'add a closing \'"\' before the end of the line',
                )
            if ch == "\\":
                esc_line = self.line
                esc_col = self.column
                self._advance()
                nxt = self._peek()
                if nxt == "" or nxt == "\n" or nxt == "\r":
                    raise JanusError(
                        self.file,
                        start_line,
                        start_col,
                        "unterminated string literal",
                        'add a closing \'"\' before the end of the line',
                    )
                if nxt not in STRING_ESCAPES:
                    raise JanusError(
                        self.file,
                        esc_line,
                        esc_col,
                        f"unknown escape sequence '\\{nxt}' in string literal",
                        r"use only \n, \t, \r, \\, or \" in v0.1",
                    )
                self._advance()
                chars.append(STRING_ESCAPES[nxt])
                continue
            if ch == '"':
                self._advance()
                return Token("STRING", "".join(chars), self.file, start_line, start_col)
            self._advance()
            chars.append(ch)

    def _read_number(self, start_line: int, start_col: int) -> Token:
        chars: List[str] = []
        while True:
            ch = self._peek()
            if "0" <= ch <= "9":
                chars.append(self._advance())
            elif ch == "_":
                raise JanusError(
                    self.file,
                    self.line,
                    self.column,
                    "underscores in integer literals are not supported in v0.1",
                    "write the digits without '_'",
                )
            elif ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
                raise JanusError(
                    self.file,
                    self.line,
                    self.column,
                    f"invalid suffix or prefix character '{ch}' in integer literal",
                    "use decimal digits (0-9) only in v0.1",
                )
            else:
                break
        return Token("INT", "".join(chars), self.file, start_line, start_col)

    def _read_ident_or_keyword(self, start_line: int, start_col: int) -> Token:
        chars: List[str] = []
        while True:
            ch = self._peek()
            if ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9") or ch == "_":
                chars.append(self._advance())
            else:
                break
        text = "".join(chars)
        kind = text.upper() if text in KEYWORDS else "IDENT"
        return Token(kind, text, self.file, start_line, start_col)

    def tokenize(self) -> List[Token]:
        tokens: List[Token] = []
        while self.pos < self.length:
            ch = self._peek()
            start_line = self.line
            start_col = self.column

            if ch in (" ", "\t"):
                self._advance()
                continue

            if ch == "\r":
                self._advance()
                if self._peek() == "\n":
                    self._advance()
                else:
                    self.line += 1
                    self.column = 1
                tokens.append(Token("NEWLINE", "\n", self.file, start_line, start_col))
                continue

            if ch == "\n":
                self._advance()
                tokens.append(Token("NEWLINE", "\n", self.file, start_line, start_col))
                continue

            if ch == "/" and self._peek(1) == "/":
                while self.pos < self.length and self._peek() not in ("\n", "\r"):
                    self._advance()
                continue

            if ch == ";":
                raise JanusError(
                    self.file,
                    start_line,
                    start_col,
                    "semicolons are not used in JANUS",
                    "remove ';' — a newline ends a statement",
                )

            two = ch + self._peek(1)
            if two in TWO_CHAR_TOKENS:
                self._advance()
                self._advance()
                tokens.append(Token(TWO_CHAR_TOKENS[two], two, self.file, start_line, start_col))
                continue

            if ch in ONE_CHAR_TOKENS:
                self._advance()
                tokens.append(Token(ONE_CHAR_TOKENS[ch], ch, self.file, start_line, start_col))
                continue

            if ch == '"':
                self._advance()
                tokens.append(self._read_string(start_line, start_col))
                continue

            if "0" <= ch <= "9":
                tokens.append(self._read_number(start_line, start_col))
                continue

            if ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ch == "_":
                tokens.append(self._read_ident_or_keyword(start_line, start_col))
                continue

            raise JanusError(
                self.file,
                start_line,
                start_col,
                f"unexpected character '{ch}'",
                "remove this character or check operator syntax",
            )

        tokens.append(Token("EOF", "", self.file, self.line, self.column))
        return tokens
