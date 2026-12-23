"""C11 code emitter with single-threaded ARC lowering for JANUS v0.2.

Ownership invariant:
- Every emitted expression of an ARC-strong type (String, [T], struct) produces
  an OWNED (+1) temporary C value that the caller must either move into a
  binding/slot or release with jn_arc_release.
- Every emitted expression of a weak type produces a weak-retained (+1) pointer
  that the caller must either move into a weak binding/slot or release with
  jn_arc_weak_release.
- Reassignment and self-assignment always retain the new value BEFORE
  releasing the old value.
- Scope exit, early return, break, and continue emit exact reverse-order
  cleanup for all active ARC/weak local bindings in the exited scopes.
"""

from typing import List, Optional, Tuple

from compiler.ast_nodes import (
    AssignStmt,
    BinaryOp,
    Block,
    BoolLit,
    BreakStmt,
    Call,
    CharLit,
    ContinueStmt,
    Expr,
    ExprStmt,
    FieldAccess,
    FloatLit,
    FnDecl,
    ForStmt,
    IfStmt,
    IndexAccess,
    IntLit,
    InterpString,
    LetStmt,
    ListLit,
    Program,
    ReturnStmt,
    Stmt,
    StringLit,
    StructDecl,
    StructLit,
    UnaryOp,
    VarRef,
    WhileStmt,
)
from compiler.checker import (
    BOOL,
    CHAR,
    F64,
    I64,
    STRING,
    UNIT,
    CheckResult,
    ListTypeVal,
    StructTypeVal,
    TypeVal,
    WeakTypeVal,
    is_arc_strong,
    is_weak,
)

INT64_MIN = -(1 << 63)

BINOP_HELPERS = {
    "+": "jn_i64_add",
    "-": "jn_i64_sub",
    "*": "jn_i64_mul",
    "/": "jn_i64_div",
    "%": "jn_i64_mod",
}


def _c_type(typ: TypeVal) -> str:
    if typ == I64:
        return "int64_t"
    if typ == F64:
        return "double"
    if typ == CHAR:
        return "uint32_t"
    if typ == BOOL:
        return "bool"
    if typ == STRING:
        return "JnString *"
    if isinstance(typ, ListTypeVal):
        return "JnList *"
    if isinstance(typ, StructTypeVal):
        return f"struct jn_{typ.name} *"
    if isinstance(typ, WeakTypeVal):
        return f"struct jn_{typ.target.name} *"
    if typ == UNIT:
        return "void"
    raise ValueError(f"unsupported C type mapping for '{typ}'")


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


def _arc_kind(typ: TypeVal) -> Optional[str]:
    if is_arc_strong(typ):
        return "strong"
    if is_weak(typ):
        return "weak"
    return None


class CEmitter:
    """Emits portable, warning-free C11 code for a type-checked v0.2 Program."""

    def __init__(self, check_result: CheckResult) -> None:
        self.check = check_result
        self.lines: List[str] = []
        self.tmp_counter = 0
        # Stack of lexical scope frames; each entry is (c_name, "strong"|"weak").
        self.scope_stack: List[List[Tuple[str, str]]] = []
        # Stack of scope_stack lengths marking the base of active loops.
        self.loop_scope_bases: List[int] = []
        self.current_fn_return: TypeVal = UNIT

    def _fresh_tmp(self) -> str:
        name = f"jn_tmp_{self.tmp_counter}"
        self.tmp_counter += 1
        return name

    def _user_name(self, name: str) -> str:
        return f"jn_{name}"

    def _emit_line(self, indent: int, text: str) -> None:
        self.lines.append(("    " * indent) + text)

    def _emit_release_var(self, c_name: str, kind: str, indent: int) -> None:
        if kind == "strong":
            self._emit_line(indent, f"jn_arc_release((JnHeader *){c_name});")
        elif kind == "weak":
            self._emit_line(indent, f"jn_arc_weak_release((JnHeader *){c_name});")

    def _emit_release_if_arc(self, c_expr: str, typ: TypeVal, indent: int) -> None:
        kind = _arc_kind(typ)
        if kind is not None:
            self._emit_release_var(c_expr, kind, indent)

    def _emit_scope_cleanup(self, from_depth: int, indent: int) -> None:
        for frame in reversed(self.scope_stack[from_depth:]):
            for c_name, kind in reversed(frame):
                self._emit_release_var(c_name, kind, indent)

    def _track_local(self, c_name: str, typ: TypeVal) -> None:
        kind = _arc_kind(typ)
        if kind is not None:
            self.scope_stack[-1].append((c_name, kind))

    def _emit_struct_defs(self, structs: List[StructDecl]) -> None:
        # Forward declarations first so cyclic structs compile cleanly.
        for s in structs:
            self._emit_line(0, f"typedef struct jn_{s.name} jn_{s.name};")
        if structs:
            self._emit_line(0, "")

        for s in structs:
            info = self.check.structs[s.name]
            self._emit_line(0, f"struct jn_{s.name} {{")
            self._emit_line(1, "JnHeader header;")
            for f in info.fields:
                self._emit_line(1, f"{_c_type(f.typ)} jn_{f.name};")
            self._emit_line(0, "};")
            self._emit_line(0, "")

            self._emit_line(0, f"static void jn_{s.name}_drop(void *jn_raw) {{")
            self._emit_line(1, f"struct jn_{s.name} *jn_self = (struct jn_{s.name} *)jn_raw;")
            has_arc_field = False
            for f in info.fields:
                if f.is_weak:
                    has_arc_field = True
                    self._emit_line(1, f"jn_arc_weak_release((JnHeader *)jn_self->jn_{f.name});")
                    self._emit_line(1, f"jn_self->jn_{f.name} = NULL;")
                elif is_arc_strong(f.typ):
                    has_arc_field = True
                    self._emit_line(1, f"jn_arc_release((JnHeader *)jn_self->jn_{f.name});")
                    self._emit_line(1, f"jn_self->jn_{f.name} = NULL;")
            if not has_arc_field:
                self._emit_line(1, "(void)jn_self;")
            self._emit_line(0, "}")
            self._emit_line(0, "")

    def _fn_signature_c(self, fn: FnDecl) -> str:
        sig = self.check.functions[fn.name]
        ret = _c_type(sig.return_type)
        if not sig.params:
            return f"static {ret} jn_{fn.name}(void)"
        params_c = ", ".join(f"{_c_type(pt)} jn_{pn}" for pn, pt in sig.params)
        return f"static {ret} jn_{fn.name}({params_c})"

    def emit(self, program: Program) -> str:
        self.lines = [
            "#include <stdbool.h>",
            "#include <stdint.h>",
            '#include "jn_runtime.h"',
            '#include "jn_arc.h"',
            '#include "jn_string.h"',
            '#include "jn_list.h"',
            '#include "jn_term.h"',
            "",
        ]
        self._emit_struct_defs(program.structs)

        # Forward declarations for all functions (supports forward calls & mutual recursion).
        for fn in program.functions:
            self._emit_line(0, f"{self._fn_signature_c(fn)};")
        self._emit_line(0, "")

        for fn in program.functions:
            self._emit_function(fn)

        self.lines.extend(
            [
                "int main(void) {",
                "    jn_runtime_init();",
                "    jn_main();",
                "    return 0;",
                "}",
                "",
            ]
        )
        return "\n".join(self.lines)

    def _emit_function(self, fn: FnDecl) -> None:
        sig = self.check.functions[fn.name]
        self.current_fn_return = sig.return_type
        self.scope_stack = [[]]
        self.loop_scope_bases = []

        self._emit_line(0, f"{self._fn_signature_c(fn)} {{")
        # Retain ARC/weak parameters inside the function so aliasing is always safe.
        for pname, ptype in sig.params:
            c_name = self._user_name(pname)
            if is_arc_strong(ptype):
                self._emit_line(1, f"jn_arc_retain((JnHeader *){c_name});")
                self.scope_stack[-1].append((c_name, "strong"))
            elif is_weak(ptype):
                self._emit_line(1, f"jn_arc_weak_retain((JnHeader *){c_name});")
                self.scope_stack[-1].append((c_name, "weak"))

        for stmt in fn.body.statements:
            self._emit_stmt(stmt, indent=1)

        # Cleanup on normal function exit (skip unreachable cleanup only when void/non-return).
        if sig.return_type == UNIT:
            self._emit_scope_cleanup(0, indent=1)
        self._emit_line(0, "}")
        self._emit_line(0, "")
        self.scope_stack.pop()

    def _emit_block(self, block: Block, indent: int) -> None:
        self.scope_stack.append([])
        for stmt in block.statements:
            self._emit_stmt(stmt, indent)
        self._emit_scope_cleanup(len(self.scope_stack) - 1, indent)
        self.scope_stack.pop()

    def _emit_stmt(self, stmt: Stmt, indent: int) -> None:
        if isinstance(stmt, LetStmt):
            var_type = self.check.stmt_var_types[id(stmt)]
            val_code = self._emit_expr(stmt.value, indent)
            c_name = self._user_name(stmt.name)
            if is_weak(var_type) and is_arc_strong(self.check.expr_types[id(stmt.value)]):
                # Assigning a strong struct to a weak local: weak-retain, then release strong temp.
                self._emit_line(indent, f"{_c_type(var_type)} {c_name} = {val_code};")
                self._emit_line(indent, f"jn_arc_weak_retain((JnHeader *){c_name});")
                self._emit_line(indent, f"jn_arc_release((JnHeader *){c_name});")
            else:
                self._emit_line(indent, f"{_c_type(var_type)} {c_name} = {val_code};")
            self._track_local(c_name, var_type)
        elif isinstance(stmt, AssignStmt):
            self._emit_assign(stmt, indent)
        elif isinstance(stmt, IfStmt):
            self._emit_if_chain(stmt.branches, stmt.else_block, indent)
        elif isinstance(stmt, WhileStmt):
            self._emit_line(indent, "while (1) {")
            cond_code = self._emit_expr(stmt.condition, indent + 1)
            self._emit_line(indent + 1, f"if (!({cond_code})) {{")
            self._emit_line(indent + 2, "break;")
            self._emit_line(indent + 1, "}")
            self.loop_scope_bases.append(len(self.scope_stack))
            self._emit_block(stmt.body, indent + 1)
            self.loop_scope_bases.pop()
            self._emit_line(indent, "}")
        elif isinstance(stmt, ForStmt):
            self._emit_for(stmt, indent)
        elif isinstance(stmt, BreakStmt):
            self._emit_scope_cleanup(self.loop_scope_bases[-1], indent)
            self._emit_line(indent, "break;")
        elif isinstance(stmt, ContinueStmt):
            self._emit_scope_cleanup(self.loop_scope_bases[-1], indent)
            self._emit_line(indent, "continue;")
        elif isinstance(stmt, ReturnStmt):
            if stmt.value is None:
                self._emit_scope_cleanup(0, indent)
                self._emit_line(indent, "return;")
            else:
                ret_code = self._emit_expr(stmt.value, indent)
                ret_tmp = self._fresh_tmp()
                ret_t = self.check.expr_types[id(stmt.value)]
                if is_weak(self.current_fn_return) and is_arc_strong(ret_t):
                    self._emit_line(indent, f"{_c_type(self.current_fn_return)} {ret_tmp} = {ret_code};")
                    self._emit_line(indent, f"jn_arc_weak_retain((JnHeader *){ret_tmp});")
                    self._emit_line(indent, f"jn_arc_release((JnHeader *){ret_tmp});")
                else:
                    self._emit_line(indent, f"{_c_type(self.current_fn_return)} {ret_tmp} = {ret_code};")
                self._emit_scope_cleanup(0, indent)
                self._emit_line(indent, f"return {ret_tmp};")
        elif isinstance(stmt, ExprStmt):
            self._emit_expr_stmt(stmt.expr, indent)

    def _emit_for(self, stmt: ForStmt, indent: int) -> None:
        iter_t = self.check.for_iter_types[id(stmt)]
        c_var = self._user_name(stmt.var_name)
        idx_tmp = self._fresh_tmp()

        if stmt.end_expr is not None:
            start_code = self._emit_expr(stmt.start_or_iter, indent)
            start_tmp = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {start_tmp} = {start_code};")
            end_code = self._emit_expr(stmt.end_expr, indent)
            end_tmp = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {end_tmp} = {end_code};")
            self._emit_line(indent, f"for (int64_t {idx_tmp} = {start_tmp}; {idx_tmp} < {end_tmp}; {idx_tmp}++) {{")
            self._emit_line(indent + 1, f"int64_t {c_var} = {idx_tmp};")
            self.scope_stack.append([])
            self.loop_scope_bases.append(len(self.scope_stack) - 1)
            for s in stmt.body.statements:
                self._emit_stmt(s, indent + 1)
            self._emit_scope_cleanup(len(self.scope_stack) - 1, indent + 1)
            self.loop_scope_bases.pop()
            self.scope_stack.pop()
            self._emit_line(indent, "}")
        else:
            list_code = self._emit_expr(stmt.start_or_iter, indent)
            list_tmp = self._fresh_tmp()
            len_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{list_tmp} = {list_code};")
            self._emit_line(indent, f"int64_t {len_tmp} = jn_list_len({list_tmp});")
            # Track the list temp in a wrapper scope so return releases it too.
            self.scope_stack.append([(list_tmp, "strong")])
            self._emit_line(indent, f"for (int64_t {idx_tmp} = 0; {idx_tmp} < {len_tmp}; {idx_tmp}++) {{")
            self._emit_line(indent + 1, f"{_c_type(iter_t)} {c_var};")
            self._emit_line(indent + 1, f"jn_list_get({list_tmp}, {idx_tmp}, &{c_var});")
            # Body scope owns the loop element variable (released on normal exit, continue, break, return).
            self.scope_stack.append([])
            self._track_local(c_var, iter_t)
            self.loop_scope_bases.append(len(self.scope_stack) - 1)
            for s in stmt.body.statements:
                self._emit_stmt(s, indent + 1)
            self._emit_scope_cleanup(len(self.scope_stack) - 1, indent + 1)
            self.loop_scope_bases.pop()
            self.scope_stack.pop()
            self._emit_line(indent, "}")
            self._emit_scope_cleanup(len(self.scope_stack) - 1, indent)
            self.scope_stack.pop()

    def _emit_assign(self, stmt: AssignStmt, indent: int) -> None:
        target = stmt.target
        target_t = self.check.stmt_var_types[id(stmt)]
        val_t = self.check.expr_types[id(stmt.value)]

        if isinstance(target, VarRef):
            c_name = self._user_name(target.name)
            val_code = self._emit_expr(stmt.value, indent)
            if is_weak(target_t):
                new_tmp = self._fresh_tmp()
                old_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{_c_type(target_t)} {new_tmp} = {val_code};")
                if is_arc_strong(val_t):
                    self._emit_line(indent, f"jn_arc_weak_retain((JnHeader *){new_tmp});")
                    self._emit_line(indent, f"jn_arc_release((JnHeader *){new_tmp});")
                self._emit_line(indent, f"{_c_type(target_t)} {old_tmp} = {c_name};")
                self._emit_line(indent, f"{c_name} = {new_tmp};")
                self._emit_line(indent, f"jn_arc_weak_release((JnHeader *){old_tmp});")
            elif is_arc_strong(target_t):
                new_tmp = self._fresh_tmp()
                old_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{_c_type(target_t)} {new_tmp} = {val_code};")
                self._emit_line(indent, f"{_c_type(target_t)} {old_tmp} = {c_name};")
                self._emit_line(indent, f"{c_name} = {new_tmp};")
                self._emit_line(indent, f"jn_arc_release((JnHeader *){old_tmp});")
            else:
                self._emit_line(indent, f"{c_name} = {val_code};")
        elif isinstance(target, FieldAccess):
            obj_code = self._emit_expr(target.target, indent)
            obj_t = self.check.expr_types[id(target.target)]
            obj_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(obj_t)} {obj_tmp} = {obj_code};")
            val_code = self._emit_expr(stmt.value, indent)
            field_slot = f"{obj_tmp}->jn_{target.field}"
            if is_weak(target_t):
                new_tmp = self._fresh_tmp()
                old_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{_c_type(target_t)} {new_tmp} = {val_code};")
                if is_arc_strong(val_t):
                    self._emit_line(indent, f"jn_arc_weak_retain((JnHeader *){new_tmp});")
                    self._emit_line(indent, f"jn_arc_release((JnHeader *){new_tmp});")
                self._emit_line(indent, f"{_c_type(target_t)} {old_tmp} = {field_slot};")
                self._emit_line(indent, f"{field_slot} = {new_tmp};")
                self._emit_line(indent, f"jn_arc_weak_release((JnHeader *){old_tmp});")
            elif is_arc_strong(target_t):
                new_tmp = self._fresh_tmp()
                old_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{_c_type(target_t)} {new_tmp} = {val_code};")
                self._emit_line(indent, f"{_c_type(target_t)} {old_tmp} = {field_slot};")
                self._emit_line(indent, f"{field_slot} = {new_tmp};")
                self._emit_line(indent, f"jn_arc_release((JnHeader *){old_tmp});")
            else:
                self._emit_line(indent, f"{field_slot} = {val_code};")
            self._emit_release_if_arc(obj_tmp, obj_t, indent)
        elif isinstance(target, IndexAccess):
            list_code = self._emit_expr(target.target, indent)
            list_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{list_tmp} = {list_code};")
            idx_code = self._emit_expr(target.index, indent)
            idx_tmp = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {idx_tmp} = {idx_code};")
            val_code = self._emit_expr(stmt.value, indent)
            val_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(val_t)} {val_tmp} = {val_code};")
            self._emit_line(indent, f"jn_list_set({list_tmp}, {idx_tmp}, &{val_tmp});")
            self._emit_release_if_arc(val_tmp, val_t, indent)
            self._emit_line(indent, f"jn_arc_release((JnHeader *){list_tmp});")

    def _emit_if_chain(
        self,
        branches: List[Tuple[Expr, Block]],
        else_block: Optional[Block],
        indent: int,
    ) -> None:
        cond, block = branches[0]
        cond_code = self._emit_expr(cond, indent)
        self._emit_line(indent, f"if ({cond_code}) {{")
        self._emit_block(block, indent + 1)
        if len(branches) > 1:
            self._emit_line(indent, "} else {")
            self._emit_if_chain(branches[1:], else_block, indent + 1)
            self._emit_line(indent, "}")
        elif else_block is not None:
            self._emit_line(indent, "} else {")
            self._emit_block(else_block, indent + 1)
            self._emit_line(indent, "}")
        else:
            self._emit_line(indent, "}")

    def _emit_expr_stmt(self, expr: Expr, indent: int) -> None:
        # Fast path for plain non-interpolated string literal print (zero heap alloc).
        if isinstance(expr, Call) and expr.name == "print" and isinstance(expr.args[0], StringLit):
            self._emit_line(indent, f"jn_print_str({_c_string_literal(expr.args[0].value)});")
            return
        expr_t = self.check.expr_types[id(expr)]
        code = self._emit_expr(expr, indent)
        if expr_t == UNIT:
            return
        if is_arc_strong(expr_t) or is_weak(expr_t):
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(expr_t)} {tmp} = {code};")
            self._emit_release_if_arc(tmp, expr_t, indent)
        else:
            self._emit_line(indent, f"(void)({code});")

    def _emit_to_string(self, expr: Expr, indent: int) -> str:
        typ = self.check.expr_types[id(expr)]
        code = self._emit_expr(expr, indent)
        if typ == STRING:
            return code
        tmp = self._fresh_tmp()
        if typ == I64:
            self._emit_line(indent, f"JnString *{tmp} = jn_string_from_i64({code});")
            return tmp
        if typ == F64:
            self._emit_line(indent, f"JnString *{tmp} = jn_string_from_f64({code});")
            return tmp
        if typ == CHAR:
            self._emit_line(indent, f"JnString *{tmp} = jn_string_from_char({code});")
            return tmp
        if typ == BOOL:
            self._emit_line(indent, f"JnString *{tmp} = jn_string_from_bool({code});")
            return tmp
        raise ValueError(f"cannot convert '{typ}' to String")

    def _emit_expr(self, expr: Expr, indent: int) -> str:
        expr_t = self.check.expr_types[id(expr)]

        if isinstance(expr, IntLit):
            return _c_int_literal(expr.value)
        if isinstance(expr, FloatLit):
            return repr(expr.value)
        if isinstance(expr, CharLit):
            return f"UINT32_C({expr.value})"
        if isinstance(expr, BoolLit):
            return "true" if expr.value else "false"
        if isinstance(expr, StringLit):
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{tmp} = jn_string_from_bytes({_c_string_literal(expr.value)}, {len(expr.value.encode('utf-8'))}U);")
            return tmp
        if isinstance(expr, InterpString):
            acc = self._fresh_tmp()
            self._emit_line(indent, f'JnString *{acc} = jn_string_from_bytes("", 0U);')
            for part in expr.parts:
                if isinstance(part, str):
                    p_tmp = self._fresh_tmp()
                    self._emit_line(indent, f"JnString *{p_tmp} = jn_string_from_bytes({_c_string_literal(part)}, {len(part.encode('utf-8'))}U);")
                else:
                    p_tmp = self._emit_to_string(part, indent)
                next_tmp = self._fresh_tmp()
                self._emit_line(indent, f"JnString *{next_tmp} = jn_string_concat({acc}, {p_tmp});")
                self._emit_line(indent, f"jn_arc_release((JnHeader *){acc});")
                self._emit_line(indent, f"jn_arc_release((JnHeader *){p_tmp});")
                acc = next_tmp
            return acc
        if isinstance(expr, VarRef):
            c_name = self._user_name(expr.name)
            if is_arc_strong(expr_t):
                tmp = self._fresh_tmp()
                self._emit_line(indent, f"{_c_type(expr_t)} {tmp} = {c_name};")
                self._emit_line(indent, f"jn_arc_retain((JnHeader *){tmp});")
                return tmp
            if is_weak(expr_t):
                tmp = self._fresh_tmp()
                self._emit_line(indent, f"{_c_type(expr_t)} {tmp} = {c_name};")
                self._emit_line(indent, f"jn_arc_weak_retain((JnHeader *){tmp});")
                return tmp
            return c_name
        if isinstance(expr, UnaryOp):
            operand_code = self._emit_expr(expr.operand, indent)
            tmp = self._fresh_tmp()
            if expr.op == "-":
                if expr_t == F64:
                    self._emit_line(indent, f"double {tmp} = -({operand_code});")
                else:
                    self._emit_line(indent, f"int64_t {tmp} = jn_i64_neg({operand_code});")
            else:  # "not"
                self._emit_line(indent, f"bool {tmp} = !({operand_code});")
            return tmp
        if isinstance(expr, BinaryOp):
            return self._emit_binop(expr, indent)
        if isinstance(expr, Call):
            return self._emit_call(expr, indent)
        if isinstance(expr, FieldAccess):
            target_t = self.check.expr_types[id(expr.target)]
            obj_code = self._emit_expr(expr.target, indent)
            obj_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(target_t)} {obj_tmp} = {obj_code};")
            res_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(expr_t)} {res_tmp} = {obj_tmp}->jn_{expr.field};")
            if is_arc_strong(expr_t):
                self._emit_line(indent, f"jn_arc_retain((JnHeader *){res_tmp});")
            elif is_weak(expr_t):
                self._emit_line(indent, f"jn_arc_weak_retain((JnHeader *){res_tmp});")
            self._emit_release_if_arc(obj_tmp, target_t, indent)
            return res_tmp
        if isinstance(expr, IndexAccess):
            list_code = self._emit_expr(expr.target, indent)
            list_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{list_tmp} = {list_code};")
            idx_code = self._emit_expr(expr.index, indent)
            idx_tmp = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {idx_tmp} = {idx_code};")
            res_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(expr_t)} {res_tmp};")
            self._emit_line(indent, f"jn_list_get({list_tmp}, {idx_tmp}, &{res_tmp});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){list_tmp});")
            return res_tmp
        if isinstance(expr, ListLit):
            assert isinstance(expr_t, ListTypeVal)
            elem_t = expr_t.elem
            list_tmp = self._fresh_tmp()
            if is_arc_strong(elem_t):
                self._emit_line(
                    indent,
                    f"JnList *{list_tmp} = jn_list_new(sizeof({_c_type(elem_t)}), jn_elem_arc_retain, jn_elem_arc_release);",
                )
            else:
                self._emit_line(
                    indent,
                    f"JnList *{list_tmp} = jn_list_new(sizeof({_c_type(elem_t)}), NULL, NULL);",
                )
            for el in expr.elements:
                el_code = self._emit_expr(el, indent)
                el_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{_c_type(elem_t)} {el_tmp} = {el_code};")
                self._emit_line(indent, f"jn_list_push({list_tmp}, &{el_tmp});")
                self._emit_release_if_arc(el_tmp, elem_t, indent)
            return list_tmp
        if isinstance(expr, StructLit):
            info = self.check.structs[expr.name]
            obj_tmp = self._fresh_tmp()
            self._emit_line(
                indent,
                f"struct jn_{expr.name} *{obj_tmp} = (struct jn_{expr.name} *)jn_arc_alloc(sizeof(struct jn_{expr.name}), jn_{expr.name}_drop);",
            )
            for fname, fval in expr.fields:
                finfo = info.field_map[fname]
                fval_t = self.check.expr_types[id(fval)]
                val_code = self._emit_expr(fval, indent)
                if finfo.is_weak and is_arc_strong(fval_t):
                    v_tmp = self._fresh_tmp()
                    self._emit_line(indent, f"{_c_type(fval_t)} {v_tmp} = {val_code};")
                    self._emit_line(indent, f"jn_arc_weak_retain((JnHeader *){v_tmp});")
                    self._emit_line(indent, f"{obj_tmp}->jn_{fname} = {v_tmp};")
                    self._emit_line(indent, f"jn_arc_release((JnHeader *){v_tmp});")
                else:
                    self._emit_line(indent, f"{obj_tmp}->jn_{fname} = {val_code};")
            return obj_tmp
        raise ValueError(f"unsupported expression node in emitter: {expr!r}")

    def _emit_binop(self, expr: BinaryOp, indent: int) -> str:
        # Short-circuiting logical operators.
        if expr.op == "and":
            res_tmp = self._fresh_tmp()
            self._emit_line(indent, f"bool {res_tmp} = false;")
            l_code = self._emit_expr(expr.left, indent)
            self._emit_line(indent, f"if ({l_code}) {{")
            r_code = self._emit_expr(expr.right, indent + 1)
            self._emit_line(indent + 1, f"{res_tmp} = {r_code};")
            self._emit_line(indent, "}")
            return res_tmp
        if expr.op == "or":
            res_tmp = self._fresh_tmp()
            self._emit_line(indent, f"bool {res_tmp} = true;")
            l_code = self._emit_expr(expr.left, indent)
            self._emit_line(indent, f"if (!({l_code})) {{")
            r_code = self._emit_expr(expr.right, indent + 1)
            self._emit_line(indent + 1, f"{res_tmp} = {r_code};")
            self._emit_line(indent, "}")
            return res_tmp

        left_t = self.check.expr_types[id(expr.left)]
        right_t = self.check.expr_types[id(expr.right)]
        left_code = self._emit_expr(expr.left, indent)
        left_tmp = self._fresh_tmp()
        self._emit_line(indent, f"{_c_type(left_t)} {left_tmp} = {left_code};")

        right_code = self._emit_expr(expr.right, indent)
        right_tmp = self._fresh_tmp()
        self._emit_line(indent, f"{_c_type(right_t)} {right_tmp} = {right_code};")

        res_tmp = self._fresh_tmp()
        if left_t == STRING and right_t == STRING:
            if expr.op == "+":
                self._emit_line(indent, f"JnString *{res_tmp} = jn_string_concat({left_tmp}, {right_tmp});")
            elif expr.op == "==":
                self._emit_line(indent, f"bool {res_tmp} = jn_string_eq({left_tmp}, {right_tmp});")
            elif expr.op == "!=":
                self._emit_line(indent, f"bool {res_tmp} = jn_string_neq({left_tmp}, {right_tmp});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){left_tmp});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){right_tmp});")
            return res_tmp

        if left_t == F64 and right_t == F64 and expr.op in ("+", "-", "*", "/"):
            self._emit_line(indent, f"double {res_tmp} = ({left_tmp} {expr.op} {right_tmp});")
            return res_tmp

        if expr.op in BINOP_HELPERS:
            self._emit_line(indent, f"int64_t {res_tmp} = {BINOP_HELPERS[expr.op]}({left_tmp}, {right_tmp});")
        else:
            self._emit_line(indent, f"bool {res_tmp} = ({left_tmp} {expr.op} {right_tmp});")
        return res_tmp

    def _emit_call(self, expr: Call, indent: int) -> str:
        name = expr.name
        args = expr.args

        if name == "print":
            arg = args[0]
            arg_t = self.check.expr_types[id(arg)]
            arg_code = self._emit_expr(arg, indent)
            if arg_t == STRING:
                tmp = self._fresh_tmp()
                self._emit_line(indent, f"JnString *{tmp} = {arg_code};")
                self._emit_line(indent, f"jn_print_string({tmp});")
                self._emit_line(indent, f"jn_arc_release((JnHeader *){tmp});")
            elif arg_t == I64:
                self._emit_line(indent, f"jn_print_i64({arg_code});")
            elif arg_t == F64:
                self._emit_line(indent, f"jn_print_f64({arg_code});")
            elif arg_t == CHAR:
                self._emit_line(indent, f"jn_print_char({arg_code});")
            elif arg_t == BOOL:
                self._emit_line(indent, f"jn_print_bool({arg_code});")
            return ""
        if name == "to_f64":
            a0 = self._emit_expr(args[0], indent)
            res = self._fresh_tmp()
            self._emit_line(indent, f"double {res} = jn_to_f64({a0});")
            return res
        if name == "to_i64":
            a0 = self._emit_expr(args[0], indent)
            res = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {res} = jn_to_i64({a0});")
            return res
        if name == "char_at":
            a0 = self._emit_expr(args[0], indent)
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{t0} = {a0};")
            a1 = self._emit_expr(args[1], indent)
            t1 = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {t1} = {a1};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"uint32_t {res} = jn_char_at({t0}, {t1});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){t0});")
            return res
        if name == "is_digit":
            a0 = self._emit_expr(args[0], indent)
            res = self._fresh_tmp()
            self._emit_line(indent, f"bool {res} = jn_is_digit({a0});")
            return res
        if name == "char_to_i64":
            a0 = self._emit_expr(args[0], indent)
            res = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {res} = jn_char_to_i64({a0});")
            return res
        if name == "read_int":
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {tmp} = jn_read_int();")
            return tmp
        if name == "random":
            a0 = self._emit_expr(args[0], indent)
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {t0} = {a0};")
            a1 = self._emit_expr(args[1], indent)
            t1 = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {t1} = {a1};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {res} = jn_random({t0}, {t1});")
            return res
        if name == "len":
            arg_t = self.check.expr_types[id(args[0])]
            a0 = self._emit_expr(args[0], indent)
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(arg_t)} {t0} = {a0};")
            res = self._fresh_tmp()
            if arg_t == STRING:
                self._emit_line(indent, f"int64_t {res} = jn_string_len({t0});")
            else:
                self._emit_line(indent, f"int64_t {res} = jn_list_len({t0});")
            self._emit_release_if_arc(t0, arg_t, indent)
            return res
        if name == "push":
            lst_code = self._emit_expr(args[0], indent)
            lst_t = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{lst_t} = {lst_code};")
            val_t = self.check.expr_types[id(args[1])]
            val_code = self._emit_expr(args[1], indent)
            v_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(val_t)} {v_tmp} = {val_code};")
            self._emit_line(indent, f"jn_list_push({lst_t}, &{v_tmp});")
            self._emit_release_if_arc(v_tmp, val_t, indent)
            self._emit_line(indent, f"jn_arc_release((JnHeader *){lst_t});")
            return ""
        if name == "pop":
            ret_t = self.check.expr_types[id(expr)]
            lst_code = self._emit_expr(args[0], indent)
            lst_t = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{lst_t} = {lst_code};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(ret_t)} {res};")
            self._emit_line(indent, f"jn_list_pop({lst_t}, &{res});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){lst_t});")
            return res
        if name == "is_alive":
            arg_t = self.check.expr_types[id(args[0])]
            a0 = self._emit_expr(args[0], indent)
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(arg_t)} {t0} = {a0};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"bool {res} = jn_arc_weak_is_alive((const JnHeader *){t0});")
            self._emit_line(indent, f"jn_arc_weak_release((JnHeader *){t0});")
            return res
        if name == "weak_get":
            arg_t = self.check.expr_types[id(args[0])]
            ret_t = self.check.expr_types[id(expr)]
            a0 = self._emit_expr(args[0], indent)
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(arg_t)} {t0} = {a0};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(ret_t)} {res} = ({_c_type(ret_t)})jn_arc_weak_upgrade((JnHeader *){t0});")
            self._emit_line(indent, f"jn_arc_weak_release((JnHeader *){t0});")
            self._emit_line(indent, f"if ({res} == NULL) {{")
            self._emit_line(indent + 1, 'jn_runtime_trap("weak_get failed: referenced object has been destroyed");')
            self._emit_line(indent, "}")
            return res
        if name == "term_init":
            self._emit_line(indent, "jn_term_init();")
            return ""
        if name == "term_restore":
            self._emit_line(indent, "jn_term_restore();")
            return ""
        if name == "clear_screen":
            self._emit_line(indent, "jn_clear_screen();")
            return ""
        if name == "read_key":
            res = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{res} = jn_read_key();")
            return res
        if name == "sleep_ms":
            a0 = self._emit_expr(args[0], indent)
            self._emit_line(indent, f"jn_sleep_ms({a0});")
            return ""
        if name == "print_at":
            ax = self._emit_expr(args[0], indent)
            tx = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {tx} = {ax};")
            ay = self._emit_expr(args[1], indent)
            ty = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {ty} = {ay};")
            at = self._emit_expr(args[2], indent)
            tt = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{tt} = {at};")
            self._emit_line(indent, f"jn_print_at({tx}, {ty}, {tt});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){tt});")
            return ""

        # User-defined function call: evaluate args left-to-right, call, release owned args.
        sig = self.check.functions[name]
        arg_tmps: List[Tuple[str, TypeVal, TypeVal]] = []
        for (_, expected_t), arg in zip(sig.params, args):
            got_t = self.check.expr_types[id(arg)]
            code = self._emit_expr(arg, indent)
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(got_t)} {tmp} = {code};")
            arg_tmps.append((tmp, got_t, expected_t))

        arg_list_c = ", ".join(t for t, _, _ in arg_tmps)
        res_tmp = ""
        if sig.return_type == UNIT:
            self._emit_line(indent, f"jn_{name}({arg_list_c});")
        else:
            res_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{_c_type(sig.return_type)} {res_tmp} = jn_{name}({arg_list_c});")

        for tmp, got_t, _ in reversed(arg_tmps):
            self._emit_release_if_arc(tmp, got_t, indent)
        return res_tmp
