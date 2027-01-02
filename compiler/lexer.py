"""Lexer for JANUS v0.2 source files (supports string interpolation)."""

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
    "struct",
    "return",
    "for",
    "in",
    "break",
    "continue",
    "weak",
    "and",
    "or",
    "not",
    "enum",
    "match",
    "none",
    "some",
    "ok",
    "err",
    "impl",
    "interface",
    "self",
    "import",
    "as",
    "extern",
    "unsafe",
}

STRING_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "\\": "\\",
    '"': '"',
}

CHAR_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "\\": "\\",
    "'": "'",
}

TWO_CHAR_TOKENS = {
    "==": "EQEQ",
    "!=": "NEQ",
    "<=": "LTE",
    ">=": "GTE",
    "->": "ARROW",
    "=>": "FATARROW",
    "..": "DOTDOT",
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
    "[": "LBRACKET",
    "]": "RBRACKET",
    ":": "COLON",
    ",": "COMMA",
    ".": "DOT",
    "?": "QUESTION",
    "|": "PIPE",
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

    def _scan_expr_until_rbrace(self, tokens: List[Token], open_line: int, open_col: int) -> None:
        """Scan tokens inside an interpolated string '{ ... }' expression."""
        brace_depth = 0
        while True:
            if self.pos >= self.length:
                raise JanusError(
                    self.file,
                    open_line,
                    open_col,
                    "unclosed '{' in interpolated string",
                    "add a matching '}' to close the interpolation",
                )
            ch = self._peek()
            start_line = self.line
            start_col = self.column

            if ch in (" ", "\t"):
                self._advance()
                continue
            if ch in ("\n", "\r"):
                raise JanusError(
                    self.file,
                    open_line,
                    open_col,
                    "unclosed '{' in interpolated string",
                    "close the interpolation before the end of the line",
                )
            if ch == "}" and brace_depth == 0:
                self._advance()
                return
            if ch == "{":
                brace_depth += 1
                self._advance()
                tokens.append(Token("LBRACE", "{", self.file, start_line, start_col))
                continue
            if ch == "}":
                brace_depth -= 1
                self._advance()
                tokens.append(Token("RBRACE", "}", self.file, start_line, start_col))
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
                self._emit_string(tokens, start_line, start_col)
                continue
            if ch == "'":
                self._advance()
                tokens.append(self._read_char(start_line, start_col))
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
                f"unexpected character '{ch}' in interpolated expression",
                "check the expression inside '{...}'",
            )

    def _emit_string(self, tokens: List[Token], start_line: int, start_col: int) -> None:
        # Opening quote already consumed.
        chars: List[str] = []
        has_interp = False
        fstr_tokens: List[Token] = []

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
                        r"use only \n, \t, \r, \\, or \"",
                    )
                self._advance()
                chars.append(STRING_ESCAPES[nxt])
                continue
            if ch == "{":
                if self._peek(1) == "{":
                    self._advance()
                    self._advance()
                    chars.append("{")
                    continue
                if not has_interp:
                    has_interp = True
                    fstr_tokens.append(Token("FSTR_BEGIN", "", self.file, start_line, start_col))
                if chars:
                    fstr_tokens.append(Token("FSTR_TEXT", "".join(chars), self.file, self.line, self.column))
                    chars = []
                open_line, open_col = self.line, self.column
                self._advance()  # consume '{'
                fstr_tokens.append(Token("FSTR_EXPR_START", "{", self.file, open_line, open_col))
                expr_tokens: List[Token] = []
                self._scan_expr_until_rbrace(expr_tokens, open_line, open_col)
                if not expr_tokens:
                    raise JanusError(
                        self.file,
                        open_line,
                        open_col,
                        "empty interpolation '{}' in string literal",
                        "put an expression inside '{...}' or write '{{}}' for literal braces",
                    )
                fstr_tokens.extend(expr_tokens)
                fstr_tokens.append(Token("FSTR_EXPR_END", "}", self.file, self.line, self.column))
                continue
            if ch == "}":
                if self._peek(1) == "}":
                    self._advance()
                    self._advance()
                    chars.append("}")
                    continue
                raise JanusError(
                    self.file,
                    self.line,
                    self.column,
                    "unmatched '}' in string literal",
                    "write '}}' for a literal closing brace",
                )
            if ch == '"':
                self._advance()
                if not has_interp:
                    tokens.append(Token("STRING", "".join(chars), self.file, start_line, start_col))
                else:
                    if chars:
                        fstr_tokens.append(Token("FSTR_TEXT", "".join(chars), self.file, self.line, self.column))
                    fstr_tokens.append(Token("FSTR_END", "", self.file, self.line, self.column))
                    tokens.extend(fstr_tokens)
                return
            self._advance()
            chars.append(ch)

    def _read_char(self, start_line: int, start_col: int) -> Token:
        # Opening single quote already consumed.
        ch = self._peek()
        if ch == "" or ch == "\n" or ch == "\r":
            raise JanusError(
                self.file,
                start_line,
                start_col,
                "unterminated char literal",
                "add a closing \"'\" character",
            )
        if ch == "'":
            raise JanusError(
                self.file,
                start_line,
                start_col,
                "empty char literal ''",
                "put exactly one character inside single quotes, e.g. 'a'",
            )
        if ch == "\\":
            esc_line, esc_col = self.line, self.column
            self._advance()
            nxt = self._peek()
            if nxt not in CHAR_ESCAPES:
                raise JanusError(
                    self.file,
                    esc_line,
                    esc_col,
                    f"unknown escape sequence '\\{nxt}' in char literal",
                    r"use only \n, \t, \r, \\, or \'",
                )
            self._advance()
            value = CHAR_ESCAPES[nxt]
        else:
            value = self._advance()
        if self._peek() != "'":
            raise JanusError(
                self.file,
                start_line,
                start_col,
                "char literal must contain exactly one character",
                "use double quotes \"...\" for multi-character strings",
            )
        self._advance()
        return Token("CHAR", value, self.file, start_line, start_col)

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
                    "underscores in integer literals are not supported",
                    "write the digits without '_'",
                )
            elif ch == "." and ("0" <= self._peek(1) <= "9"):
                # Decimal point followed by digit => f64 literal (leaves '..' range intact).
                chars.append(self._advance())
                while "0" <= self._peek() <= "9":
                    chars.append(self._advance())
                if self._peek() == ".":
                    raise JanusError(
                        self.file,
                        self.line,
                        self.column,
                        "invalid second '.' in f64 literal",
                        "use a single decimal point, e.g. 3.14",
                    )
                return Token("FLOAT", "".join(chars), self.file, start_line, start_col)
            elif ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
                raise JanusError(
                    self.file,
                    self.line,
                    self.column,
                    f"invalid suffix or prefix character '{ch}' in integer literal",
                    "use decimal digits (0-9) only",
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
                self._emit_string(tokens, start_line, start_col)
                continue

            if ch == "'":
                self._advance()
                tokens.append(self._read_char(start_line, start_col))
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
