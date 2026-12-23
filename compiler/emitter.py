"""C11 code emitter for JANUS v0.1.

All user-defined names are prefixed with 'jn_'. Expressions are lowered with
explicit temporary variables so generated C11 never relies on C's unspecified
evaluation order.
"""

from typing import List, Tuple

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
from compiler.checker import CheckResult

INT64_MIN = -(1 << 63)

BINOP_HELPERS = {
    "+": "jn_i64_add",
    "-": "jn_i64_sub",
    "*": "jn_i64_mul",
    "/": "jn_i64_div",
    "%": "jn_i64_mod",
}


def _c_type(janus_type: str) -> str:
    if janus_type == "i64":
        return "int64_t"
    if janus_type == "bool":
        return "bool"
    raise ValueError(f"unsupported C type mapping for '{janus_type}'")


def _c_string_literal(value: str) -> str:
    out = ['"']
    for ch in value:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _c_int_literal(value: int) -> str:
    if value == INT64_MIN:
        return "INT64_MIN"
    return f"INT64_C({value})"


class CEmitter:
    """Emits portable, warning-free C11 code for a type-checked v0.1 Program."""

    def __init__(self, check_result: CheckResult) -> None:
        self.check_result = check_result
        self.lines: List[str] = []
        self.tmp_counter = 0

    def _fresh_tmp(self) -> str:
        name = f"jn_tmp_{self.tmp_counter}"
        self.tmp_counter += 1
        return name

    def _user_name(self, name: str) -> str:
        return f"jn_{name}"

    def _emit_line(self, indent: int, text: str) -> None:
        self.lines.append(("    " * indent) + text)

    def emit(self, program: Program) -> str:
        self.lines = [
            "#include <stdbool.h>",
            "#include <stdint.h>",
            '#include "jn_runtime.h"',
            "",
            "static void jn_main(void) {",
        ]
        self._emit_block_contents(program.body, indent=1)
        self.lines.extend(
            [
                "}",
                "",
                "int main(void) {",
                "    jn_runtime_init();",
                "    jn_main();",
                "    return 0;",
                "}",
                "",
            ]
        )
        return "\n".join(self.lines)

    def _emit_block_contents(self, block: Block, indent: int) -> None:
        for stmt in block.statements:
            self._emit_stmt(stmt, indent)

    def _emit_stmt(self, stmt: Stmt, indent: int) -> None:
        if isinstance(stmt, LetStmt):
            var_type = self.check_result.stmt_var_types[id(stmt)]
            val_code = self._emit_expr(stmt.value, indent)
            self._emit_line(
                indent,
                f"{_c_type(var_type)} {self._user_name(stmt.name)} = {val_code};",
            )
        elif isinstance(stmt, AssignStmt):
            val_code = self._emit_expr(stmt.value, indent)
            self._emit_line(indent, f"{self._user_name(stmt.name)} = {val_code};")
        elif isinstance(stmt, IfStmt):
            self._emit_if_chain(stmt.branches, stmt.else_block, indent)
        elif isinstance(stmt, WhileStmt):
            self._emit_line(indent, "while (1) {")
            cond_code = self._emit_expr(stmt.condition, indent + 1)
            self._emit_line(indent + 1, f"if (!({cond_code})) {{")
            self._emit_line(indent + 2, "break;")
            self._emit_line(indent + 1, "}")
            self._emit_block_contents(stmt.body, indent + 1)
            self._emit_line(indent, "}")
        elif isinstance(stmt, ExprStmt):
            self._emit_expr_stmt(stmt.expr, indent)

    def _emit_if_chain(
        self,
        branches: List[Tuple[Expr, Block]],
        else_block: Block | None,
        indent: int,
    ) -> None:
        cond, block = branches[0]
        cond_code = self._emit_expr(cond, indent)
        self._emit_line(indent, f"if ({cond_code}) {{")
        self._emit_block_contents(block, indent + 1)
        if len(branches) > 1:
            self._emit_line(indent, "} else {")
            self._emit_if_chain(branches[1:], else_block, indent + 1)
            self._emit_line(indent, "}")
        elif else_block is not None:
            self._emit_line(indent, "} else {")
            self._emit_block_contents(else_block, indent + 1)
            self._emit_line(indent, "}")
        else:
            self._emit_line(indent, "}")

    def _emit_expr_stmt(self, expr: Expr, indent: int) -> None:
        if isinstance(expr, Call) and expr.name == "print":
            arg = expr.args[0]
            arg_type = self.check_result.expr_types[id(arg)]
            arg_code = self._emit_expr(arg, indent)
            if arg_type == "str_lit":
                self._emit_line(indent, f"jn_print_str({arg_code});")
            elif arg_type == "i64":
                self._emit_line(indent, f"jn_print_i64({arg_code});")
            elif arg_type == "bool":
                self._emit_line(indent, f"jn_print_bool({arg_code});")
            return
        code = self._emit_expr(expr, indent)
        self._emit_line(indent, f"(void)({code});")

    def _emit_expr(self, expr: Expr, indent: int) -> str:
        if isinstance(expr, IntLit):
            return _c_int_literal(expr.value)
        if isinstance(expr, BoolLit):
            return "true" if expr.value else "false"
        if isinstance(expr, StringLit):
            return _c_string_literal(expr.value)
        if isinstance(expr, VarRef):
            return self._user_name(expr.name)
        if isinstance(expr, UnaryOp):
            operand_code = self._emit_expr(expr.operand, indent)
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {tmp} = jn_i64_neg({operand_code});")
            return tmp
        if isinstance(expr, BinaryOp):
            # Guaranteed left-to-right evaluation via sequenced temporaries.
            left_t = self.check_result.expr_types[id(expr.left)]
            right_t = self.check_result.expr_types[id(expr.right)]
            left_code = self._emit_expr(expr.left, indent)
            left_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(left_t)} {left_tmp} = {left_code};")

            right_code = self._emit_expr(expr.right, indent)
            right_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(right_t)} {right_tmp} = {right_code};")

            res_tmp = self._fresh_tmp()
            if expr.op in BINOP_HELPERS:
                self._emit_line(
                    indent,
                    f"int64_t {res_tmp} = {BINOP_HELPERS[expr.op]}({left_tmp}, {right_tmp});",
                )
            else:
                self._emit_line(
                    indent,
                    f"bool {res_tmp} = ({left_tmp} {expr.op} {right_tmp});",
                )
            return res_tmp
        if isinstance(expr, Call):
            if expr.name == "read_int":
                tmp = self._fresh_tmp()
                self._emit_line(indent, f"int64_t {tmp} = jn_read_int();")
                return tmp
            if expr.name == "random":
                min_code = self._emit_expr(expr.args[0], indent)
                min_tmp = self._fresh_tmp()
                self._emit_line(indent, f"int64_t {min_tmp} = {min_code};")
                max_code = self._emit_expr(expr.args[1], indent)
                max_tmp = self._fresh_tmp()
                self._emit_line(indent, f"int64_t {max_tmp} = {max_code};")
                res_tmp = self._fresh_tmp()
                self._emit_line(indent, f"int64_t {res_tmp} = jn_random({min_tmp}, {max_tmp});")
                return res_tmp
            if expr.name == "print":
                self._emit_expr_stmt(expr, indent)
                return ""
        raise ValueError(f"unsupported expression node in emitter: {expr!r}")
