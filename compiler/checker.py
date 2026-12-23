"""Static type checker, scope analyzer, mutability checker, and ARC type metadata for JANUS v0.2."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple, Union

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
    ListType,
    Program,
    ReturnStmt,
    SimpleType,
    Stmt,
    StringLit,
    StructDecl,
    StructLit,
    TypeNode,
    UnaryOp,
    VarRef,
    WeakType,
    WhileStmt,
)
from compiler.diagnostics import JanusError


# --- Semantic type values ---

@dataclass(frozen=True)
class PrimitiveType:
    name: str  # "i64", "bool", "String", "unit"

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class ListTypeVal:
    elem: "TypeVal"

    def __str__(self) -> str:
        return f"[{self.elem}]"


@dataclass(frozen=True)
class StructTypeVal:
    name: str

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class WeakTypeVal:
    target: StructTypeVal

    def __str__(self) -> str:
        return f"weak {self.target}"


TypeVal = Union[PrimitiveType, ListTypeVal, StructTypeVal, WeakTypeVal]

I64 = PrimitiveType("i64")
F64 = PrimitiveType("f64")
CHAR = PrimitiveType("char")
BOOL = PrimitiveType("bool")
STRING = PrimitiveType("String")
UNIT = PrimitiveType("unit")


def is_arc_strong(typ: TypeVal) -> bool:
    return typ == STRING or isinstance(typ, (ListTypeVal, StructTypeVal))


def is_weak(typ: TypeVal) -> bool:
    return isinstance(typ, WeakTypeVal)


@dataclass(frozen=True)
class FieldInfo:
    name: str
    typ: TypeVal
    is_weak: bool


@dataclass(frozen=True)
class StructInfo:
    name: str
    fields: List[FieldInfo]
    field_map: Dict[str, FieldInfo]


@dataclass(frozen=True)
class FnSig:
    name: str
    params: List[Tuple[str, TypeVal]]
    return_type: TypeVal


@dataclass(frozen=True)
class Symbol:
    name: str
    typ: TypeVal
    mutable: bool
    line: int
    column: int


@dataclass(frozen=True)
class CheckResult:
    expr_types: Dict[int, TypeVal]
    stmt_var_types: Dict[int, TypeVal]
    for_iter_types: Dict[int, TypeVal]
    structs: Dict[str, StructInfo]
    functions: Dict[str, FnSig]


def _root_var(expr: Expr) -> Optional[VarRef]:
    cur: Expr = expr
    while True:
        if isinstance(cur, VarRef):
            return cur
        if isinstance(cur, FieldAccess):
            cur = cur.target
            continue
        if isinstance(cur, IndexAccess):
            cur = cur.target
            continue
        return None


def _block_guarantees_return(block: Block) -> bool:
    for stmt in block.statements:
        if isinstance(stmt, ReturnStmt):
            return True
        if isinstance(stmt, IfStmt) and stmt.else_block is not None:
            if all(_block_guarantees_return(b) for _, b in stmt.branches) and _block_guarantees_return(stmt.else_block):
                return True
    return False


class TypeChecker:
    """Two-pass static type checker for JANUS v0.2."""

    def __init__(self) -> None:
        self.structs: Dict[str, StructInfo] = {}
        self.functions: Dict[str, FnSig] = {}
        self.scopes: List[Dict[str, Symbol]] = []
        self.all_declared: Set[str] = set()
        self.current_return_type: TypeVal = UNIT
        self.loop_depth = 0
        self.expr_types: Dict[int, TypeVal] = {}
        self.stmt_var_types: Dict[int, TypeVal] = {}
        self.for_iter_types: Dict[int, TypeVal] = {}

    def check(self, program: Program) -> CheckResult:
        # Pass 1a: Register struct names first so self/mutual struct references resolve.
        for s in program.structs:
            if s.name in self.structs:
                raise JanusError(s.file, s.line, s.column, f"duplicate struct '{s.name}'")
            if s.name in ("i64", "f64", "char", "bool", "String"):
                raise JanusError(s.file, s.line, s.column, f"cannot redefine built-in type '{s.name}'")
            self.structs[s.name] = StructInfo(s.name, [], {})

        # Pass 1b: Resolve struct field types.
        for s in program.structs:
            self._register_struct_fields(s)

        # Pass 1c: Register all function signatures for forward calls & recursion (V2-OQ-8).
        for fn in program.functions:
            self._register_fn_sig(fn)

        if "main" not in self.functions:
            raise JanusError(
                program.file,
                program.line,
                program.column,
                "program is missing entry point 'fn main()'",
                "define 'fn main() { ... }'",
            )
        main_sig = self.functions["main"]
        if main_sig.params or main_sig.return_type != UNIT:
            main_fn = next(f for f in program.functions if f.name == "main")
            raise JanusError(
                main_fn.file,
                main_fn.line,
                main_fn.column,
                "'fn main()' must take 0 parameters and have no return type",
                "change the signature to 'fn main()'",
            )

        # Pass 2: Type-check every function body.
        for fn in program.functions:
            self._check_fn_body(fn)

        return CheckResult(
            expr_types=self.expr_types,
            stmt_var_types=self.stmt_var_types,
            for_iter_types=self.for_iter_types,
            structs=self.structs,
            functions=self.functions,
        )

    def _resolve_type(self, node: TypeNode) -> TypeVal:
        if isinstance(node, SimpleType):
            if node.name == "i64":
                return I64
            if node.name == "f64":
                return F64
            if node.name == "char":
                return CHAR
            if node.name == "bool":
                return BOOL
            if node.name == "String":
                return STRING
            if node.name in self.structs:
                return StructTypeVal(node.name)
            raise JanusError(
                node.file,
                node.line,
                node.column,
                f"unknown type '{node.name}'",
                "use 'i64', 'bool', 'String', '[T]', 'weak Struct', or a declared struct name",
            )
        if isinstance(node, ListType):
            elem = self._resolve_type(node.elem)
            if is_weak(elem):
                raise JanusError(
                    node.file,
                    node.line,
                    node.column,
                    "lists of weak references are not supported in v0.2",
                    "store weak references on struct fields instead",
                )
            return ListTypeVal(elem)
        if isinstance(node, WeakType):
            target = self._resolve_type(node.target)
            if not isinstance(target, StructTypeVal):
                raise JanusError(
                    node.file,
                    node.line,
                    node.column,
                    f"'weak' can only reference a struct type, found '{target}'",
                    "use 'weak StructName'",
                )
            return WeakTypeVal(target)
        raise JanusError(node.file, node.line, node.column, "unsupported type expression")

    def _register_struct_fields(self, decl: StructDecl) -> None:
        fields: List[FieldInfo] = []
        field_map: Dict[str, FieldInfo] = {}
        for f in decl.fields:
            if f.name in field_map:
                raise JanusError(f.file, f.line, f.column, f"duplicate field '{f.name}' in struct '{decl.name}'")
            ftype = self._resolve_type(f.type_node)
            if f.is_weak:
                if not isinstance(ftype, StructTypeVal):
                    raise JanusError(
                        f.file,
                        f.line,
                        f.column,
                        f"weak field '{f.name}' must have a struct type, found '{ftype}'",
                        f"write 'weak {f.name}: SomeStruct'",
                    )
                ftype = WeakTypeVal(ftype)
            info = FieldInfo(name=f.name, typ=ftype, is_weak=isinstance(ftype, WeakTypeVal))
            fields.append(info)
            field_map[f.name] = info
        self.structs[decl.name] = StructInfo(decl.name, fields, field_map)

    def _register_fn_sig(self, fn: FnDecl) -> None:
        if fn.name in self.functions:
            raise JanusError(fn.file, fn.line, fn.column, f"duplicate function '{fn.name}'")
        seen_params: Set[str] = set()
        params: List[Tuple[str, TypeVal]] = []
        for p in fn.params:
            if p.name in seen_params:
                raise JanusError(p.file, p.line, p.column, f"duplicate parameter '{p.name}' in function '{fn.name}'")
            seen_params.add(p.name)
            params.append((p.name, self._resolve_type(p.type_node)))
        ret = self._resolve_type(fn.return_type) if fn.return_type is not None else UNIT
        self.functions[fn.name] = FnSig(fn.name, params, ret)

    def _check_fn_body(self, fn: FnDecl) -> None:
        sig = self.functions[fn.name]
        self.scopes = [{}]
        self.all_declared = set()
        self.current_return_type = sig.return_type
        self.loop_depth = 0
        for pname, ptype in sig.params:
            self.all_declared.add(pname)
            self.scopes[-1][pname] = Symbol(pname, ptype, mutable=False, line=fn.line, column=fn.column)
        try:
            for stmt in fn.body.statements:
                self._check_stmt(stmt)
        finally:
            self.scopes.pop()
        if sig.return_type != UNIT and not _block_guarantees_return(fn.body):
            raise JanusError(
                fn.file,
                fn.line,
                fn.column,
                f"function '{fn.name}' must return a value of type '{sig.return_type}' on every path",
                "add a 'return' statement covering all branches",
            )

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
                cond_t = self._check_expr(cond)
                if cond_t != BOOL:
                    raise JanusError(
                        cond.file,
                        cond.line,
                        cond.column,
                        f"'if' condition must have type 'bool', found '{cond_t}'",
                        "use a comparison or boolean expression",
                    )
                self._check_block(block)
            if stmt.else_block is not None:
                self._check_block(stmt.else_block)
        elif isinstance(stmt, WhileStmt):
            cond_t = self._check_expr(stmt.condition)
            if cond_t != BOOL:
                raise JanusError(
                    stmt.condition.file,
                    stmt.condition.line,
                    stmt.condition.column,
                    f"'while' condition must have type 'bool', found '{cond_t}'",
                    "use a comparison or boolean expression",
                )
            self.loop_depth += 1
            try:
                self._check_block(stmt.body)
            finally:
                self.loop_depth -= 1
        elif isinstance(stmt, ForStmt):
            self._check_for(stmt)
        elif isinstance(stmt, BreakStmt):
            if self.loop_depth == 0:
                raise JanusError(
                    stmt.file,
                    stmt.line,
                    stmt.column,
                    "'break' can only be used inside a loop",
                    "move 'break' inside a 'while' or 'for' loop",
                )
        elif isinstance(stmt, ContinueStmt):
            if self.loop_depth == 0:
                raise JanusError(
                    stmt.file,
                    stmt.line,
                    stmt.column,
                    "'continue' can only be used inside a loop",
                    "move 'continue' inside a 'while' or 'for' loop",
                )
        elif isinstance(stmt, ReturnStmt):
            self._check_return(stmt)
        elif isinstance(stmt, ExprStmt):
            self._check_expr(stmt.expr)

    def _check_let(self, stmt: LetStmt) -> None:
        if stmt.name in self.all_declared:
            raise JanusError(
                stmt.file,
                stmt.line,
                stmt.column,
                f"variable '{stmt.name}' is already declared in this function (shadowing is forbidden)",
                f"choose a different variable name instead of '{stmt.name}'",
            )
        expected_type = self._resolve_type(stmt.type_ann) if stmt.type_ann is not None else None
        if isinstance(stmt.value, ListLit) and not stmt.value.elements:
            if not isinstance(expected_type, ListTypeVal):
                raise JanusError(
                    stmt.value.file,
                    stmt.value.line,
                    stmt.value.column,
                    "empty list literal requires a type annotation",
                    f"write 'let {'mut ' if stmt.mutable else ''}{stmt.name}: [i64] = []'",
                )
            self.expr_types[id(stmt.value)] = expected_type
            final_type: TypeVal = expected_type
        else:
            val_type = self._check_expr(stmt.value)
            if val_type == UNIT:
                raise JanusError(
                    stmt.value.file,
                    stmt.value.line,
                    stmt.value.column,
                    "cannot bind a call that returns no value",
                    "initialize the variable with an expression that produces a value",
                )
            if expected_type is not None:
                if not self._is_assignable(expected_type, val_type):
                    raise JanusError(
                        stmt.value.file,
                        stmt.value.line,
                        stmt.value.column,
                        f"type mismatch: expected '{expected_type}', found '{val_type}'",
                        f"change the annotation to '{val_type}' or provide a '{expected_type}' value",
                    )
                final_type = expected_type
            else:
                final_type = val_type
        self.all_declared.add(stmt.name)
        self.scopes[-1][stmt.name] = Symbol(stmt.name, final_type, stmt.mutable, stmt.line, stmt.column)
        self.stmt_var_types[id(stmt)] = final_type

    def _is_assignable(self, target: TypeVal, value: TypeVal) -> bool:
        if target == value:
            return True
        if isinstance(target, WeakTypeVal) and isinstance(value, StructTypeVal) and target.target == value:
            return True
        return False

    def _check_assign(self, stmt: AssignStmt) -> None:
        target = stmt.target
        if isinstance(target, VarRef):
            sym = self._lookup(target.name)
            if sym is None:
                raise JanusError(
                    target.file,
                    target.line,
                    target.column,
                    f"cannot assign to undeclared variable '{target.name}'",
                    f"declare it first with 'let mut {target.name} = ...'",
                )
            if not sym.mutable:
                raise JanusError(
                    target.file,
                    target.line,
                    target.column,
                    f"cannot assign to immutable variable '{target.name}'",
                    f"change 'let {target.name}' to 'let mut {target.name}'",
                )
            target_t = sym.typ
        elif isinstance(target, FieldAccess):
            root = _root_var(target)
            if root is None:
                raise JanusError(target.file, target.line, target.column, "cannot mutate field on temporary value")
            sym = self._lookup(root.name)
            if sym is None:
                raise JanusError(root.file, root.line, root.column, f"undeclared variable '{root.name}'")
            if not sym.mutable:
                raise JanusError(
                    target.file,
                    target.line,
                    target.column,
                    f"cannot mutate field through immutable variable '{root.name}'",
                    f"change 'let {root.name}' to 'let mut {root.name}'",
                )
            target_t = self._check_expr(target)
        elif isinstance(target, IndexAccess):
            root = _root_var(target)
            if root is None:
                raise JanusError(target.file, target.line, target.column, "cannot mutate index on temporary list")
            sym = self._lookup(root.name)
            if sym is None:
                raise JanusError(root.file, root.line, root.column, f"undeclared variable '{root.name}'")
            if not sym.mutable:
                raise JanusError(
                    target.file,
                    target.line,
                    target.column,
                    f"cannot mutate list through immutable variable '{root.name}'",
                    f"change 'let {root.name}' to 'let mut {root.name}'",
                )
            target_t = self._check_expr(target)
        else:
            raise JanusError(stmt.file, stmt.line, stmt.column, "invalid assignment target")

        val_t = self._check_expr(stmt.value)
        if not self._is_assignable(target_t, val_t):
            raise JanusError(
                stmt.value.file,
                stmt.value.line,
                stmt.value.column,
                f"type mismatch in assignment: expected '{target_t}', found '{val_t}'",
                f"assign a value of type '{target_t}'",
            )
        self.stmt_var_types[id(stmt)] = target_t

    def _check_for(self, stmt: ForStmt) -> None:
        if stmt.var_name in self.all_declared:
            raise JanusError(
                stmt.file,
                stmt.line,
                stmt.column,
                f"loop variable '{stmt.var_name}' is already declared in this function (shadowing is forbidden)",
                f"choose a different loop variable name instead of '{stmt.var_name}'",
            )
        if stmt.end_expr is not None:
            start_t = self._check_expr(stmt.start_or_iter)
            end_t = self._check_expr(stmt.end_expr)
            if start_t != I64 or end_t != I64:
                raise JanusError(
                    stmt.file,
                    stmt.line,
                    stmt.column,
                    f"'for' range bounds must be 'i64', found '{start_t}' and '{end_t}'",
                    "use integer bounds such as 'for i in 0..10 {'",
                )
            iter_var_t: TypeVal = I64
        else:
            seq_t = self._check_expr(stmt.start_or_iter)
            if not isinstance(seq_t, ListTypeVal):
                raise JanusError(
                    stmt.start_or_iter.file,
                    stmt.start_or_iter.line,
                    stmt.start_or_iter.column,
                    f"cannot iterate over type '{seq_t}'",
                    "iterate over a list '[T]' or a range 'start..end'",
                )
            iter_var_t = seq_t.elem

        self.for_iter_types[id(stmt)] = iter_var_t
        self.all_declared.add(stmt.var_name)
        self.scopes.append({stmt.var_name: Symbol(stmt.var_name, iter_var_t, False, stmt.line, stmt.column)})
        self.loop_depth += 1
        try:
            for s in stmt.body.statements:
                self._check_stmt(s)
        finally:
            self.loop_depth -= 1
            self.scopes.pop()

    def _check_return(self, stmt: ReturnStmt) -> None:
        if stmt.value is None:
            if self.current_return_type != UNIT:
                raise JanusError(
                    stmt.file,
                    stmt.line,
                    stmt.column,
                    f"expected return value of type '{self.current_return_type}'",
                    f"write 'return <{self.current_return_type} expr>'",
                )
            return
        val_t = self._check_expr(stmt.value)
        if self.current_return_type == UNIT:
            raise JanusError(
                stmt.file,
                stmt.line,
                stmt.column,
                "cannot return a value from a function with no return type",
                "add '-> Type' to the function signature or use bare 'return'",
            )
        if not self._is_assignable(self.current_return_type, val_t):
            raise JanusError(
                stmt.value.file,
                stmt.value.line,
                stmt.value.column,
                f"return type mismatch: expected '{self.current_return_type}', found '{val_t}'",
                f"return a value of type '{self.current_return_type}'",
            )

    def _check_expr(self, expr: Expr) -> TypeVal:
        typ = self._infer_expr(expr)
        self.expr_types[id(expr)] = typ
        return typ

    def _infer_expr(self, expr: Expr) -> TypeVal:
        if isinstance(expr, IntLit):
            return I64
        if isinstance(expr, FloatLit):
            return F64
        if isinstance(expr, CharLit):
            return CHAR
        if isinstance(expr, BoolLit):
            return BOOL
        if isinstance(expr, StringLit):
            return STRING
        if isinstance(expr, InterpString):
            for part in expr.parts:
                if not isinstance(part, str):
                    pt = self._check_expr(part)
                    if pt not in (I64, F64, CHAR, BOOL, STRING):
                        raise JanusError(
                            part.file,
                            part.line,
                            part.column,
                            f"cannot interpolate type '{pt}' in string",
                            "interpolate 'i64', 'f64', 'char', 'bool', or 'String' values",
                        )
            return STRING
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
            op_t = self._check_expr(expr.operand)
            if expr.op == "-":
                if op_t not in (I64, F64):
                    raise JanusError(expr.file, expr.line, expr.column, f"unary '-' requires 'i64' or 'f64', found '{op_t}'")
                return op_t
            if expr.op == "not":
                if op_t != BOOL:
                    raise JanusError(expr.file, expr.line, expr.column, f"'not' requires 'bool', found '{op_t}'")
                return BOOL
            raise JanusError(expr.file, expr.line, expr.column, f"unsupported unary operator '{expr.op}'")
        if isinstance(expr, BinaryOp):
            return self._check_binop(expr)
        if isinstance(expr, Call):
            return self._check_call(expr)
        if isinstance(expr, FieldAccess):
            target_t = self._check_expr(expr.target)
            if not isinstance(target_t, StructTypeVal):
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"type '{target_t}' has no fields (cannot access '.{expr.field}')",
                    "access fields only on struct values",
                )
            info = self.structs[target_t.name]
            if expr.field not in info.field_map:
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"struct '{target_t.name}' has no field '{expr.field}'",
                    f"available fields: {', '.join(f.name for f in info.fields) or '(none)'}",
                )
            return info.field_map[expr.field].typ
        if isinstance(expr, IndexAccess):
            target_t = self._check_expr(expr.target)
            idx_t = self._check_expr(expr.index)
            if not isinstance(target_t, ListTypeVal):
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"cannot index into type '{target_t}'",
                    "indexing is supported on list types '[T]'",
                )
            if idx_t != I64:
                raise JanusError(
                    expr.index.file,
                    expr.index.line,
                    expr.index.column,
                    f"list index must have type 'i64', found '{idx_t}'",
                    "use an integer index expression",
                )
            return target_t.elem
        if isinstance(expr, ListLit):
            if not expr.elements:
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    "empty list literal requires a type annotation",
                    "write 'let xs: [i64] = []'",
                )
            first_t = self._check_expr(expr.elements[0])
            if first_t == UNIT or is_weak(first_t):
                raise JanusError(
                    expr.elements[0].file,
                    expr.elements[0].line,
                    expr.elements[0].column,
                    f"type '{first_t}' cannot be stored in a list",
                )
            for el in expr.elements[1:]:
                et = self._check_expr(el)
                if et != first_t:
                    raise JanusError(
                        el.file,
                        el.line,
                        el.column,
                        f"list element type mismatch: expected '{first_t}', found '{et}'",
                        "all elements in a list must have the same type",
                    )
            return ListTypeVal(first_t)
        if isinstance(expr, StructLit):
            if expr.name not in self.structs:
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"unknown struct '{expr.name}'",
                    f"declare 'struct {expr.name} {{ ... }}' at top level",
                )
            info = self.structs[expr.name]
            provided: Set[str] = set()
            for fname, fval in expr.fields:
                if fname not in info.field_map:
                    raise JanusError(expr.file, expr.line, expr.column, f"struct '{expr.name}' has no field '{fname}'")
                if fname in provided:
                    raise JanusError(expr.file, expr.line, expr.column, f"duplicate field '{fname}' in '{expr.name}' literal")
                provided.add(fname)
                expected = info.field_map[fname].typ
                if isinstance(fval, ListLit) and not fval.elements and isinstance(expected, ListTypeVal):
                    self.expr_types[id(fval)] = expected
                    got: TypeVal = expected
                else:
                    got = self._check_expr(fval)
                if not self._is_assignable(expected, got):
                    raise JanusError(
                        fval.file,
                        fval.line,
                        fval.column,
                        f"field '{fname}' of '{expr.name}' expects '{expected}', found '{got}'",
                        f"provide a value of type '{expected}'",
                    )
            missing = [f.name for f in info.fields if f.name not in provided]
            if missing:
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"missing field(s) in '{expr.name}' literal: {', '.join(missing)}",
                    "initialize all declared struct fields",
                )
            return StructTypeVal(expr.name)
        raise JanusError(expr.file, expr.line, expr.column, "unsupported expression node")

    def _check_binop(self, expr: BinaryOp) -> TypeVal:
        left_t = self._check_expr(expr.left)
        right_t = self._check_expr(expr.right)
        if expr.op in ("and", "or"):
            if left_t != BOOL or right_t != BOOL:
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"operator '{expr.op}' requires two 'bool' operands, found '{left_t}' and '{right_t}'",
                    "use boolean operands with 'and' / 'or'",
                )
            return BOOL
        if expr.op == "+" and left_t == STRING and right_t == STRING:
            return STRING
        if expr.op in ("+", "-", "*", "/") and left_t == F64 and right_t == F64:
            return F64
        if expr.op in ("+", "-", "*", "/", "%"):
            if left_t != I64 or right_t != I64:
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"operator '{expr.op}' requires matching 'i64' operands (or 'f64' for +-*/, 'String' for '+'), found '{left_t}' and '{right_t}'",
                )
            return I64
        if expr.op in ("<", "<=", ">", ">="):
            if left_t != right_t or left_t not in (I64, F64, CHAR):
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"operator '{expr.op}' requires matching 'i64', 'f64', or 'char' operands, found '{left_t}' and '{right_t}'",
                )
            return BOOL
        if expr.op in ("==", "!="):
            if left_t != right_t or left_t not in (I64, F64, CHAR, BOOL, STRING):
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"operator '{expr.op}' requires matching 'i64', 'f64', 'char', 'bool', or 'String' operands, found '{left_t}' and '{right_t}'",
                )
            return BOOL
        raise JanusError(expr.file, expr.line, expr.column, f"unsupported binary operator '{expr.op}'")

    def _require_mutable_list(self, call: Call, arg: Expr, op_name: str) -> ListTypeVal:
        arg_t = self._check_expr(arg)
        if not isinstance(arg_t, ListTypeVal):
            raise JanusError(arg.file, arg.line, arg.column, f"{op_name} expects a list '[T]', found '{arg_t}'")
        root = _root_var(arg)
        if root is None:
            raise JanusError(arg.file, arg.line, arg.column, f"cannot call {op_name} on a temporary list")
        sym = self._lookup(root.name)
        if sym is None or not sym.mutable:
            raise JanusError(
                call.file,
                call.line,
                call.column,
                f"cannot call {op_name} on immutable list '{root.name}'",
                f"change 'let {root.name}' to 'let mut {root.name}'",
            )
        return arg_t

    def _check_call(self, call: Call) -> TypeVal:
        name = call.name
        args = call.args

        if name == "print":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"print expects exactly 1 argument, found {len(args)}")
            arg_t = self._check_expr(args[0])
            if arg_t not in (STRING, I64, F64, CHAR, BOOL):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"print cannot accept type '{arg_t}'")
            return UNIT
        if name == "to_f64":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"to_f64 expects 1 argument, found {len(args)}")
            a0 = self._check_expr(args[0])
            if a0 != I64:
                raise JanusError(args[0].file, args[0].line, args[0].column, f"to_f64 expects 'i64', found '{a0}'")
            return F64
        if name == "to_i64":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"to_i64 expects 1 argument, found {len(args)}")
            a0 = self._check_expr(args[0])
            if a0 != F64:
                raise JanusError(args[0].file, args[0].line, args[0].column, f"to_i64 expects 'f64', found '{a0}'")
            return I64
        if name == "char_at":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, f"char_at expects 2 arguments (s, index), found {len(args)}")
            a0, a1 = self._check_expr(args[0]), self._check_expr(args[1])
            if a0 != STRING or a1 != I64:
                raise JanusError(call.file, call.line, call.column, f"char_at expects (String, i64), found ({a0}, {a1})")
            return CHAR
        if name == "is_digit":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"is_digit expects 1 argument, found {len(args)}")
            a0 = self._check_expr(args[0])
            if a0 != CHAR:
                raise JanusError(args[0].file, args[0].line, args[0].column, f"is_digit expects 'char', found '{a0}'")
            return BOOL
        if name == "char_to_i64":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"char_to_i64 expects 1 argument, found {len(args)}")
            a0 = self._check_expr(args[0])
            if a0 != CHAR:
                raise JanusError(args[0].file, args[0].line, args[0].column, f"char_to_i64 expects 'char', found '{a0}'")
            return I64
        if name == "read_int":
            if len(args) != 0:
                raise JanusError(call.file, call.line, call.column, f"read_int expects 0 arguments, found {len(args)}")
            return I64
        if name == "random":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, f"random expects 2 arguments (min, max), found {len(args)}")
            a0, a1 = self._check_expr(args[0]), self._check_expr(args[1])
            if a0 != I64 or a1 != I64:
                raise JanusError(call.file, call.line, call.column, f"random requires two 'i64' arguments, found '{a0}' and '{a1}'")
            return I64
        if name == "len":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"len expects 1 argument, found {len(args)}")
            a0 = self._check_expr(args[0])
            if a0 != STRING and not isinstance(a0, ListTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"len expects 'String' or '[T]', found '{a0}'")
            return I64
        if name == "push":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, f"push expects 2 arguments (list, value), found {len(args)}")
            list_t = self._require_mutable_list(call, args[0], "push")
            val_t = self._check_expr(args[1])
            if val_t != list_t.elem:
                raise JanusError(args[1].file, args[1].line, args[1].column, f"push element type mismatch: expected '{list_t.elem}', found '{val_t}'")
            return UNIT
        if name == "pop":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"pop expects 1 argument (list), found {len(args)}")
            list_t = self._require_mutable_list(call, args[0], "pop")
            return list_t.elem
        if name == "is_alive":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"is_alive expects 1 argument, found {len(args)}")
            a0 = self._check_expr(args[0])
            if not isinstance(a0, WeakTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"is_alive expects a 'weak' reference, found '{a0}'")
            return BOOL
        if name == "weak_get":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"weak_get expects 1 argument, found {len(args)}")
            a0 = self._check_expr(args[0])
            if not isinstance(a0, WeakTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"weak_get expects a 'weak' reference, found '{a0}'")
            return a0.target
        if name in ("term_init", "term_restore", "clear_screen"):
            if len(args) != 0:
                raise JanusError(call.file, call.line, call.column, f"{name} expects 0 arguments, found {len(args)}")
            return UNIT
        if name == "read_key":
            if len(args) != 0:
                raise JanusError(call.file, call.line, call.column, f"read_key expects 0 arguments, found {len(args)}")
            return STRING
        if name == "sleep_ms":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"sleep_ms expects 1 argument, found {len(args)}")
            a0 = self._check_expr(args[0])
            if a0 != I64:
                raise JanusError(args[0].file, args[0].line, args[0].column, f"sleep_ms expects 'i64', found '{a0}'")
            return UNIT
        if name == "print_at":
            if len(args) != 3:
                raise JanusError(call.file, call.line, call.column, f"print_at expects 3 arguments (x, y, text), found {len(args)}")
            ax, ay, at = self._check_expr(args[0]), self._check_expr(args[1]), self._check_expr(args[2])
            if ax != I64 or ay != I64 or at != STRING:
                raise JanusError(call.file, call.line, call.column, f"print_at expects (i64, i64, String), found ({ax}, {ay}, {at})")
            return UNIT

        if name in self.functions:
            sig = self.functions[name]
            if len(args) != len(sig.params):
                raise JanusError(
                    call.file,
                    call.line,
                    call.column,
                    f"function '{name}' expects {len(sig.params)} argument(s), found {len(args)}",
                )
            for (pname, expected), arg in zip(sig.params, args):
                got = self._check_expr(arg)
                if not self._is_assignable(expected, got):
                    raise JanusError(
                        arg.file,
                        arg.line,
                        arg.column,
                        f"argument '{pname}' of '{name}' expects '{expected}', found '{got}'",
                    )
            return sig.return_type

        raise JanusError(
            call.file,
            call.line,
            call.column,
            f"unknown function '{name}'",
            "check the function name or define it at top level",
        )
