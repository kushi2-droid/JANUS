"""Browser-safe JANUS compiler bridge and AST runner for Pyodide (GitHub Pages).

Uses the real JANUS frontend (Lexer -> Parser -> monomorphize -> TypeChecker -> CEmitter)
for diagnostics and C11 code generation, then executes the type-checked AST with
matching safety semantics (checked i64 math, bounds checks, Result/?, enums/match,
methods, interfaces, generics, closures, Map/Set, and step limits).
"""

from dataclasses import dataclass
import math
from pathlib import Path
import random as _py_random
import time as _py_time
from typing import Any, Dict, List, Optional, Tuple, Union

from compiler.ast_nodes import (
    AssignStmt,
    BinaryOp,
    Block,
    BoolLit,
    BreakStmt,
    Call,
    CharLit,
    ClosureExpr,
    ContinueStmt,
    EnumDecl,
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
    MatchExpr,
    MethodCall,
    NoneLit,
    Program,
    ReturnStmt,
    Stmt,
    StringLit,
    StructLit,
    TryOp,
    UnaryOp,
    UnsafeBlock,
    VarRef,
    WhileStmt,
)
from compiler.checker import (
    BOOL,
    CHAR,
    F32,
    F64,
    I32,
    I64,
    STRING,
    U8,
    UNIT,
    CheckResult,
    OptionalTypeVal,
    ResultTypeVal,
    TypeChecker,
    WeakTypeVal,
)
from compiler.diagnostics import JanusError
from compiler.emitter import CEmitter
from compiler.lexer import Lexer
from compiler.modules import load_program
from compiler.monomorph import monomorphize
from compiler.parser import Parser

INT64_MIN = -(1 << 63)
INT64_MAX = (1 << 63) - 1
MAX_STEPS = 250_000


class _RuntimeTrap(Exception):
    pass


class _ReturnSignal(Exception):
    def __init__(self, value: Any) -> None:
        self.value = value


class _BreakSignal(Exception):
    pass


class _ContinueSignal(Exception):
    pass


@dataclass
class _StructVal:
    type_name: str
    fields: Dict[str, Any]
    alive: bool = True
    strong: int = 0


def _arc_walk(val: Any, delta: int) -> None:
    """Update reference counts on _StructVal objects so weak refs match C11 ARC."""
    seen: set[int] = set()
    stack: List[Any] = [val]
    while stack:
        cur = stack.pop()
        if isinstance(cur, _StructVal):
            cur.strong += delta
            if delta < 0 and cur.strong <= 0 and cur.alive:
                cur.alive = False
                if id(cur) not in seen:
                    seen.add(id(cur))
                    for fv in cur.fields.values():
                        if not isinstance(fv, _WeakVal):
                            stack.append(fv)
            continue
        if isinstance(cur, _WeakVal) or cur is None or isinstance(cur, (int, float, bool, str)):
            continue
        oid = id(cur)
        if oid in seen:
            continue
        seen.add(oid)
        if isinstance(cur, list):
            stack.extend(cur)
        elif isinstance(cur, dict):
            for v in cur.values():
                if isinstance(v, tuple) and len(v) == 2:
                    stack.extend(v)
                else:
                    stack.append(v)
        elif isinstance(cur, _EnumVal):
            stack.extend(cur.values)
        elif isinstance(cur, _OptVal) and cur.has_value:
            stack.append(cur.value)
        elif isinstance(cur, _ResVal):
            stack.append(cur.value)


def _retain_val(val: Any) -> None:
    _arc_walk(val, 1)


def _release_val(val: Any) -> None:
    _arc_walk(val, -1)


def _release_scope(scope: Dict[str, Any]) -> None:
    for v in reversed(list(scope.values())):
        _release_val(v)


@dataclass
class _WeakVal:
    target: Optional[_StructVal]


@dataclass
class _EnumVal:
    enum_name: str
    variant: str
    values: List[Any]


@dataclass
class _OptVal:
    has_value: bool
    value: Any = None


@dataclass
class _ResVal:
    is_ok: bool
    value: Any = None


@dataclass
class _ClosureVal:
    param_names: List[str]
    env: Dict[str, Any]
    expr_body: Optional[Expr]
    block_body: Optional[Block]


def _check_i64(val: int, op: str) -> int:
    if val < INT64_MIN or val > INT64_MAX:
        raise _RuntimeTrap(f"integer overflow in '{op}'")
    return val


def _c_trunc_div(a: int, b: int) -> int:
    if b == 0:
        raise _RuntimeTrap("division by zero")
    if a == INT64_MIN and b == -1:
        raise _RuntimeTrap("integer overflow in '/'")
    q = abs(a) // abs(b)
    return -q if (a < 0) ^ (b < 0) else q


def _c_trunc_mod(a: int, b: int) -> int:
    if b == 0:
        raise _RuntimeTrap("modulo by zero")
    if a == INT64_MIN and b == -1:
        raise _RuntimeTrap("integer overflow in '%'")
    return a - _c_trunc_div(a, b) * b


def _fmt_f64(v: float) -> str:
    if math.isnan(v):
        return "nan"
    if math.isinf(v):
        return "-inf" if v < 0 else "inf"
    return f"{v:.15g}"


def _fmt_val(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return _fmt_f64(v)
    if isinstance(v, tuple) and len(v) == 2 and v[0] == "char":
        return chr(v[1])
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return v
    return str(v)


def _as_char(v: Any) -> int:
    if isinstance(v, tuple) and len(v) == 2 and v[0] == "char":
        return v[1]
    return int(v)


def _key_repr(v: Any) -> Any:
    if isinstance(v, bool):
        return ("bool", v)
    if isinstance(v, tuple) and len(v) == 2 and v[0] == "char":
        return v
    return (type(v).__name__, v)


class _Runner:
    def __init__(
        self,
        program: Program,
        check: CheckResult,
        stdin_text: str,
        cli_args: Optional[List[str]] = None,
        mem_fs: Optional[Dict[str, str]] = None,
    ) -> None:
        self.program = program
        self.check = check
        self.fn_map: Dict[str, FnDecl] = {f.name: f for f in program.functions}
        self.method_map: Dict[str, FnDecl] = {sig.c_name: decl for decl, sig in check.program_methods}
        self.stdin_lines: List[str] = stdin_text.splitlines()
        self.stdin_pos = 0
        self.cli_args: List[str] = list(cli_args or [])
        self.mem_fs: Dict[str, str] = mem_fs if mem_fs is not None else {}
        self.stdout: List[str] = []
        self.steps = 0
        self.scopes: List[Dict[str, Any]] = []

    def _tick(self) -> None:
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise _RuntimeTrap(f"execution step limit ({MAX_STEPS}) exceeded (possible infinite loop)")

    def _lookup(self, name: str) -> Any:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        raise _RuntimeTrap(f"internal error: undeclared variable '{name}'")

    def _assign(self, name: str, val: Any) -> None:
        for scope in reversed(self.scopes):
            if name in scope:
                scope[name] = val
                return
        raise _RuntimeTrap(f"internal error: undeclared variable '{name}'")

    def run(self) -> str:
        main_fn = self.fn_map["main"]
        self._call_fn(main_fn, [])
        return "\n".join(self.stdout) + ("\n" if self.stdout else "")

    def _call_fn(self, fn: FnDecl, args: List[Any], has_self: bool = False, recv: Any = None) -> Any:
        saved_scopes = self.scopes
        local: Dict[str, Any] = {}
        if has_self:
            _retain_val(recv)
            local["self"] = recv
        for p, a in zip(fn.params, args):
            _retain_val(a)
            local[p.name] = a
        self.scopes = [local]
        ret_val: Any = None
        try:
            for st in fn.body.statements:
                self._exec_stmt(st)
            return None
        except _ReturnSignal as ret:
            ret_val = ret.value
            _retain_val(ret_val)
            return ret_val
        finally:
            for sc in reversed(self.scopes):
                _release_scope(sc)
            self.scopes = saved_scopes

    def _exec_block(self, block: Block) -> None:
        scope: Dict[str, Any] = {}
        self.scopes.append(scope)
        try:
            for st in block.statements:
                self._exec_stmt(st)
        finally:
            self.scopes.pop()
            _release_scope(scope)

    def _exec_stmt(self, stmt: Stmt) -> None:
        self._tick()
        if isinstance(stmt, LetStmt):
            val = self._eval_expr(stmt.value)
            val = self._coerce_opt(val, self.check.expr_types[id(stmt.value)], self.check.stmt_var_types[id(stmt)])
            _retain_val(val)
            self.scopes[-1][stmt.name] = val
        elif isinstance(stmt, AssignStmt):
            val = self._eval_expr(stmt.value)
            val = self._coerce_opt(val, self.check.expr_types[id(stmt.value)], self.check.stmt_var_types[id(stmt)])
            t = stmt.target
            if isinstance(t, VarRef):
                old = self._lookup(t.name)
                _retain_val(val)
                self._assign(t.name, val)
                _release_val(old)
            elif isinstance(t, FieldAccess):
                obj = self._eval_expr(t.target)
                old = obj.fields[t.field]
                if not isinstance(val, _WeakVal):
                    _retain_val(val)
                obj.fields[t.field] = val
                if not isinstance(old, _WeakVal):
                    _release_val(old)
            elif isinstance(t, IndexAccess):
                lst = self._eval_expr(t.target)
                idx = self._eval_expr(t.index)
                if idx < 0 or idx >= len(lst):
                    raise _RuntimeTrap("list index out of bounds")
                old = lst[idx]
                _retain_val(val)
                lst[idx] = val
                _release_val(old)
        elif isinstance(stmt, IfStmt):
            for cond, blk in stmt.branches:
                if self._eval_expr(cond):
                    self._exec_block(blk)
                    return
            if stmt.else_block is not None:
                self._exec_block(stmt.else_block)
        elif isinstance(stmt, WhileStmt):
            while self._eval_expr(stmt.condition):
                self._tick()
                try:
                    self._exec_block(stmt.body)
                except _ContinueSignal:
                    continue
                except _BreakSignal:
                    break
        elif isinstance(stmt, ForStmt):
            if stmt.end_expr is not None:
                start = self._eval_expr(stmt.start_or_iter)
                end = self._eval_expr(stmt.end_expr)
                for i in range(start, end):
                    self._tick()
                    self.scopes.append({stmt.var_name: i})
                    try:
                        for s in stmt.body.statements:
                            self._exec_stmt(s)
                    except _ContinueSignal:
                        continue
                    except _BreakSignal:
                        break
                    finally:
                        self.scopes.pop()
            else:
                seq = list(self._eval_expr(stmt.start_or_iter))
                for item in seq:
                    self._tick()
                    _retain_val(item)
                    scope = {stmt.var_name: item}
                    self.scopes.append(scope)
                    try:
                        for s in stmt.body.statements:
                            self._exec_stmt(s)
                    except _ContinueSignal:
                        continue
                    except _BreakSignal:
                        break
                    finally:
                        self.scopes.pop()
                        _release_scope(scope)
        elif isinstance(stmt, BreakStmt):
            raise _BreakSignal()
        elif isinstance(stmt, ContinueStmt):
            raise _ContinueSignal()
        elif isinstance(stmt, ReturnStmt):
            if stmt.value is None:
                raise _ReturnSignal(None)
            raise _ReturnSignal(self._eval_expr(stmt.value))
        elif isinstance(stmt, UnsafeBlock):
            self._exec_block(stmt.body)
        elif isinstance(stmt, ExprStmt):
            self._eval_expr(stmt.expr)

    def _coerce_opt(self, val: Any, got_t: Any, exp_t: Any) -> Any:
        if isinstance(exp_t, OptionalTypeVal) and got_t == exp_t.inner and not isinstance(val, _OptVal):
            return _OptVal(True, val)
        if hasattr(exp_t, "target") and isinstance(val, _StructVal):
            return _WeakVal(val)
        return val

    def _eval_expr(self, expr: Expr) -> Any:
        self._tick()
        et = self.check.expr_types[id(expr)]
        if isinstance(expr, IntLit):
            return expr.value
        if isinstance(expr, FloatLit):
            return expr.value
        if isinstance(expr, CharLit):
            return ("char", expr.value)
        if isinstance(expr, BoolLit):
            return expr.value
        if isinstance(expr, StringLit):
            return expr.value
        if isinstance(expr, NoneLit):
            if isinstance(et, WeakTypeVal):
                return _WeakVal(None)
            return _OptVal(False, None)
        if isinstance(expr, InterpString):
            parts = []
            for p in expr.parts:
                parts.append(p if isinstance(p, str) else _fmt_val(self._eval_expr(p)))
            return "".join(parts)
        if isinstance(expr, VarRef):
            return self._lookup(expr.name)
        if isinstance(expr, UnaryOp):
            v = self._eval_expr(expr.operand)
            if expr.op == "-":
                if et in (F64, F32):
                    return -v
                if et == I32:
                    r = -v
                    if r < -(1 << 31) or r > (1 << 31) - 1:
                        raise _RuntimeTrap("to_i32 failed: value out of i32 range")
                    return r
                return _check_i64(-v, "unary '-'")
            return not v
        if isinstance(expr, BinaryOp):
            if expr.op == "and":
                return False if not self._eval_expr(expr.left) else bool(self._eval_expr(expr.right))
            if expr.op == "or":
                return True if self._eval_expr(expr.left) else bool(self._eval_expr(expr.right))
            l = self._eval_expr(expr.left)
            r = self._eval_expr(expr.right)
            lt = self.check.expr_types[id(expr.left)]
            if lt == STRING:
                if expr.op == "+":
                    return l + r
                return l == r if expr.op == "==" else l != r
            if lt in (F64, F32):
                if expr.op == "+":
                    return l + r
                if expr.op == "-":
                    return l - r
                if expr.op == "*":
                    return l * r
                if expr.op == "/":
                    if r == 0.0:
                        return math.inf if l > 0 else (-math.inf if l < 0 else math.nan)
                    return l / r
                return {"<": l < r, "<=": l <= r, ">": l > r, ">=": l >= r, "==": l == r, "!=": l != r}[expr.op]
            if lt == CHAR:
                li, ri = _as_char(l), _as_char(r)
                return {"<": li < ri, "<=": li <= ri, ">": li > ri, ">=": li >= ri, "==": li == ri, "!=": li != ri}[expr.op]
            if lt == BOOL:
                return l == r if expr.op == "==" else l != r
            if expr.op in ("+", "-", "*", "/", "%"):
                if lt == I32:
                    if expr.op == "+":
                        res_v = l + r
                    elif expr.op == "-":
                        res_v = l - r
                    elif expr.op == "*":
                        res_v = l * r
                    elif expr.op == "/":
                        res_v = _c_trunc_div(l, r)
                    else:
                        res_v = _c_trunc_mod(l, r)
                    if res_v < -(1 << 31) or res_v > (1 << 31) - 1:
                        raise _RuntimeTrap("to_i32 failed: value out of i32 range")
                    return res_v
                if lt == U8:
                    if expr.op == "+":
                        res_v = l + r
                    elif expr.op == "-":
                        res_v = l - r
                    elif expr.op == "*":
                        res_v = l * r
                    elif expr.op == "/":
                        res_v = _c_trunc_div(l, r)
                    else:
                        res_v = _c_trunc_mod(l, r)
                    if res_v < 0 or res_v > 255:
                        raise _RuntimeTrap("to_u8 failed: value out of u8 range (0..255)")
                    return res_v
            if expr.op == "+":
                return _check_i64(l + r, "+")
            if expr.op == "-":
                return _check_i64(l - r, "-")
            if expr.op == "*":
                return _check_i64(l * r, "*")
            if expr.op == "/":
                return _c_trunc_div(l, r)
            if expr.op == "%":
                return _c_trunc_mod(l, r)
            return {"<": l < r, "<=": l <= r, ">": l > r, ">=": l >= r, "==": l == r, "!=": l != r}[expr.op]
        if isinstance(expr, TryOp):
            v = self._eval_expr(expr.operand)
            if isinstance(v, _ResVal):
                if not v.is_ok:
                    raise _ReturnSignal(_ResVal(False, v.value))
                return v.value
            if isinstance(v, _OptVal):
                if not v.has_value:
                    raise _ReturnSignal(_OptVal(False, None))
                return v.value
            raise _RuntimeTrap("invalid '?' operand")
        if isinstance(expr, FieldAccess):
            if id(expr) in self.check.enum_ctors:
                ename, vname = self.check.enum_ctors[id(expr)]
                return _EnumVal(ename, vname, [])
            obj = self._eval_expr(expr.target)
            return obj.fields[expr.field]
        if isinstance(expr, IndexAccess):
            lst = self._eval_expr(expr.target)
            idx = self._eval_expr(expr.index)
            if idx < 0 or idx >= len(lst):
                raise _RuntimeTrap("list index out of bounds")
            return lst[idx]
        if isinstance(expr, ListLit):
            out = []
            for el in expr.elements:
                v = self._eval_expr(el)
                v = self._coerce_opt(v, self.check.expr_types[id(el)], et.elem)  # type: ignore[union-attr]
                out.append(v)
            return out
        if isinstance(expr, StructLit):
            sinfo = self.check.structs[expr.name]
            fields: Dict[str, Any] = {}
            for fname, fexpr in expr.fields:
                fv = self._eval_expr(fexpr)
                finfo = sinfo.field_map[fname]
                coerced = self._coerce_opt(fv, self.check.expr_types[id(fexpr)], finfo.typ)
                if not isinstance(coerced, _WeakVal):
                    _retain_val(coerced)
                fields[fname] = coerced
            return _StructVal(expr.name, fields)
        if isinstance(expr, MatchExpr):
            subj = self._eval_expr(expr.subject)
            for arm in expr.arms:
                matched = False
                bindings: Dict[str, Any] = {}
                if arm.kind == "wildcard":
                    matched = True
                elif arm.kind == "enum" and isinstance(subj, _EnumVal) and subj.variant == arm.variant:
                    matched = True
                    for bname, bval in zip(arm.bindings, subj.values):
                        if bname != "_":
                            bindings[bname] = bval
                elif arm.kind == "some" and isinstance(subj, _OptVal) and subj.has_value:
                    matched = True
                    if arm.bindings[0] != "_":
                        bindings[arm.bindings[0]] = subj.value
                elif arm.kind == "none" and isinstance(subj, _OptVal) and not subj.has_value:
                    matched = True
                elif arm.kind == "ok" and isinstance(subj, _ResVal) and subj.is_ok:
                    matched = True
                    if arm.bindings[0] != "_":
                        bindings[arm.bindings[0]] = subj.value
                elif arm.kind == "err" and isinstance(subj, _ResVal) and not subj.is_ok:
                    matched = True
                    if arm.bindings[0] != "_":
                        bindings[arm.bindings[0]] = subj.value
                if matched:
                    self.scopes.append(bindings)
                    try:
                        if isinstance(arm.body, Block):
                            for st in arm.body.statements:
                                self._exec_stmt(st)
                            return None
                        return self._eval_expr(arm.body)
                    finally:
                        self.scopes.pop()
            raise _RuntimeTrap("non-matching value in match")
        if isinstance(expr, ClosureExpr):
            cinfo = self.check.closures[id(expr)]
            env = {cname: self._lookup(cname) for cname, _ in cinfo.captures}
            return _ClosureVal(cinfo.param_names, env, cinfo.expr_body, cinfo.block_body)
        if isinstance(expr, MethodCall):
            kind, target_name = self.check.method_targets[id(expr)]
            if kind == "enum":
                ename, vname = self.check.enum_ctors[id(expr)]
                vinfo = self.check.enums[ename].variant_map[vname]
                vals = [self._coerce_opt(self._eval_expr(a), self.check.expr_types[id(a)], ft) for a, ft in zip(expr.args, vinfo.fields)]
                return _EnumVal(ename, vname, vals)
            recv = self._eval_expr(expr.target)
            args = [self._eval_expr(a) for a in expr.args]
            if kind == "interface":
                sig = self.check.iface_impls[(target_name, recv.type_name)][expr.name]
                return self._call_fn(self.method_map[sig.c_name], args, has_self=True, recv=recv)
            return self._call_fn(self.method_map[target_name], args, has_self=True, recv=recv)
        if isinstance(expr, Call):
            return self._eval_call(expr)
        raise _RuntimeTrap(f"unsupported expression: {expr!r}")

    def _eval_call(self, call: Call) -> Any:
        name = call.name
        args = [self._eval_expr(a) for a in call.args]
        if name == "print":
            self.stdout.append(_fmt_val(args[0]))
            return None
        if name == "read_int":
            if self.stdin_pos >= len(self.stdin_lines):
                raise _RuntimeTrap("read_int failed: unexpected end of input")
            raw = self.stdin_lines[self.stdin_pos].strip()
            self.stdin_pos += 1
            if not raw:
                raise _RuntimeTrap("read_int failed: empty input")
            try:
                val = int(raw, 10)
            except ValueError:
                raise _RuntimeTrap("read_int failed: expected an integer")
            if val < INT64_MIN or val > INT64_MAX:
                raise _RuntimeTrap("read_int failed: integer out of i64 range")
            return val
        if name == "random":
            lo, hi = args[0], args[1]
            if lo > hi:
                raise _RuntimeTrap("random failed: min is greater than max")
            return _py_random.randint(lo, hi)
        if name in ("to_f64", "to_f32"):
            return float(args[0])
        if name == "to_i64":
            v = args[0]
            if isinstance(v, float):
                if not math.isfinite(v):
                    raise _RuntimeTrap("to_i64 failed: value is NaN or infinite")
                if v < -9223372036854775808.0 or v >= 9223372036854775808.0:
                    raise _RuntimeTrap("to_i64 failed: value out of i64 range")
            return int(v)
        if name == "to_i32":
            v = args[0]
            if isinstance(v, float) and not math.isfinite(v):
                raise _RuntimeTrap("to_i64 failed: value is NaN or infinite")
            iv = int(v)
            if iv < -(1 << 31) or iv > (1 << 31) - 1:
                raise _RuntimeTrap("to_i32 failed: value out of i32 range")
            return iv
        if name == "to_u8":
            v = args[0]
            if isinstance(v, float) and not math.isfinite(v):
                raise _RuntimeTrap("to_i64 failed: value is NaN or infinite")
            iv = int(v)
            if iv < 0 or iv > 255:
                raise _RuntimeTrap("to_u8 failed: value out of u8 range (0..255)")
            return iv
        if name == "char_at":
            s, idx = args[0], args[1]
            data = s.encode("utf-8")
            if idx < 0 or idx >= len(data):
                raise _RuntimeTrap("char_at index out of bounds")
            b0 = data[idx]
            if b0 < 0x80:
                return ("char", b0)
            try:
                ch = data[idx : idx + 4].decode("utf-8")[0]
            except Exception:
                ch = data[idx:].decode("utf-8")[0]
            return ("char", ord(ch))
        if name == "is_digit":
            c = _as_char(args[0])
            return ord("0") <= c <= ord("9")
        if name == "char_to_i64":
            return _as_char(args[0])
        if name == "len":
            if isinstance(args[0], str):
                return len(args[0].encode("utf-8"))
            return len(args[0])
        if name == "push":
            args[0].append(args[1])
            return None
        if name == "pop":
            if not args[0]:
                raise _RuntimeTrap("cannot pop from an empty list")
            return args[0].pop()
        if name == "is_alive":
            return args[0].target is not None and args[0].target.alive
        if name == "weak_get":
            if args[0].target is None or not args[0].target.alive:
                raise _RuntimeTrap("weak_get failed: referenced object has been destroyed")
            return args[0].target
        if name == "weak_upgrade":
            return _OptVal(True, args[0].target) if (args[0].target is not None and args[0].target.alive) else _OptVal(False, None)
        if name == "some":
            return _OptVal(True, args[0])
        if name == "is_some":
            return args[0].has_value
        if name == "unwrap":
            if not args[0].has_value:
                raise _RuntimeTrap("unwrap failed: optional value is none")
            return args[0].value
        if name == "ok":
            return _ResVal(True, args[0])
        if name == "err":
            return _ResVal(False, args[0])
        if name == "map_new":
            return {}
        if name == "set_new":
            return {}
        if name == "map_set":
            args[0][_key_repr(args[1])] = (args[1], args[2])
            return None
        if name == "map_get":
            k = _key_repr(args[1])
            return _OptVal(True, args[0][k][1]) if k in args[0] else _OptVal(False, None)
        if name == "map_has":
            return _key_repr(args[1]) in args[0]
        if name == "map_remove":
            args[0].pop(_key_repr(args[1]), None)
            return None
        if name == "map_keys":
            return [orig_k for orig_k, _ in args[0].values()]
        if name == "set_add":
            args[0][_key_repr(args[1])] = args[1]
            return None
        if name == "set_has":
            return _key_repr(args[1]) in args[0]
        if name == "set_remove":
            args[0].pop(_key_repr(args[1]), None)
            return None
        if name == "set_items":
            return list(args[0].values())
        if name in ("term_init", "term_restore", "sleep_ms"):
            if name == "sleep_ms" and args[0] < 0:
                raise _RuntimeTrap("sleep_ms failed: duration cannot be negative")
            return None
        if name == "clear_screen":
            self.stdout.append("[clear screen]")
            return None
        if name == "read_key":
            return ""
        if name == "print_at":
            if args[0] < 0 or args[1] < 0:
                raise _RuntimeTrap("print_at failed: coordinates cannot be negative")
            self.stdout.append(args[2])
            return None
        # v0.4 OS I/O (in-memory FS for browser), args, time, and math.
        if name == "file_exists":
            return args[0] in self.mem_fs
        if name == "read_file":
            path = args[0]
            if path not in self.mem_fs:
                return _ResVal(False, f"cannot open file '{path}': No such file or directory")
            return _ResVal(True, self.mem_fs[path])
        if name == "write_file":
            self.mem_fs[args[0]] = args[1]
            return _ResVal(True, True)
        if name == "append_file":
            self.mem_fs[args[0]] = self.mem_fs.get(args[0], "") + args[1]
            return _ResVal(True, True)
        if name == "read_line":
            if self.stdin_pos >= len(self.stdin_lines):
                return _ResVal(False, "EOF")
            line = self.stdin_lines[self.stdin_pos]
            self.stdin_pos += 1
            return _ResVal(True, line)
        if name == "cli_args":
            return list(self.cli_args)
        if name == "now_ms":
            return int(_py_time.time() * 1000)
        if name == "monotonic_ms":
            return int(_py_time.monotonic() * 1000)
        if name == "abs_i64":
            if args[0] == INT64_MIN:
                raise _RuntimeTrap("integer overflow in abs_i64")
            return -args[0] if args[0] < 0 else args[0]
        if name == "min_i64":
            return args[0] if args[0] < args[1] else args[1]
        if name == "max_i64":
            return args[0] if args[0] > args[1] else args[1]
        if name == "sqrt":
            return math.sqrt(args[0]) if args[0] >= 0.0 else math.nan
        if name == "pow":
            return math.pow(args[0], args[1])
        if name == "floor":
            return float(math.floor(args[0])) if math.isfinite(args[0]) else args[0]
        if name == "ceil":
            return float(math.ceil(args[0])) if math.isfinite(args[0]) else args[0]
        # v0.5 game runtime primitives (headless stub in browser).
        if name == "game_open_window":
            if args[0] <= 0 or args[1] <= 0:
                raise _RuntimeTrap("open_window: width and height must be positive")
            self._game_open = True
            self._game_frames = 0
            return None
        if name == "game_set_fps":
            if args[0] <= 0:
                raise _RuntimeTrap("set_fps: fps must be positive")
            return None
        if name == "game_should_close":
            if not getattr(self, "_game_open", False) or getattr(self, "_game_frames", 0) >= 120:
                return True
            self._game_frames = getattr(self, "_game_frames", 0) + 1
            return False
        if name == "game_close_window":
            self._game_open = False
            return None
        if name == "game_delta_time":
            return 1.0 / 60.0
        if name in ("game_begin_draw", "game_end_draw", "game_clear", "game_draw_rect", "game_init_audio", "game_close_audio", "game_unload_texture", "game_unload_sound"):
            return None
        if name == "game_draw_circle":
            if args[2] < 0.0:
                raise _RuntimeTrap("draw_circle: radius cannot be negative")
            return None
        if name == "game_draw_text":
            if args[3] <= 0:
                raise _RuntimeTrap("draw_text: font size must be positive")
            return None
        if name in ("game_load_texture", "game_load_sound"):
            return _ResVal(False, f"{name} is not available in the browser")
        if name in ("game_draw_texture", "game_play_sound"):
            raise _RuntimeTrap(f"{name}: invalid or unloaded handle")
        if name in ("game_key_down", "game_key_pressed", "game_mouse_pressed"):
            return False
        if name in ("game_mouse_x", "game_mouse_y"):
            return 0

        # Extern C functions cannot run inside the browser interpreter.
        if name in self.check.extern_fns:
            raise _RuntimeTrap(f"extern C function '{name}' is not available in the browser")

        # Closure variable call.
        if name not in self.fn_map:
            clos: _ClosureVal = self._lookup(name)
            ctype = self.check.closure_call_types[id(call)]
            coerced = [self._coerce_opt(a, self.check.expr_types[id(ae)], exp_t) for a, ae, exp_t in zip(args, call.args, ctype.params)]
            saved = self.scopes
            local = dict(clos.env)
            for pn, av in zip(clos.param_names, coerced):
                local[pn] = av
            self.scopes = [local]
            try:
                if clos.block_body is not None:
                    for st in clos.block_body.statements:
                        self._exec_stmt(st)
                    return None
                assert clos.expr_body is not None
                return self._eval_expr(clos.expr_body)
            except _ReturnSignal as ret:
                return ret.value
            finally:
                self.scopes = saved

        return self._call_fn(self.fn_map[name], args)


def compile_only(source: str, file_label: str = "main.jn", stdlib_dir: Optional[str] = None) -> Dict[str, Any]:
    try:
        std_path = Path(stdlib_dir) if stdlib_dir else None
        program = load_program(file_label, entry_source=source, stdlib_dir=std_path)
        program = monomorphize(program)
        checked = TypeChecker().check(program)
        c_code = CEmitter(checked).emit(program)
        return {"ok": True, "stage": "ok", "c_code": c_code, "stderr": ""}
    except JanusError as exc:
        return {"ok": False, "stage": "compile", "c_code": "", "stderr": exc.format()}


def run_janus(
    source: str,
    stdin_text: str = "",
    file_label: str = "main.jn",
    cli_args: Optional[List[str]] = None,
    mem_fs: Optional[Dict[str, str]] = None,
    stdlib_dir: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        std_path = Path(stdlib_dir) if stdlib_dir else None
        program = load_program(file_label, entry_source=source, stdlib_dir=std_path)
        program = monomorphize(program)
        checked = TypeChecker().check(program)
        c_code = CEmitter(checked).emit(program)
    except JanusError as exc:
        return {"ok": False, "stage": "compile", "stdout": "", "stderr": exc.format(), "c_code": ""}

    runner = _Runner(program, checked, stdin_text, cli_args=cli_args, mem_fs=mem_fs)
    try:
        out = runner.run()
        return {"ok": True, "stage": "ok", "stdout": out, "stderr": "", "c_code": c_code}
    except _RuntimeTrap as exc:
        out = "\n".join(runner.stdout) + ("\n" if runner.stdout else "")
        return {"ok": False, "stage": "runtime", "stdout": out, "stderr": f"runtime error: {exc}", "c_code": c_code}
