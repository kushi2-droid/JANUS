"""Recursive-descent parser for JANUS v0.1."""

from typing import List, Optional, Tuple

from compiler.ast_nodes import (
    AssignStmt,
    BinaryOp,
    Block,
    BoolLit,
    Call,
    Expr,
    ExprStmt,
    IfStmt,
    IntLit,
    LetStmt,
    Program,
    Stmt,
    StringLit,
    UnaryOp,
    VarRef,
    WhileStmt,
)
from compiler.diagnostics import JanusError
from compiler.lexer import Token

INT64_MAX = (1 << 63) - 1
INT64_MIN_MAG = 1 << 63


class Parser:
    """Parses a token stream into a JANUS v0.1 Program AST."""

    def __init__(self, tokens: List[Token]) -> None:
        self.tokens = tokens
        self.pos = 0
        self.paren_depth = 0

    def _current(self) -> Token:
        return self.tokens[self.pos]

    def _peek(self, offset: int = 1) -> Token:
        idx = self.pos + offset
        if idx >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[idx]

    def _advance(self) -> Token:
        tok = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return tok

    def _skip_newlines(self) -> None:
        while self._current().kind == "NEWLINE":
            self._advance()

    def _expect(self, kind: str, message: str, fix: Optional[str] = None) -> Token:
        tok = self._current()
        if tok.kind != kind:
            raise JanusError(tok.file, tok.line, tok.column, message, fix)
        return self._advance()

    def _expect_stmt_end(self) -> None:
        tok = self._current()
        if tok.kind == "NEWLINE":
            self._skip_newlines()
            return
        if tok.kind == "RBRACE":
            return
        raise JanusError(
            tok.file,
            tok.line,
            tok.column,
            f"expected newline after statement, found '{tok.value or tok.kind}'",
            "put each statement on its own line",
        )

    def parse(self) -> Program:
        self._skip_newlines()
        fn_tok = self._current()
        if fn_tok.kind != "FN":
            raise JanusError(
                fn_tok.file,
                fn_tok.line,
                fn_tok.column,
                "expected 'fn main() { ... }'",
                "start your v0.1 program with 'fn main() {'",
            )
        self._advance()
        name_tok = self._expect(
            "IDENT",
            "expected function name 'main'",
            "use 'fn main() { ... }'",
        )
        if name_tok.value != "main":
            raise JanusError(
                name_tok.file,
                name_tok.line,
                name_tok.column,
                f"only 'fn main()' is supported in v0.1 (found '{name_tok.value}')",
                "put your code inside 'fn main()' for v0.1; user functions arrive in v0.2",
            )
        self._expect("LPAREN", "expected '(' after 'main'", "use 'fn main() { ... }'")
        if self._current().kind != "RPAREN":
            tok = self._current()
            raise JanusError(
                tok.file,
                tok.line,
                tok.column,
                "'main' does not take parameters in v0.1",
                "remove parameters so it reads 'fn main()'",
            )
        self._advance()
        body = self._parse_block()
        self._skip_newlines()
        if self._current().kind != "EOF":
            tok = self._current()
            raise JanusError(
                tok.file,
                tok.line,
                tok.column,
                f"unexpected token '{tok.value or tok.kind}' after 'fn main()'",
                "only a single 'fn main()' is allowed in v0.1",
            )
        return Program(body=body, file=fn_tok.file, line=fn_tok.line, column=fn_tok.column)

    def _parse_block(self) -> Block:
        lbrace = self._expect("LBRACE", "expected '{' to start block", "add '{' before the block body")
        self._skip_newlines()
        stmts: List[Stmt] = []
        while self._current().kind != "RBRACE":
            if self._current().kind == "EOF":
                raise JanusError(
                    self._current().file,
                    self._current().line,
                    self._current().column,
                    "unclosed block: expected '}'",
                    "add a matching '}'",
                )
            stmts.append(self._parse_statement())
            self._skip_newlines()
        self._advance()  # consume '}'
        return Block(statements=stmts, file=lbrace.file, line=lbrace.line, column=lbrace.column)

    def _parse_statement(self) -> Stmt:
        tok = self._current()
        if tok.kind == "LET":
            return self._parse_let()
        if tok.kind == "IF":
            return self._parse_if()
        if tok.kind == "WHILE":
            return self._parse_while()
        if tok.kind == "ELSE":
            raise JanusError(
                tok.file,
                tok.line,
                tok.column,
                "'else' must follow '}' on the same line",
                "write '} else {' on the same line",
            )
        if tok.kind == "IDENT" and self._peek().kind == "EQ":
            return self._parse_assign()
        expr = self._parse_expr()
        self._expect_stmt_end()
        return ExprStmt(expr=expr, file=tok.file, line=tok.line, column=tok.column)

    def _parse_let(self) -> LetStmt:
        let_tok = self._advance()
        mutable = False
        if self._current().kind == "MUT":
            mutable = True
            self._advance()
        name_tok = self._expect(
            "IDENT",
            "expected variable name after 'let'",
            "provide a valid identifier name",
        )
        type_ann: Optional[str] = None
        if self._current().kind == "COLON":
            self._advance()
            type_tok = self._current()
            if type_tok.kind != "IDENT" or type_tok.value not in ("i64", "bool"):
                raise JanusError(
                    type_tok.file,
                    type_tok.line,
                    type_tok.column,
                    f"unknown type '{type_tok.value or type_tok.kind}' in v0.1",
                    "use 'i64' or 'bool'",
                )
            type_ann = type_tok.value
            self._advance()
        self._expect("EQ", "expected '=' in let binding", "initialize the variable with '= <value>'")
        value = self._parse_expr()
        self._expect_stmt_end()
        return LetStmt(
            name=name_tok.value,
            mutable=mutable,
            type_ann=type_ann,
            value=value,
            file=let_tok.file,
            line=let_tok.line,
            column=let_tok.column,
        )

    def _parse_assign(self) -> AssignStmt:
        name_tok = self._advance()
        self._expect("EQ", "expected '=' in assignment")
        value = self._parse_expr()
        self._expect_stmt_end()
        return AssignStmt(
            name=name_tok.value,
            value=value,
            file=name_tok.file,
            line=name_tok.line,
            column=name_tok.column,
        )

    def _parse_if(self) -> IfStmt:
        if_tok = self._advance()
        cond = self._parse_expr()
        block = self._parse_block()
        branches: List[Tuple[Expr, Block]] = [(cond, block)]
        else_block: Optional[Block] = None

        # OQ-8: 'else' MUST be on the same line as '}', so do NOT skip newlines here.
        while self._current().kind == "ELSE":
            self._advance()
            if self._current().kind == "IF":
                self._advance()
                elif_cond = self._parse_expr()
                elif_block = self._parse_block()
                branches.append((elif_cond, elif_block))
            else:
                else_block = self._parse_block()
                break

        return IfStmt(
            branches=branches,
            else_block=else_block,
            file=if_tok.file,
            line=if_tok.line,
            column=if_tok.column,
        )

    def _parse_while(self) -> WhileStmt:
        while_tok = self._advance()
        cond = self._parse_expr()
        body = self._parse_block()
        return WhileStmt(
            condition=cond,
            body=body,
            file=while_tok.file,
            line=while_tok.line,
            column=while_tok.column,
        )

    def _parse_expr(self) -> Expr:
        return self._parse_equality()

    def _parse_equality(self) -> Expr:
        expr = self._parse_comparison()
        while self._current().kind in ("EQEQ", "NEQ"):
            op_tok = self._advance()
            right = self._parse_comparison()
            expr = BinaryOp(op_tok.value, expr, right, op_tok.file, op_tok.line, op_tok.column)
        return expr

    def _parse_comparison(self) -> Expr:
        expr = self._parse_term()
        while self._current().kind in ("LT", "LTE", "GT", "GTE"):
            op_tok = self._advance()
            right = self._parse_term()
            expr = BinaryOp(op_tok.value, expr, right, op_tok.file, op_tok.line, op_tok.column)
        return expr

    def _parse_term(self) -> Expr:
        expr = self._parse_factor()
        while self._current().kind in ("PLUS", "MINUS"):
            op_tok = self._advance()
            right = self._parse_factor()
            expr = BinaryOp(op_tok.value, expr, right, op_tok.file, op_tok.line, op_tok.column)
        return expr

    def _parse_factor(self) -> Expr:
        expr = self._parse_unary()
        while self._current().kind in ("STAR", "SLASH", "PERCENT"):
            op_tok = self._advance()
            right = self._parse_unary()
            expr = BinaryOp(op_tok.value, expr, right, op_tok.file, op_tok.line, op_tok.column)
        return expr

    def _parse_unary(self) -> Expr:
        tok = self._current()
        if tok.kind == "MINUS":
            self._advance()
            # OQ-2: special-case unary '-' directly on 9223372036854775808 (INT64_MIN).
            if self._current().kind == "INT" and self._current().value == str(INT64_MIN_MAG):
                self._advance()
                return IntLit(-INT64_MIN_MAG, tok.file, tok.line, tok.column)
            operand = self._parse_unary()
            return UnaryOp("-", operand, tok.file, tok.line, tok.column)
        if tok.kind == "PLUS":
            raise JanusError(
                tok.file,
                tok.line,
                tok.column,
                "unary '+' is not supported in v0.1",
                "remove the leading '+'",
            )
        return self._parse_primary()

    def _parse_primary(self) -> Expr:
        if self.paren_depth > 0:
            self._skip_newlines()
        tok = self._current()
        if tok.kind == "INT":
            self._advance()
            val = int(tok.value)
            if val > INT64_MAX:
                raise JanusError(
                    tok.file,
                    tok.line,
                    tok.column,
                    f"integer literal '{tok.value}' exceeds i64 maximum ({INT64_MAX})",
                    "use a value within the signed 64-bit integer range",
                )
            return IntLit(val, tok.file, tok.line, tok.column)
        if tok.kind == "TRUE":
            self._advance()
            return BoolLit(True, tok.file, tok.line, tok.column)
        if tok.kind == "FALSE":
            self._advance()
            return BoolLit(False, tok.file, tok.line, tok.column)
        if tok.kind == "STRING":
            self._advance()
            return StringLit(tok.value, tok.file, tok.line, tok.column)
        if tok.kind == "IDENT":
            self._advance()
            if self._current().kind == "LPAREN":
                return self._parse_call(tok)
            return VarRef(tok.value, tok.file, tok.line, tok.column)
        if tok.kind == "LPAREN":
            self._advance()
            self.paren_depth += 1
            try:
                self._skip_newlines()
                expr = self._parse_expr()
                self._skip_newlines()
                self._expect("RPAREN", "expected ')' to close grouped expression", "add a matching ')'")
            finally:
                self.paren_depth -= 1
            return expr
        raise JanusError(
            tok.file,
            tok.line,
            tok.column,
            f"expected expression, found '{tok.value or tok.kind}'",
            "provide a literal, variable name, function call, or parenthesized expression",
        )

    def _parse_call(self, name_tok: Token) -> Call:
        self._expect("LPAREN", "expected '(' to start function call")
        args: List[Expr] = []
        self.paren_depth += 1
        try:
            self._skip_newlines()
            if self._current().kind != "RPAREN":
                args.append(self._parse_expr())
                self._skip_newlines()
                while self._current().kind == "COMMA":
                    self._advance()
                    self._skip_newlines()
                    args.append(self._parse_expr())
                    self._skip_newlines()
            self._expect("RPAREN", "expected ')' after call arguments", "add a matching ')'")
        finally:
            self.paren_depth -= 1
        return Call(name=name_tok.value, args=args, file=name_tok.file, line=name_tok.line, column=name_tok.column)
