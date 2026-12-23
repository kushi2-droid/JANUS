"""Static type checker, scope analyzer, and mutability checker for JANUS v0.1."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Set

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


@dataclass(frozen=True)
class Symbol:
    name: str
    typ: str
    mutable: bool
    line: int
    column: int


@dataclass(frozen=True)
class CheckResult:
    expr_types: Dict[int, str]
    stmt_var_types: Dict[int, str]


class TypeChecker:
    """Validates types, scopes, mutability, and built-in calls for v0.1."""

    def __init__(self) -> None:
        self.scopes: List[Dict[str, Symbol]] = []
        self.all_declared: Set[str] = set()
        self.expr_types: Dict[int, str] = {}
        self.stmt_var_types: Dict[int, str] = {}

    def check(self, program: Program) -> CheckResult:
        self._check_block(program.body)
        return CheckResult(expr_types=self.expr_types, stmt_var_types=self.stmt_var_types)

    def _lookup(self, name: str) -> Optional[Symbol]:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def _check_block(self, block: Block) -> None:
        self.scopes.append({})
        try:
            for stmt in block.statements:
                self._check_stmt(stmt)
        finally:
            self.scopes.pop()

    def _check_stmt(self, stmt: Stmt) -> None:
        if isinstance(stmt, LetStmt):
            self._check_let(stmt)
        elif isinstance(stmt, AssignStmt):
            self._check_assign(stmt)
        elif isinstance(stmt, IfStmt):
            for cond, block in stmt.branches:
                cond_type = self._check_expr(cond)
                if cond_type != "bool":
                    raise JanusError(
                        cond.file,
                        cond.line,
                        cond.column,
                        f"'if' condition must have type 'bool', found '{cond_type}'",
                        "use a comparison (like 'x < 10') or a bool literal",
                    )
                self._check_block(block)
            if stmt.else_block is not None:
                self._check_block(stmt.else_block)
        elif isinstance(stmt, WhileStmt):
            cond_type = self._check_expr(stmt.condition)
            if cond_type != "bool":
                raise JanusError(
                    stmt.condition.file,
                    stmt.condition.line,
                    stmt.condition.column,
                    f"'while' condition must have type 'bool', found '{cond_type}'",
                    "use a comparison (like 'x != 0') or a bool literal",
                )
            self._check_block(stmt.body)
        elif isinstance(stmt, ExprStmt):
            self._check_expr(stmt.expr)

    def _check_let(self, stmt: LetStmt) -> None:
        if stmt.name in self.all_declared:
            raise JanusError(
                stmt.file,
                stmt.line,
                stmt.column,
                f"variable '{stmt.name}' is already declared in this function (shadowing is forbidden in v0.1)",
                f"choose a different variable name instead of '{stmt.name}'",
            )
        val_type = self._check_expr(stmt.value)
        if val_type == "str_lit":
            raise JanusError(
                stmt.value.file,
                stmt.value.line,
                stmt.value.column,
                "string literals cannot be stored in variables in v0.1",
                "pass string literals directly to print(...); String arrives in v0.2",
            )
        if val_type == "unit":
            raise JanusError(
                stmt.value.file,
                stmt.value.line,
                stmt.value.column,
                "cannot bind a statement/call that returns no value",
                "initialize the variable with an 'i64' or 'bool' expression",
            )
        if stmt.type_ann is not None and stmt.type_ann != val_type:
            raise JanusError(
                stmt.value.file,
                stmt.value.line,
                stmt.value.column,
                f"type mismatch: expected '{stmt.type_ann}', found '{val_type}'",
                f"change the annotation to '{val_type}' or provide a '{stmt.type_ann}' value",
            )
        final_type = stmt.type_ann or val_type
        self.all_declared.add(stmt.name)
        self.scopes[-1][stmt.name] = Symbol(stmt.name, final_type, stmt.mutable, stmt.line, stmt.column)
        self.stmt_var_types[id(stmt)] = final_type

    def _check_assign(self, stmt: AssignStmt) -> None:
        sym = self._lookup(stmt.name)
        if sym is None:
            raise JanusError(
                stmt.file,
                stmt.line,
                stmt.column,
                f"cannot assign to undeclared variable '{stmt.name}'",
                f"declare it first with 'let mut {stmt.name} = ...'",
            )
        if not sym.mutable:
            raise JanusError(
                stmt.file,
                stmt.line,
                stmt.column,
                f"cannot assign to immutable variable '{stmt.name}'",
                f"change 'let {stmt.name}' to 'let mut {stmt.name}'",
            )
        val_type = self._check_expr(stmt.value)
        if val_type != sym.typ:
            raise JanusError(
                stmt.value.file,
                stmt.value.line,
                stmt.value.column,
                f"type mismatch in assignment to '{stmt.name}': expected '{sym.typ}', found '{val_type}'",
                f"assign a value of type '{sym.typ}'",
            )
        self.stmt_var_types[id(stmt)] = sym.typ

    def _check_expr(self, expr: Expr) -> str:
        typ = self._infer_expr(expr)
        self.expr_types[id(expr)] = typ
        return typ

    def _infer_expr(self, expr: Expr) -> str:
        if isinstance(expr, IntLit):
            return "i64"
        if isinstance(expr, BoolLit):
            return "bool"
        if isinstance(expr, StringLit):
            return "str_lit"
        if isinstance(expr, VarRef):
            sym = self._lookup(expr.name)
            if sym is None:
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"undeclared variable '{expr.name}'",
                    f"declare '{expr.name}' with 'let' before using it",
                )
            return sym.typ
        if isinstance(expr, UnaryOp):
            operand_type = self._check_expr(expr.operand)
            if expr.op == "-":
                if operand_type != "i64":
                    raise JanusError(
                        expr.file,
                        expr.line,
                        expr.column,
                        f"unary '-' requires 'i64', found '{operand_type}'",
                        "apply unary '-' only to integer expressions",
                    )
                return "i64"
            raise JanusError(expr.file, expr.line, expr.column, f"unsupported unary operator '{expr.op}'")
        if isinstance(expr, BinaryOp):
            left_t = self._check_expr(expr.left)
            right_t = self._check_expr(expr.right)
            if expr.op in ("+", "-", "*", "/", "%"):
                if left_t != "i64" or right_t != "i64":
                    raise JanusError(
                        expr.file,
                        expr.line,
                        expr.column,
                        f"operator '{expr.op}' requires two 'i64' operands, found '{left_t}' and '{right_t}'",
                        "use integer operands with arithmetic operators",
                    )
                return "i64"
            if expr.op in ("<", "<=", ">", ">="):
                if left_t != "i64" or right_t != "i64":
                    raise JanusError(
                        expr.file,
                        expr.line,
                        expr.column,
                        f"operator '{expr.op}' requires two 'i64' operands, found '{left_t}' and '{right_t}'",
                        "compare integer expressions with ordering operators",
                    )
                return "bool"
            if expr.op in ("==", "!="):
                if left_t != right_t or left_t not in ("i64", "bool"):
                    raise JanusError(
                        expr.file,
                        expr.line,
                        expr.column,
                        f"operator '{expr.op}' requires two matching 'i64' or 'bool' operands, found '{left_t}' and '{right_t}'",
                        "make both sides the same type ('i64' or 'bool')",
                    )
                return "bool"
            raise JanusError(expr.file, expr.line, expr.column, f"unsupported binary operator '{expr.op}'")
        if isinstance(expr, Call):
            return self._check_call(expr)
        raise JanusError(expr.file, expr.line, expr.column, "unsupported expression node")

    def _check_call(self, call: Call) -> str:
        if call.name == "print":
            if len(call.args) != 1:
                raise JanusError(
                    call.file,
                    call.line,
                    call.column,
                    f"print expects exactly 1 argument in v0.1, found {len(call.args)}",
                    "call print(value) with a single string literal, i64, or bool",
                )
            arg_t = self._check_expr(call.args[0])
            if arg_t not in ("str_lit", "i64", "bool"):
                raise JanusError(
                    call.args[0].file,
                    call.args[0].line,
                    call.args[0].column,
                    f"print cannot accept type '{arg_t}'",
                    "pass a string literal, 'i64', or 'bool'",
                )
            return "unit"

        if call.name == "read_int":
            if len(call.args) != 0:
                raise JanusError(
                    call.file,
                    call.line,
                    call.column,
                    f"read_int expects 0 arguments, found {len(call.args)}",
                    "call read_int()",
                )
            return "i64"

        if call.name == "random":
            if len(call.args) != 2:
                raise JanusError(
                    call.file,
                    call.line,
                    call.column,
                    f"random expects 2 arguments (min, max), found {len(call.args)}",
                    "call random(min, max) with two 'i64' values",
                )
            min_t = self._check_expr(call.args[0])
            max_t = self._check_expr(call.args[1])
            if min_t != "i64" or max_t != "i64":
                raise JanusError(
                    call.file,
                    call.line,
                    call.column,
                    f"random requires two 'i64' arguments, found '{min_t}' and '{max_t}'",
                    "pass two integer expressions to random(min, max)",
                )
            return "i64"

        raise JanusError(
            call.file,
            call.line,
            call.column,
            f"unknown function '{call.name}'",
            "v0.1 built-ins are print, read_int, and random",
        )
