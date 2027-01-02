"""Static type checker, scope/mutability analyzer, and v0.3 semantic metadata."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple, Union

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
    ExternFnDecl,
    FieldAccess,
    FloatLit,
    FnDecl,
    FnType,
    ForStmt,
    GenericType,
    IfStmt,
    ImplBlock,
    IndexAccess,
    IntLit,
    InterfaceDecl,
    InterpString,
    LetStmt,
    ListLit,
    ListType,
    MatchExpr,
    MethodCall,
    NoneLit,
    OptionalType,
    Program,
    ReturnStmt,
    SimpleType,
    Stmt,
    StringLit,
    StructDecl,
    StructLit,
    TryOp,
    TypeNode,
    UnaryOp,
    UnsafeBlock,
    VarRef,
    WeakType,
    WhileStmt,
)
from compiler.diagnostics import JanusError


# --- Semantic type values ---

@dataclass(frozen=True)
class PrimitiveType:
    name: str  # "i64", "f64", "char", "bool", "String", "unit"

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
class EnumTypeVal:
    name: str

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class WeakTypeVal:
    target: StructTypeVal

    def __str__(self) -> str:
        return f"weak {self.target}"


@dataclass(frozen=True)
class OptionalTypeVal:
    inner: "TypeVal"

    def __str__(self) -> str:
        return f"{self.inner}?"


@dataclass(frozen=True)
class ResultTypeVal:
    ok_type: "TypeVal"
    err_type: "TypeVal"

    def __str__(self) -> str:
        return f"Result<{self.ok_type}, {self.err_type}>"


@dataclass(frozen=True)
class MapTypeVal:
    key: "TypeVal"
    val: "TypeVal"

    def __str__(self) -> str:
        return f"Map<{self.key}, {self.val}>"


@dataclass(frozen=True)
class SetTypeVal:
    elem: "TypeVal"

    def __str__(self) -> str:
        return f"Set<{self.elem}>"


@dataclass(frozen=True)
class InterfaceTypeVal:
    name: str

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class ClosureTypeVal:
    params: Tuple["TypeVal", ...]
    return_type: "TypeVal"

    def __str__(self) -> str:
        ps = ", ".join(str(p) for p in self.params)
        return f"fn({ps}) -> {self.return_type}"


TypeVal = Union[
    PrimitiveType,
    ListTypeVal,
    StructTypeVal,
    EnumTypeVal,
    WeakTypeVal,
    OptionalTypeVal,
    ResultTypeVal,
    MapTypeVal,
    SetTypeVal,
    InterfaceTypeVal,
    ClosureTypeVal,
]

I64 = PrimitiveType("i64")
I32 = PrimitiveType("i32")
U8 = PrimitiveType("u8")
F64 = PrimitiveType("f64")
F32 = PrimitiveType("f32")
CHAR = PrimitiveType("char")
BOOL = PrimitiveType("bool")
STRING = PrimitiveType("String")
UNIT = PrimitiveType("unit")
NUMERIC_TYPES = (I64, I32, U8, F64, F32)


def is_arc_strong(typ: TypeVal) -> bool:
    return typ == STRING or isinstance(typ, (ListTypeVal, StructTypeVal, EnumTypeVal, MapTypeVal, SetTypeVal))


def is_weak(typ: TypeVal) -> bool:
    return isinstance(typ, WeakTypeVal)


def is_wrapper(typ: TypeVal) -> bool:
    return isinstance(typ, (OptionalTypeVal, ResultTypeVal, InterfaceTypeVal, ClosureTypeVal))


def is_hashable_key(typ: TypeVal) -> bool:
    return typ in (I64, BOOL, CHAR, STRING)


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
class VariantInfo:
    name: str
    tag: int
    fields: List[TypeVal]


@dataclass(frozen=True)
class EnumInfo:
    name: str
    variants: List[VariantInfo]
    variant_map: Dict[str, VariantInfo]


@dataclass(frozen=True)
class FnSig:
    name: str
    params: List[Tuple[str, TypeVal]]
    return_type: TypeVal
    has_self: bool = False
    self_mutable: bool = False
    c_name: str = ""
    is_extern: bool = False


@dataclass(frozen=True)
class InterfaceInfo:
    name: str
    methods: List[FnSig]
    method_map: Dict[str, FnSig]


@dataclass(frozen=True)
class ClosureInfo:
    closure_id: int
    typ: ClosureTypeVal
    captures: List[Tuple[str, TypeVal]]
    param_names: List[str]
    expr_body: Optional[Expr]
    block_body: Optional[Block]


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
    enums: Dict[str, EnumInfo]
    interfaces: Dict[str, InterfaceInfo]
    impl_methods: Dict[Tuple[str, str], FnSig]  # (type_name, method_name) -> FnSig
    iface_impls: Dict[Tuple[str, str], Dict[str, FnSig]]  # (iface, type) -> method_name -> FnSig
    functions: Dict[str, FnSig]
    closures: Dict[int, ClosureInfo] = field(default_factory=dict)  # id(ClosureExpr) -> ClosureInfo
    closure_call_types: Dict[int, ClosureTypeVal] = field(default_factory=dict)  # id(Call) -> declared ClosureTypeVal
    method_targets: Dict[int, Tuple[str, str]] = field(default_factory=dict)  # id(MethodCall) -> (kind, name)
    # kind: "enum", "method", "interface", "builtin"
    enum_ctors: Dict[int, Tuple[str, str]] = field(default_factory=dict)  # id(MethodCall/FieldAccess) -> (enum, variant)
    program_methods: List[Tuple[FnDecl, FnSig]] = field(default_factory=list)
    extern_fns: Dict[str, FnSig] = field(default_factory=dict)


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
        if isinstance(stmt, ExprStmt) and isinstance(stmt.expr, MatchExpr):
            if all(
                isinstance(arm.body, Block) and _block_guarantees_return(arm.body)
                for arm in stmt.expr.arms
            ):
                return True
    return False


class TypeChecker:
    """Two-pass static type checker for JANUS v0.3."""

    def __init__(self) -> None:
        self.structs: Dict[str, StructInfo] = {}
        self.enums: Dict[str, EnumInfo] = {}
        self.interfaces: Dict[str, InterfaceInfo] = {}
        self.impl_methods: Dict[Tuple[str, str], FnSig] = {}
        self.iface_impls: Dict[Tuple[str, str], Dict[str, FnSig]] = {}
        self.functions: Dict[str, FnSig] = {}
        self.extern_fns: Dict[str, FnSig] = {}
        self.program_methods: List[Tuple[FnDecl, FnSig]] = []

        self.scopes: List[Dict[str, Symbol]] = []
        self.all_declared: Set[str] = set()
        self.current_return_type: TypeVal = UNIT
        self.loop_depth = 0
        self.unsafe_depth = 0
        self.closure_counter = 0

        self.expr_types: Dict[int, TypeVal] = {}
        self.stmt_var_types: Dict[int, TypeVal] = {}
        self.for_iter_types: Dict[int, TypeVal] = {}
        self.closures: Dict[int, ClosureInfo] = {}
        self.closure_call_types: Dict[int, ClosureTypeVal] = {}
        self.method_targets: Dict[int, Tuple[str, str]] = {}
        self.enum_ctors: Dict[int, Tuple[str, str]] = {}

        # Optional capture tracking during closure checking.
        self._capture_stack: List[Tuple[Set[str], Dict[str, TypeVal]]] = []

    def check(self, program: Program) -> CheckResult:
        # Pass 1a: Register struct, enum, and interface names.
        for s in program.structs:
            if s.name in self.structs or s.name in self.enums or s.name in self.interfaces:
                raise JanusError(s.file, s.line, s.column, f"duplicate type '{s.name}'")
            if s.name in ("i64", "f64", "char", "bool", "String"):
                raise JanusError(s.file, s.line, s.column, f"cannot redefine built-in type '{s.name}'")
            self.structs[s.name] = StructInfo(s.name, [], {})

        for e in program.enums:
            if e.name in self.structs or e.name in self.enums or e.name in self.interfaces:
                raise JanusError(e.file, e.line, e.column, f"duplicate type '{e.name}'")
            self.enums[e.name] = EnumInfo(e.name, [], {})

        for iface in program.interfaces:
            if iface.name in self.structs or iface.name in self.enums or iface.name in self.interfaces:
                raise JanusError(iface.file, iface.line, iface.column, f"duplicate type '{iface.name}'")
            self.interfaces[iface.name] = InterfaceInfo(iface.name, [], {})

        # Pass 1b: Resolve struct fields, enum variants, and interface signatures.
        for s in program.structs:
            self._register_struct_fields(s)
        for e in program.enums:
            self._register_enum_variants(e)
        for iface in program.interfaces:
            self._register_interface(iface)

        # Pass 1c: Register extern functions, free functions, and impl methods.
        for ext in program.extern_fns:
            self._register_extern_fn_sig(ext)
        for fn in program.functions:
            self._register_fn_sig(fn)
        for imp in program.impls:
            self._register_impl_sigs(imp)

        if "main" not in self.functions or self.functions["main"].is_extern:
            raise JanusError(program.file, program.line, program.column, "program is missing entry point 'fn main()'", "define 'fn main() { ... }'")
        main_sig = self.functions["main"]
        if main_sig.params or main_sig.return_type != UNIT:
            main_fn = next(f for f in program.functions if f.name == "main")
            raise JanusError(main_fn.file, main_fn.line, main_fn.column, "'fn main()' must take 0 parameters and have no return type")

        # Pass 2: Check function and method bodies.
        for fn in program.functions:
            self._check_fn_body(fn, self.functions[fn.name])
        for imp in program.impls:
            self._check_impl_bodies(imp)

        return CheckResult(
            expr_types=self.expr_types,
            stmt_var_types=self.stmt_var_types,
            for_iter_types=self.for_iter_types,
            structs=self.structs,
            enums=self.enums,
            interfaces=self.interfaces,
            impl_methods=self.impl_methods,
            iface_impls=self.iface_impls,
            functions=self.functions,
            closures=self.closures,
            closure_call_types=self.closure_call_types,
            method_targets=self.method_targets,
            enum_ctors=self.enum_ctors,
            program_methods=self.program_methods,
            extern_fns=self.extern_fns,
        )

    def _resolve_type(self, node: TypeNode) -> TypeVal:
        if isinstance(node, SimpleType):
            if node.name == "i64":
                return I64
            if node.name == "i32":
                return I32
            if node.name == "u8":
                return U8
            if node.name == "f64":
                return F64
            if node.name == "f32":
                return F32
            if node.name == "char":
                return CHAR
            if node.name == "bool":
                return BOOL
            if node.name == "String":
                return STRING
            if node.name in self.structs:
                return StructTypeVal(node.name)
            if node.name in self.enums:
                return EnumTypeVal(node.name)
            if node.name in self.interfaces:
                return InterfaceTypeVal(node.name)
            raise JanusError(node.file, node.line, node.column, f"unknown type '{node.name}'")
        if isinstance(node, ListType):
            elem = self._resolve_type(node.elem)
            if is_weak(elem):
                raise JanusError(node.file, node.line, node.column, "lists of weak references are not supported")
            return ListTypeVal(elem)
        if isinstance(node, WeakType):
            target = self._resolve_type(node.target)
            if not isinstance(target, StructTypeVal):
                raise JanusError(node.file, node.line, node.column, f"'weak' can only reference a struct type, found '{target}'")
            return WeakTypeVal(target)
        if isinstance(node, OptionalType):
            inner = self._resolve_type(node.inner)
            if inner == UNIT or is_weak(inner):
                raise JanusError(node.file, node.line, node.column, f"cannot form optional type '{inner}?'")
            return OptionalTypeVal(inner)
        if isinstance(node, GenericType):
            if node.name == "Result":
                if len(node.args) != 2:
                    raise JanusError(node.file, node.line, node.column, "Result expects 2 type arguments: Result<T, E>")
                return ResultTypeVal(self._resolve_type(node.args[0]), self._resolve_type(node.args[1]))
            if node.name == "Map":
                if len(node.args) != 2:
                    raise JanusError(node.file, node.line, node.column, "Map expects 2 type arguments: Map<K, V>")
                kt = self._resolve_type(node.args[0])
                vt = self._resolve_type(node.args[1])
                if not is_hashable_key(kt):
                    raise JanusError(node.file, node.line, node.column, f"Map key type must be i64, bool, char, or String, found '{kt}'")
                return MapTypeVal(kt, vt)
            if node.name == "Set":
                if len(node.args) != 1:
                    raise JanusError(node.file, node.line, node.column, "Set expects 1 type argument: Set<T>")
                et = self._resolve_type(node.args[0])
                if not is_hashable_key(et):
                    raise JanusError(node.file, node.line, node.column, f"Set element type must be i64, bool, char, or String, found '{et}'")
                return SetTypeVal(et)
            raise JanusError(node.file, node.line, node.column, f"unknown generic type '{node.name}'")
        if isinstance(node, FnType):
            ptypes = tuple(self._resolve_type(p) for p in node.params)
            rt = self._resolve_type(node.return_type) if node.return_type is not None else UNIT
            return ClosureTypeVal(ptypes, rt)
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
                    raise JanusError(f.file, f.line, f.column, f"weak field '{f.name}' must have a struct type, found '{ftype}'")
                ftype = WeakTypeVal(ftype)
            info = FieldInfo(name=f.name, typ=ftype, is_weak=isinstance(ftype, WeakTypeVal))
            fields.append(info)
            field_map[f.name] = info
        self.structs[decl.name] = StructInfo(decl.name, fields, field_map)

    def _register_enum_variants(self, decl: EnumDecl) -> None:
        variants: List[VariantInfo] = []
        variant_map: Dict[str, VariantInfo] = {}
        for tag, v in enumerate(decl.variants):
            if v.name in variant_map:
                raise JanusError(v.file, v.line, v.column, f"duplicate variant '{v.name}' in enum '{decl.name}'")
            vfields = [self._resolve_type(ft) for ft in v.fields]
            info = VariantInfo(name=v.name, tag=tag, fields=vfields)
            variants.append(info)
            variant_map[v.name] = info
        self.enums[decl.name] = EnumInfo(decl.name, variants, variant_map)

    def _register_interface(self, iface: InterfaceDecl) -> None:
        methods: List[FnSig] = []
        mmap: Dict[str, FnSig] = {}
        for m in iface.methods:
            if not m.has_self:
                raise JanusError(m.file, m.line, m.column, f"interface method '{m.name}' must take 'self' as first parameter")
            if m.name in mmap:
                raise JanusError(m.file, m.line, m.column, f"duplicate method '{m.name}' in interface '{iface.name}'")
            params = [(p.name, self._resolve_type(p.type_node)) for p in m.params]
            ret = self._resolve_type(m.return_type) if m.return_type is not None else UNIT
            sig = FnSig(m.name, params, ret, has_self=True, self_mutable=m.self_mutable)
            methods.append(sig)
            mmap[m.name] = sig
        self.interfaces[iface.name] = InterfaceInfo(iface.name, methods, mmap)

    def _register_extern_fn_sig(self, ext: ExternFnDecl) -> None:
        if ext.name in self.functions or ext.name in self.extern_fns:
            raise JanusError(ext.file, ext.line, ext.column, f"duplicate extern function '{ext.name}'")
        seen_params: Set[str] = set()
        params: List[Tuple[str, TypeVal]] = []
        allowed = (I64, I32, U8, F64, F32, CHAR, BOOL, STRING)
        for p in ext.params:
            if p.name in seen_params:
                raise JanusError(p.file, p.line, p.column, f"duplicate parameter '{p.name}' in extern function '{ext.name}'")
            seen_params.add(p.name)
            pt = self._resolve_type(p.type_node)
            if pt not in allowed:
                raise JanusError(
                    p.file,
                    p.line,
                    p.column,
                    f"extern function parameter '{p.name}' has unsupported C ABI type '{pt}'",
                    "use i64, i32, u8, f64, f32, char, bool, or String",
                )
            params.append((p.name, pt))
        ret = self._resolve_type(ext.return_type) if ext.return_type is not None else UNIT
        if ret != UNIT and ret not in allowed:
            assert ext.return_type is not None
            raise JanusError(
                ext.return_type.file,
                ext.return_type.line,
                ext.return_type.column,
                f"extern function return type '{ret}' is not supported across C ABI",
                "use i64, i32, u8, f64, f32, char, bool, or String",
            )
        sig = FnSig(ext.name, params, ret, c_name=ext.name, is_extern=True)
        self.extern_fns[ext.name] = sig
        self.functions[ext.name] = sig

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
        self.functions[fn.name] = FnSig(fn.name, params, ret, c_name=f"jn_uf_{fn.name}")

    def _register_impl_sigs(self, imp: ImplBlock) -> None:
        if imp.target_name not in self.structs and imp.target_name not in self.enums:
            raise JanusError(imp.file, imp.line, imp.column, f"unknown target type '{imp.target_name}' in impl block")
        target_t: TypeVal = StructTypeVal(imp.target_name) if imp.target_name in self.structs else EnumTypeVal(imp.target_name)
        if imp.interface_name is not None:
            if imp.interface_name not in self.interfaces:
                raise JanusError(imp.file, imp.line, imp.column, f"unknown interface '{imp.interface_name}'")
            iface_info = self.interfaces[imp.interface_name]
            impl_map: Dict[str, FnSig] = {}
            for m in imp.methods:
                if not m.has_self:
                    raise JanusError(m.file, m.line, m.column, f"method '{m.name}' must take 'self' as first parameter")
                params = [("self", target_t)] + [(p.name, self._resolve_type(p.type_node)) for p in m.params]
                ret = self._resolve_type(m.return_type) if m.return_type is not None else UNIT
                c_name = f"jn_um_{imp.target_name}__{imp.interface_name}__{m.name}"
                sig = FnSig(m.name, params, ret, has_self=True, self_mutable=m.self_mutable, c_name=c_name)
                if m.name not in iface_info.method_map:
                    raise JanusError(m.file, m.line, m.column, f"method '{m.name}' is not declared in interface '{imp.interface_name}'")
                expected = iface_info.method_map[m.name]
                if len(m.params) != len(expected.params) or any(a[1] != b[1] for a, b in zip(params[1:], expected.params)) or ret != expected.return_type:
                    raise JanusError(m.file, m.line, m.column, f"method '{m.name}' signature does not match interface '{imp.interface_name}'")
                impl_map[m.name] = sig
                self.impl_methods[(imp.target_name, m.name)] = sig
                self.program_methods.append((m, sig))
            missing = [m.name for m in iface_info.methods if m.name not in impl_map]
            if missing:
                raise JanusError(imp.file, imp.line, imp.column, f"impl {imp.interface_name} for {imp.target_name} is missing method(s): {', '.join(missing)}")
            self.iface_impls[(imp.interface_name, imp.target_name)] = impl_map
        else:
            for m in imp.methods:
                if not m.has_self:
                    raise JanusError(m.file, m.line, m.column, f"method '{m.name}' must take 'self' as first parameter")
                params = [("self", target_t)] + [(p.name, self._resolve_type(p.type_node)) for p in m.params]
                ret = self._resolve_type(m.return_type) if m.return_type is not None else UNIT
                c_name = f"jn_um_{imp.target_name}__{m.name}"
                sig = FnSig(m.name, params, ret, has_self=True, self_mutable=m.self_mutable, c_name=c_name)
                if (imp.target_name, m.name) in self.impl_methods:
                    raise JanusError(m.file, m.line, m.column, f"duplicate method '{m.name}' on '{imp.target_name}'")
                self.impl_methods[(imp.target_name, m.name)] = sig
                self.program_methods.append((m, sig))

    def _check_impl_bodies(self, imp: ImplBlock) -> None:
        for m in imp.methods:
            sig = self.impl_methods[(imp.target_name, m.name)]
            self._check_fn_body(m, sig)

    def _check_fn_body(self, fn: FnDecl, sig: FnSig) -> None:
        self.scopes = [{}]
        self.all_declared = set()
        self.current_return_type = sig.return_type
        self.loop_depth = 0
        self.unsafe_depth = 0
        for pname, ptype in sig.params:
            is_mut = pname == "self" and sig.self_mutable
            self.all_declared.add(pname)
            self.scopes[-1][pname] = Symbol(pname, ptype, mutable=is_mut, line=fn.line, column=fn.column)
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

    def _is_assignable(self, target: TypeVal, value: TypeVal) -> bool:
        if target == value:
            return True
        if isinstance(target, WeakTypeVal) and isinstance(value, StructTypeVal) and target.target == value:
            return True
        if isinstance(target, OptionalTypeVal) and target.inner == value:
            return True
        if isinstance(target, InterfaceTypeVal) and isinstance(value, (StructTypeVal, EnumTypeVal)):
            return (target.name, value.name) in self.iface_impls
        return False

    def _check_expr_with_expected(self, expr: Expr, expected: Optional[TypeVal]) -> TypeVal:
        if expected is not None:
            if isinstance(expr, NoneLit):
                if not isinstance(expected, (OptionalTypeVal, WeakTypeVal)):
                    raise JanusError(expr.file, expr.line, expr.column, f"'none' requires optional type 'T?' or 'weak T', found '{expected}'")
                self.expr_types[id(expr)] = expected
                return expected
            if isinstance(expr, ListLit) and not expr.elements and isinstance(expected, ListTypeVal):
                self.expr_types[id(expr)] = expected
                return expected
            if isinstance(expr, Call) and expr.name == "map_new" and not expr.args and isinstance(expected, MapTypeVal):
                self.expr_types[id(expr)] = expected
                return expected
            if isinstance(expr, Call) and expr.name == "set_new" and not expr.args and isinstance(expected, SetTypeVal):
                self.expr_types[id(expr)] = expected
                return expected
            if isinstance(expr, Call) and expr.name == "ok" and isinstance(expected, ResultTypeVal):
                if len(expr.args) != 1:
                    raise JanusError(expr.file, expr.line, expr.column, "ok() expects exactly 1 argument")
                got = self._check_expr_with_expected(expr.args[0], expected.ok_type)
                if not self._is_assignable(expected.ok_type, got):
                    raise JanusError(expr.args[0].file, expr.args[0].line, expr.args[0].column, f"ok() expects '{expected.ok_type}', found '{got}'")
                self.expr_types[id(expr)] = expected
                return expected
            if isinstance(expr, Call) and expr.name == "err" and isinstance(expected, ResultTypeVal):
                if len(expr.args) != 1:
                    raise JanusError(expr.file, expr.line, expr.column, "err() expects exactly 1 argument")
                got = self._check_expr_with_expected(expr.args[0], expected.err_type)
                if not self._is_assignable(expected.err_type, got):
                    raise JanusError(expr.args[0].file, expr.args[0].line, expr.args[0].column, f"err() expects '{expected.err_type}', found '{got}'")
                self.expr_types[id(expr)] = expected
                return expected
            if isinstance(expr, Call) and expr.name == "some" and isinstance(expected, OptionalTypeVal):
                if len(expr.args) != 1:
                    raise JanusError(expr.file, expr.line, expr.column, "some() expects exactly 1 argument")
                got = self._check_expr_with_expected(expr.args[0], expected.inner)
                if not self._is_assignable(expected.inner, got):
                    raise JanusError(expr.args[0].file, expr.args[0].line, expr.args[0].column, f"some() expects '{expected.inner}', found '{got}'")
                self.expr_types[id(expr)] = expected
                return expected
            if isinstance(expr, MatchExpr):
                return self._check_match(expr, expected)
            if isinstance(expr, ClosureExpr) and isinstance(expected, ClosureTypeVal):
                return self._check_closure(expr, expected)
            if isinstance(expr, ListLit) and isinstance(expected, ListTypeVal):
                for el in expr.elements:
                    et = self._check_expr_with_expected(el, expected.elem)
                    if not self._is_assignable(expected.elem, et):
                        raise JanusError(el.file, el.line, el.column, f"list element expects '{expected.elem}', found '{et}'")
                self.expr_types[id(expr)] = expected
                return expected
        return self._check_expr(expr)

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
                    raise JanusError(cond.file, cond.line, cond.column, f"'if' condition must have type 'bool', found '{cond_t}'")
                self._check_block(block)
            if stmt.else_block is not None:
                self._check_block(stmt.else_block)
        elif isinstance(stmt, WhileStmt):
            cond_t = self._check_expr(stmt.condition)
            if cond_t != BOOL:
                raise JanusError(stmt.condition.file, stmt.condition.line, stmt.condition.column, f"'while' condition must have type 'bool', found '{cond_t}'")
            self.loop_depth += 1
            try:
                self._check_block(stmt.body)
            finally:
                self.loop_depth -= 1
        elif isinstance(stmt, ForStmt):
            self._check_for(stmt)
        elif isinstance(stmt, BreakStmt):
            if self.loop_depth == 0:
                raise JanusError(stmt.file, stmt.line, stmt.column, "'break' can only be used inside a loop")
        elif isinstance(stmt, ContinueStmt):
            if self.loop_depth == 0:
                raise JanusError(stmt.file, stmt.line, stmt.column, "'continue' can only be used inside a loop")
        elif isinstance(stmt, ReturnStmt):
            self._check_return(stmt)
        elif isinstance(stmt, UnsafeBlock):
            self.unsafe_depth += 1
            try:
                self._check_block(stmt.body)
            finally:
                self.unsafe_depth -= 1
        elif isinstance(stmt, ExprStmt):
            if isinstance(stmt.expr, MatchExpr):
                self._check_match(stmt.expr, None, as_stmt=True)
            else:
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
        if isinstance(stmt.value, ListLit) and not stmt.value.elements and not isinstance(expected_type, ListTypeVal):
            raise JanusError(stmt.value.file, stmt.value.line, stmt.value.column, "empty list literal requires a type annotation", f"write 'let {'mut ' if stmt.mutable else ''}{stmt.name}: [i64] = []'")
        val_type = self._check_expr_with_expected(stmt.value, expected_type)
        if val_type == UNIT:
            raise JanusError(stmt.value.file, stmt.value.line, stmt.value.column, "cannot bind a call that returns no value")
        if expected_type is not None:
            if not self._is_assignable(expected_type, val_type):
                raise JanusError(stmt.value.file, stmt.value.line, stmt.value.column, f"type mismatch: expected '{expected_type}', found '{val_type}'")
            final_type = expected_type
        else:
            final_type = val_type
        self.all_declared.add(stmt.name)
        self.scopes[-1][stmt.name] = Symbol(stmt.name, final_type, stmt.mutable, stmt.line, stmt.column)
        if self._capture_stack:
            self._capture_stack[-1][0].add(stmt.name)
        self.stmt_var_types[id(stmt)] = final_type

    def _check_assign(self, stmt: AssignStmt) -> None:
        target = stmt.target
        if isinstance(target, VarRef):
            sym = self._lookup(target.name)
            if sym is None:
                raise JanusError(target.file, target.line, target.column, f"cannot assign to undeclared variable '{target.name}'")
            if not sym.mutable:
                raise JanusError(target.file, target.line, target.column, f"cannot assign to immutable variable '{target.name}'", f"change 'let {target.name}' to 'let mut {target.name}'")
            target_t = sym.typ
        elif isinstance(target, FieldAccess):
            root = _root_var(target)
            if root is None:
                raise JanusError(target.file, target.line, target.column, "cannot mutate field on temporary value")
            sym = self._lookup(root.name)
            if sym is None:
                raise JanusError(root.file, root.line, root.column, f"undeclared variable '{root.name}'")
            if not sym.mutable:
                raise JanusError(target.file, target.line, target.column, f"cannot mutate field through immutable variable '{root.name}'", f"change 'let {root.name}' to 'let mut {root.name}'")
            target_t = self._check_expr(target)
        elif isinstance(target, IndexAccess):
            root = _root_var(target)
            if root is None:
                raise JanusError(target.file, target.line, target.column, "cannot mutate index on temporary list")
            sym = self._lookup(root.name)
            if sym is None:
                raise JanusError(root.file, root.line, root.column, f"undeclared variable '{root.name}'")
            if not sym.mutable:
                raise JanusError(target.file, target.line, target.column, f"cannot mutate list through immutable variable '{root.name}'", f"change 'let {root.name}' to 'let mut {root.name}'")
            target_t = self._check_expr(target)
        else:
            raise JanusError(stmt.file, stmt.line, stmt.column, "invalid assignment target")

        val_t = self._check_expr_with_expected(stmt.value, target_t)
        if not self._is_assignable(target_t, val_t):
            raise JanusError(stmt.value.file, stmt.value.line, stmt.value.column, f"type mismatch in assignment: expected '{target_t}', found '{val_t}'")
        self.stmt_var_types[id(stmt)] = target_t

    def _check_for(self, stmt: ForStmt) -> None:
        if stmt.var_name in self.all_declared:
            raise JanusError(stmt.file, stmt.line, stmt.column, f"loop variable '{stmt.var_name}' is already declared in this function (shadowing is forbidden)")
        if stmt.end_expr is not None:
            start_t = self._check_expr(stmt.start_or_iter)
            end_t = self._check_expr(stmt.end_expr)
            if start_t != I64 or end_t != I64:
                raise JanusError(stmt.file, stmt.line, stmt.column, f"'for' range bounds must be 'i64', found '{start_t}' and '{end_t}'")
            iter_var_t: TypeVal = I64
        else:
            seq_t = self._check_expr(stmt.start_or_iter)
            if not isinstance(seq_t, ListTypeVal):
                raise JanusError(stmt.start_or_iter.file, stmt.start_or_iter.line, stmt.start_or_iter.column, f"cannot iterate over type '{seq_t}'")
            iter_var_t = seq_t.elem

        self.for_iter_types[id(stmt)] = iter_var_t
        self.all_declared.add(stmt.var_name)
        self.scopes.append({stmt.var_name: Symbol(stmt.var_name, iter_var_t, False, stmt.line, stmt.column)})
        if self._capture_stack:
            self._capture_stack[-1][0].add(stmt.var_name)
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
                raise JanusError(stmt.file, stmt.line, stmt.column, f"expected return value of type '{self.current_return_type}'")
            return
        if self.current_return_type == UNIT:
            raise JanusError(stmt.file, stmt.line, stmt.column, "cannot return a value from a function with no return type")
        val_t = self._check_expr_with_expected(stmt.value, self.current_return_type)
        if not self._is_assignable(self.current_return_type, val_t):
            raise JanusError(stmt.value.file, stmt.value.line, stmt.value.column, f"return type mismatch: expected '{self.current_return_type}', found '{val_t}'")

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
        if isinstance(expr, NoneLit):
            raise JanusError(expr.file, expr.line, expr.column, "'none' requires an optional type context (e.g. 'let x: i64? = none')")
        if isinstance(expr, InterpString):
            for part in expr.parts:
                if not isinstance(part, str):
                    pt = self._check_expr(part)
                    if pt not in (I64, I32, U8, F64, F32, CHAR, BOOL, STRING):
                        raise JanusError(part.file, part.line, part.column, f"cannot interpolate type '{pt}' in string")
            return STRING
        if isinstance(expr, VarRef):
            sym = self._lookup(expr.name)
            if sym is None:
                raise JanusError(expr.file, expr.line, expr.column, f"undeclared variable '{expr.name}'")
            # Track captures for enclosing closures.
            if self._capture_stack:
                for local_names, cap_map in reversed(self._capture_stack):
                    if expr.name in local_names:
                        break
                    cap_map[expr.name] = sym.typ
            return sym.typ
        if isinstance(expr, UnaryOp):
            op_t = self._check_expr(expr.operand)
            if expr.op == "-":
                if op_t not in (I64, I32, F64, F32):
                    raise JanusError(expr.file, expr.line, expr.column, f"unary '-' requires 'i64', 'i32', 'f64', or 'f32', found '{op_t}'")
                return op_t
            if expr.op == "not":
                if op_t != BOOL:
                    raise JanusError(expr.file, expr.line, expr.column, f"'not' requires 'bool', found '{op_t}'")
                return BOOL
            raise JanusError(expr.file, expr.line, expr.column, f"unsupported unary operator '{expr.op}'")
        if isinstance(expr, BinaryOp):
            return self._check_binop(expr)
        if isinstance(expr, TryOp):
            op_t = self._check_expr(expr.operand)
            if isinstance(op_t, ResultTypeVal):
                if not isinstance(self.current_return_type, ResultTypeVal) or self.current_return_type.err_type != op_t.err_type:
                    raise JanusError(
                        expr.file,
                        expr.line,
                        expr.column,
                        f"'?' requires enclosing function to return 'Result<_, {op_t.err_type}>', found '{self.current_return_type}'",
                    )
                return op_t.ok_type
            if isinstance(op_t, OptionalTypeVal):
                if not isinstance(self.current_return_type, OptionalTypeVal):
                    raise JanusError(
                        expr.file,
                        expr.line,
                        expr.column,
                        f"'?' on optional requires enclosing function to return 'U?', found '{self.current_return_type}'",
                    )
                return op_t.inner
            raise JanusError(expr.file, expr.line, expr.column, f"'?' can only be applied to 'Result<T, E>' or 'T?', found '{op_t}'")
        if isinstance(expr, Call):
            return self._check_call(expr)
        if isinstance(expr, MethodCall):
            return self._check_method_call(expr)
        if isinstance(expr, FieldAccess):
            # Enum unit variant: EnumName.Variant
            if isinstance(expr.target, VarRef) and expr.target.name in self.enums:
                einfo = self.enums[expr.target.name]
                if expr.field not in einfo.variant_map:
                    raise JanusError(expr.file, expr.line, expr.column, f"enum '{einfo.name}' has no variant '{expr.field}'")
                vinfo = einfo.variant_map[expr.field]
                if vinfo.fields:
                    raise JanusError(expr.file, expr.line, expr.column, f"variant '{einfo.name}.{expr.field}' requires {len(vinfo.fields)} argument(s)")
                self.enum_ctors[id(expr)] = (einfo.name, vinfo.name)
                return EnumTypeVal(einfo.name)
            target_t = self._check_expr(expr.target)
            if not isinstance(target_t, StructTypeVal):
                raise JanusError(expr.file, expr.line, expr.column, f"type '{target_t}' has no fields (cannot access '.{expr.field}')")
            info = self.structs[target_t.name]
            if expr.field not in info.field_map:
                raise JanusError(expr.file, expr.line, expr.column, f"struct '{target_t.name}' has no field '{expr.field}'")
            return info.field_map[expr.field].typ
        if isinstance(expr, IndexAccess):
            target_t = self._check_expr(expr.target)
            idx_t = self._check_expr(expr.index)
            if not isinstance(target_t, ListTypeVal):
                raise JanusError(expr.file, expr.line, expr.column, f"cannot index into type '{target_t}'")
            if idx_t != I64:
                raise JanusError(expr.index.file, expr.index.line, expr.index.column, f"list index must have type 'i64', found '{idx_t}'")
            return target_t.elem
        if isinstance(expr, ListLit):
            if not expr.elements:
                raise JanusError(expr.file, expr.line, expr.column, "empty list literal requires a type annotation")
            first_t = self._check_expr(expr.elements[0])
            if first_t == UNIT or is_weak(first_t):
                raise JanusError(expr.elements[0].file, expr.elements[0].line, expr.elements[0].column, f"type '{first_t}' cannot be stored in a list")
            for el in expr.elements[1:]:
                et = self._check_expr_with_expected(el, first_t)
                if not self._is_assignable(first_t, et):
                    raise JanusError(el.file, el.line, el.column, f"list element type mismatch: expected '{first_t}', found '{et}'")
            return ListTypeVal(first_t)
        if isinstance(expr, StructLit):
            if expr.type_args:
                raise JanusError(
                    expr.file,
                    expr.line,
                    expr.column,
                    f"struct '{expr.name}' does not take type arguments",
                    "remove '<...>' or declare type parameters on the struct",
                )
            if expr.name not in self.structs:
                raise JanusError(expr.file, expr.line, expr.column, f"unknown struct '{expr.name}'")
            info = self.structs[expr.name]
            provided: Set[str] = set()
            for fname, fval in expr.fields:
                if fname not in info.field_map:
                    raise JanusError(expr.file, expr.line, expr.column, f"struct '{expr.name}' has no field '{fname}'")
                if fname in provided:
                    raise JanusError(expr.file, expr.line, expr.column, f"duplicate field '{fname}' in '{expr.name}' literal")
                provided.add(fname)
                expected = info.field_map[fname].typ
                got = self._check_expr_with_expected(fval, expected)
                if not self._is_assignable(expected, got):
                    raise JanusError(fval.file, fval.line, fval.column, f"field '{fname}' of '{expr.name}' expects '{expected}', found '{got}'")
            missing = [f.name for f in info.fields if f.name not in provided]
            if missing:
                raise JanusError(expr.file, expr.line, expr.column, f"missing field(s) in '{expr.name}' literal: {', '.join(missing)}")
            return StructTypeVal(expr.name)
        if isinstance(expr, MatchExpr):
            return self._check_match(expr, None)
        if isinstance(expr, ClosureExpr):
            return self._check_closure(expr, None)
        raise JanusError(expr.file, expr.line, expr.column, "unsupported expression node")

    def _check_match(self, expr: MatchExpr, expected: Optional[TypeVal], as_stmt: bool = False) -> TypeVal:
        subj_t = self._check_expr(expr.subject)
        if not expr.arms:
            raise JanusError(expr.file, expr.line, expr.column, "match expression must have at least one arm")

        has_wildcard = False
        seen_tags: Set[str] = set()
        result_type: Optional[TypeVal] = expected

        for arm in expr.arms:
            saved_declared = set(self.all_declared)
            arm_scope: Dict[str, Symbol] = {}
            if arm.kind == "wildcard":
                has_wildcard = True
            elif arm.kind == "enum":
                if not isinstance(subj_t, EnumTypeVal):
                    raise JanusError(arm.file, arm.line, arm.column, f"enum pattern used on non-enum type '{subj_t}'")
                if arm.enum_name != subj_t.name:
                    raise JanusError(arm.file, arm.line, arm.column, f"expected enum '{subj_t.name}', found '{arm.enum_name}'")
                einfo = self.enums[subj_t.name]
                if arm.variant not in einfo.variant_map:
                    raise JanusError(arm.file, arm.line, arm.column, f"enum '{subj_t.name}' has no variant '{arm.variant}'")
                vinfo = einfo.variant_map[arm.variant]
                if len(arm.bindings) != len(vinfo.fields):
                    raise JanusError(arm.file, arm.line, arm.column, f"variant '{einfo.name}.{vinfo.name}' expects {len(vinfo.fields)} binding(s), found {len(arm.bindings)}")
                seen_tags.add(vinfo.name)
                for bname, btype in zip(arm.bindings, vinfo.fields):
                    if bname != "_":
                        if bname in self.all_declared:
                            raise JanusError(arm.file, arm.line, arm.column, f"match binding '{bname}' shadows an existing variable")
                        self.all_declared.add(bname)
                        arm_scope[bname] = Symbol(bname, btype, False, arm.line, arm.column)
            elif arm.kind in ("some", "none"):
                if not isinstance(subj_t, OptionalTypeVal):
                    raise JanusError(arm.file, arm.line, arm.column, f"optional pattern '{arm.kind}' used on non-optional type '{subj_t}'")
                seen_tags.add(arm.kind)
                if arm.kind == "some":
                    bname = arm.bindings[0]
                    if bname != "_":
                        if bname in self.all_declared:
                            raise JanusError(arm.file, arm.line, arm.column, f"match binding '{bname}' shadows an existing variable")
                        self.all_declared.add(bname)
                        arm_scope[bname] = Symbol(bname, subj_t.inner, False, arm.line, arm.column)
            elif arm.kind in ("ok", "err"):
                if not isinstance(subj_t, ResultTypeVal):
                    raise JanusError(arm.file, arm.line, arm.column, f"result pattern '{arm.kind}' used on non-Result type '{subj_t}'")
                seen_tags.add(arm.kind)
                bname = arm.bindings[0]
                btype = subj_t.ok_type if arm.kind == "ok" else subj_t.err_type
                if bname != "_":
                    if bname in self.all_declared:
                        raise JanusError(arm.file, arm.line, arm.column, f"match binding '{bname}' shadows an existing variable")
                    self.all_declared.add(bname)
                    arm_scope[bname] = Symbol(bname, btype, False, arm.line, arm.column)
            else:
                raise JanusError(arm.file, arm.line, arm.column, f"unsupported match arm kind '{arm.kind}'")

            self.scopes.append(arm_scope)
            added_capture_locals: List[str] = []
            if self._capture_stack:
                for bname in arm_scope:
                    if bname not in self._capture_stack[-1][0]:
                        self._capture_stack[-1][0].add(bname)
                        added_capture_locals.append(bname)
            try:
                if isinstance(arm.body, Block):
                    for st in arm.body.statements:
                        self._check_stmt(st)
                    if not as_stmt and result_type is None:
                        result_type = UNIT
                else:
                    arm_t = self._check_expr_with_expected(arm.body, result_type)
                    if not as_stmt:
                        if result_type is None:
                            result_type = arm_t
                        elif not self._is_assignable(result_type, arm_t):
                            raise JanusError(arm.body.file, arm.body.line, arm.body.column, f"match arm type mismatch: expected '{result_type}', found '{arm_t}'")
            finally:
                if self._capture_stack:
                    for bname in added_capture_locals:
                        self._capture_stack[-1][0].discard(bname)
                self.scopes.pop()
                self.all_declared = saved_declared

        # Exhaustiveness check (V3-OQ-2).
        if not has_wildcard:
            if isinstance(subj_t, EnumTypeVal):
                missing = [v.name for v in self.enums[subj_t.name].variants if v.name not in seen_tags]
                if missing:
                    raise JanusError(expr.file, expr.line, expr.column, f"non-exhaustive match on '{subj_t.name}', missing: {', '.join(missing)}", "add the missing arms or a '_' wildcard arm")
            elif isinstance(subj_t, OptionalTypeVal):
                missing = [k for k in ("some", "none") if k not in seen_tags]
                if missing:
                    raise JanusError(expr.file, expr.line, expr.column, f"non-exhaustive match on '{subj_t}', missing: {', '.join(missing)}")
            elif isinstance(subj_t, ResultTypeVal):
                missing = [k for k in ("ok", "err") if k not in seen_tags]
                if missing:
                    raise JanusError(expr.file, expr.line, expr.column, f"non-exhaustive match on '{subj_t}', missing: {', '.join(missing)}")

        final_t = UNIT if as_stmt else (result_type or UNIT)
        self.expr_types[id(expr)] = final_t
        return final_t

    def _check_closure(self, expr: ClosureExpr, expected: Optional[ClosureTypeVal]) -> ClosureTypeVal:
        param_types = tuple(self._resolve_type(p.type_node) for p in expr.params)
        param_names = [p.name for p in expr.params]
        expected_ret: Optional[TypeVal] = self._resolve_type(expr.return_type) if expr.return_type is not None else (expected.return_type if expected else None)

        saved_ret = self.current_return_type
        saved_loop = self.loop_depth
        saved_unsafe = self.unsafe_depth
        saved_decl = set(self.all_declared)
        local_names: Set[str] = set(param_names)
        cap_map: Dict[str, TypeVal] = {}
        self._capture_stack.append((local_names, cap_map))

        fn_scope = {p.name: Symbol(p.name, pt, False, p.line, p.column) for p, pt in zip(expr.params, param_types)}
        self.scopes.append(fn_scope)
        self.loop_depth = 0
        self.unsafe_depth = 0
        self.current_return_type = expected_ret or UNIT
        try:
            if isinstance(expr.body, Block):
                for st in expr.body.statements:
                    self._check_stmt(st)
                ret_t = self.current_return_type
            else:
                ret_t = self._check_expr_with_expected(expr.body, expected_ret)
                if expected_ret is not None and not self._is_assignable(expected_ret, ret_t):
                    raise JanusError(expr.body.file, expr.body.line, expr.body.column, f"closure return mismatch: expected '{expected_ret}', found '{ret_t}'")
                ret_t = expected_ret or ret_t
        finally:
            self.scopes.pop()
            self._capture_stack.pop()
            self.current_return_type = saved_ret
            self.loop_depth = saved_loop
            self.unsafe_depth = saved_unsafe
            self.all_declared = saved_decl

        ctype = ClosureTypeVal(param_types, ret_t)
        cid = self.closure_counter
        self.closure_counter += 1
        self.closures[id(expr)] = ClosureInfo(
            closure_id=cid,
            typ=ctype,
            captures=list(cap_map.items()),
            param_names=param_names,
            expr_body=None if isinstance(expr.body, Block) else expr.body,
            block_body=expr.body if isinstance(expr.body, Block) else None,
        )
        self.expr_types[id(expr)] = ctype
        return ctype

    def _check_binop(self, expr: BinaryOp) -> TypeVal:
        left_t = self._check_expr(expr.left)
        right_t = self._check_expr(expr.right)
        if expr.op in ("and", "or"):
            if left_t != BOOL or right_t != BOOL:
                raise JanusError(expr.file, expr.line, expr.column, f"operator '{expr.op}' requires two 'bool' operands, found '{left_t}' and '{right_t}'")
            return BOOL
        if expr.op == "+" and left_t == STRING and right_t == STRING:
            return STRING
        if expr.op in ("+", "-", "*", "/") and left_t == right_t and left_t in (F64, F32):
            return left_t
        if expr.op in ("+", "-", "*", "/", "%"):
            if left_t != right_t or left_t not in (I64, I32, U8):
                raise JanusError(expr.file, expr.line, expr.column, f"operator '{expr.op}' requires matching integer operands (or 'f64'/'f32' for +-*/, 'String' for '+'), found '{left_t}' and '{right_t}'")
            return left_t
        if expr.op in ("<", "<=", ">", ">="):
            if left_t != right_t or left_t not in (I64, I32, U8, F64, F32, CHAR):
                raise JanusError(expr.file, expr.line, expr.column, f"operator '{expr.op}' requires matching numeric or 'char' operands, found '{left_t}' and '{right_t}'")
            return BOOL
        if expr.op in ("==", "!="):
            if left_t != right_t or left_t not in (I64, I32, U8, F64, F32, CHAR, BOOL, STRING):
                raise JanusError(expr.file, expr.line, expr.column, f"operator '{expr.op}' requires matching primitive or 'String' operands, found '{left_t}' and '{right_t}'")
            return BOOL
        raise JanusError(expr.file, expr.line, expr.column, f"unsupported binary operator '{expr.op}'")

    def _require_mutable_root(self, expr: Expr, op_name: str, kind_label: str) -> None:
        root = _root_var(expr)
        if root is None:
            raise JanusError(expr.file, expr.line, expr.column, f"cannot call {op_name} on a temporary {kind_label}")
        sym = self._lookup(root.name)
        if sym is None or not sym.mutable:
            raise JanusError(expr.file, expr.line, expr.column, f"cannot call {op_name} on immutable {kind_label} '{root.name}'", f"change 'let {root.name}' to 'let mut {root.name}'")

    def _check_method_call(self, mc: MethodCall) -> TypeVal:
        # Enum payload constructor: EnumName.Variant(args...)
        if isinstance(mc.target, VarRef) and mc.target.name in self.enums:
            einfo = self.enums[mc.target.name]
            if mc.name not in einfo.variant_map:
                raise JanusError(mc.file, mc.line, mc.column, f"enum '{einfo.name}' has no variant '{mc.name}'")
            vinfo = einfo.variant_map[mc.name]
            if len(mc.args) != len(vinfo.fields):
                raise JanusError(mc.file, mc.line, mc.column, f"variant '{einfo.name}.{vinfo.name}' expects {len(vinfo.fields)} argument(s), found {len(mc.args)}")
            for expected, arg in zip(vinfo.fields, mc.args):
                got = self._check_expr_with_expected(arg, expected)
                if not self._is_assignable(expected, got):
                    raise JanusError(arg.file, arg.line, arg.column, f"argument of '{einfo.name}.{vinfo.name}' expects '{expected}', found '{got}'")
            self.enum_ctors[id(mc)] = (einfo.name, vinfo.name)
            self.method_targets[id(mc)] = ("enum", einfo.name)
            return EnumTypeVal(einfo.name)

        target_t = self._check_expr(mc.target)
        if isinstance(target_t, InterfaceTypeVal):
            iface = self.interfaces[target_t.name]
            if mc.name not in iface.method_map:
                raise JanusError(mc.file, mc.line, mc.column, f"interface '{target_t.name}' has no method '{mc.name}'")
            sig = iface.method_map[mc.name]
            if len(mc.args) != len(sig.params):
                raise JanusError(mc.file, mc.line, mc.column, f"method '{mc.name}' expects {len(sig.params)} argument(s), found {len(mc.args)}")
            for (_, expected), arg in zip(sig.params, mc.args):
                got = self._check_expr_with_expected(arg, expected)
                if not self._is_assignable(expected, got):
                    raise JanusError(arg.file, arg.line, arg.column, f"argument of '{mc.name}' expects '{expected}', found '{got}'")
            self.method_targets[id(mc)] = ("interface", target_t.name)
            return sig.return_type

        if isinstance(target_t, (StructTypeVal, EnumTypeVal)):
            key = (target_t.name, mc.name)
            if key not in self.impl_methods:
                raise JanusError(mc.file, mc.line, mc.column, f"type '{target_t.name}' has no method '{mc.name}'")
            sig = self.impl_methods[key]
            if sig.self_mutable:
                self._require_mutable_root(mc.target, mc.name, f"'{target_t.name}'")
            expected_args = sig.params[1:]
            if len(mc.args) != len(expected_args):
                raise JanusError(mc.file, mc.line, mc.column, f"method '{mc.name}' expects {len(expected_args)} argument(s), found {len(mc.args)}")
            for (pname, expected), arg in zip(expected_args, mc.args):
                got = self._check_expr_with_expected(arg, expected)
                if not self._is_assignable(expected, got):
                    raise JanusError(arg.file, arg.line, arg.column, f"argument '{pname}' of '{mc.name}' expects '{expected}', found '{got}'")
            self.method_targets[id(mc)] = ("method", sig.c_name)
            return sig.return_type

        raise JanusError(mc.file, mc.line, mc.column, f"type '{target_t}' has no method '{mc.name}'")

    def _check_call(self, call: Call) -> TypeVal:
        name = call.name
        args = call.args

        # Built-in v0.1/v0.2/v0.3 functions.
        if name == "print":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, f"print expects 1 argument, found {len(args)}")
            arg_t = self._check_expr(args[0])
            if arg_t not in (STRING, I64, I32, U8, F64, F32, CHAR, BOOL):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"print cannot accept type '{arg_t}'")
            return UNIT
        if name == "read_int":
            if args:
                raise JanusError(call.file, call.line, call.column, "read_int expects 0 arguments")
            return I64
        if name == "random":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, "random expects 2 arguments (min, max)")
            a0, a1 = self._check_expr(args[0]), self._check_expr(args[1])
            if a0 != I64 or a1 != I64:
                raise JanusError(call.file, call.line, call.column, "random expects two 'i64' arguments")
            return I64
        if name == "to_f64":
            if len(args) != 1 or self._check_expr(args[0]) not in NUMERIC_TYPES:
                raise JanusError(call.file, call.line, call.column, "to_f64 expects 1 numeric argument")
            return F64
        if name == "to_f32":
            if len(args) != 1 or self._check_expr(args[0]) not in NUMERIC_TYPES:
                raise JanusError(call.file, call.line, call.column, "to_f32 expects 1 numeric argument")
            return F32
        if name == "to_i64":
            if len(args) != 1 or self._check_expr(args[0]) not in NUMERIC_TYPES:
                raise JanusError(call.file, call.line, call.column, "to_i64 expects 1 numeric argument")
            return I64
        if name == "to_i32":
            if len(args) != 1 or self._check_expr(args[0]) not in NUMERIC_TYPES:
                raise JanusError(call.file, call.line, call.column, "to_i32 expects 1 numeric argument")
            return I32
        if name == "to_u8":
            if len(args) != 1 or self._check_expr(args[0]) not in NUMERIC_TYPES:
                raise JanusError(call.file, call.line, call.column, "to_u8 expects 1 numeric argument")
            return U8
        if name == "char_at":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, "char_at expects 2 arguments (s, index)")
            if self._check_expr(args[0]) != STRING or self._check_expr(args[1]) != I64:
                raise JanusError(call.file, call.line, call.column, "char_at expects (String, i64)")
            return CHAR
        if name == "is_digit":
            if len(args) != 1 or self._check_expr(args[0]) != CHAR:
                raise JanusError(call.file, call.line, call.column, "is_digit expects 1 'char' argument")
            return BOOL
        if name == "char_to_i64":
            if len(args) != 1 or self._check_expr(args[0]) != CHAR:
                raise JanusError(call.file, call.line, call.column, "char_to_i64 expects 1 'char' argument")
            return I64
        if name == "len":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, "len expects 1 argument")
            a0 = self._check_expr(args[0])
            if a0 != STRING and not isinstance(a0, (ListTypeVal, MapTypeVal, SetTypeVal)):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"len expects String, [T], Map, or Set, found '{a0}'")
            return I64
        if name == "push":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, "push expects 2 arguments (list, value)")
            arg_t = self._check_expr(args[0])
            if not isinstance(arg_t, ListTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"push expects '[T]', found '{arg_t}'")
            self._require_mutable_root(args[0], "push", "list")
            val_t = self._check_expr_with_expected(args[1], arg_t.elem)
            if not self._is_assignable(arg_t.elem, val_t):
                raise JanusError(args[1].file, args[1].line, args[1].column, f"push expects '{arg_t.elem}', found '{val_t}'")
            return UNIT
        if name == "pop":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, "pop expects 1 argument")
            arg_t = self._check_expr(args[0])
            if not isinstance(arg_t, ListTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"pop expects '[T]', found '{arg_t}'")
            self._require_mutable_root(args[0], "pop", "list")
            return arg_t.elem
        if name == "is_alive":
            if len(args) != 1 or not isinstance(self._check_expr(args[0]), WeakTypeVal):
                raise JanusError(call.file, call.line, call.column, "is_alive expects 1 'weak' reference argument")
            return BOOL
        if name == "weak_get":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, "weak_get expects 1 argument")
            a0 = self._check_expr(args[0])
            if not isinstance(a0, WeakTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, "weak_get expects a 'weak' reference")
            return a0.target
        if name == "weak_upgrade":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, "weak_upgrade expects 1 argument")
            a0 = self._check_expr(args[0])
            if not isinstance(a0, WeakTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, "weak_upgrade expects a 'weak' reference")
            return OptionalTypeVal(a0.target)
        if name == "is_some":
            if len(args) != 1 or not isinstance(self._check_expr(args[0]), OptionalTypeVal):
                raise JanusError(call.file, call.line, call.column, "is_some expects 1 optional 'T?' argument")
            return BOOL
        if name == "unwrap":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, "unwrap expects 1 optional 'T?' argument")
            a0 = self._check_expr(args[0])
            if not isinstance(a0, OptionalTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"unwrap expects optional 'T?', found '{a0}'")
            return a0.inner
        if name == "some":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, "some() expects 1 argument")
            return OptionalTypeVal(self._check_expr(args[0]))
        if name in ("ok", "err"):
            raise JanusError(call.file, call.line, call.column, f"'{name}()' requires a 'Result<T, E>' type context (annotation or return type)")
        if name in ("map_new", "set_new"):
            raise JanusError(call.file, call.line, call.column, f"'{name}()' requires a type annotation (e.g. 'let mut m: Map<String, i64> = map_new()')")
        if name == "map_set":
            if len(args) != 3:
                raise JanusError(call.file, call.line, call.column, "map_set expects 3 arguments (map, key, val)")
            mt = self._check_expr(args[0])
            if not isinstance(mt, MapTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"map_set expects Map<K, V>, found '{mt}'")
            self._require_mutable_root(args[0], "map_set", "map")
            kt = self._check_expr(args[1])
            vt = self._check_expr_with_expected(args[2], mt.val)
            if kt != mt.key or not self._is_assignable(mt.val, vt):
                raise JanusError(call.file, call.line, call.column, f"map_set expected key '{mt.key}' and value '{mt.val}', found '{kt}' and '{vt}'")
            return UNIT
        if name == "map_get":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, "map_get expects 2 arguments (map, key)")
            mt = self._check_expr(args[0])
            if not isinstance(mt, MapTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"map_get expects Map<K, V>, found '{mt}'")
            kt = self._check_expr(args[1])
            if kt != mt.key:
                raise JanusError(args[1].file, args[1].line, args[1].column, f"map_get key mismatch: expected '{mt.key}', found '{kt}'")
            return OptionalTypeVal(mt.val)
        if name == "map_has":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, "map_has expects 2 arguments (map, key)")
            mt = self._check_expr(args[0])
            if not isinstance(mt, MapTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"map_has expects Map<K, V>, found '{mt}'")
            if self._check_expr(args[1]) != mt.key:
                raise JanusError(args[1].file, args[1].line, args[1].column, f"map_has key must be '{mt.key}'")
            return BOOL
        if name == "map_remove":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, "map_remove expects 2 arguments (map, key)")
            mt = self._check_expr(args[0])
            if not isinstance(mt, MapTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"map_remove expects Map<K, V>, found '{mt}'")
            self._require_mutable_root(args[0], "map_remove", "map")
            if self._check_expr(args[1]) != mt.key:
                raise JanusError(args[1].file, args[1].line, args[1].column, f"map_remove key must be '{mt.key}'")
            return UNIT
        if name == "map_keys":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, "map_keys expects 1 argument")
            mt = self._check_expr(args[0])
            if not isinstance(mt, MapTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"map_keys expects Map<K, V>, found '{mt}'")
            return ListTypeVal(mt.key)
        if name == "set_add":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, "set_add expects 2 arguments (set, elem)")
            st = self._check_expr(args[0])
            if not isinstance(st, SetTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"set_add expects Set<T>, found '{st}'")
            self._require_mutable_root(args[0], "set_add", "set")
            if self._check_expr(args[1]) != st.elem:
                raise JanusError(args[1].file, args[1].line, args[1].column, f"set_add element must be '{st.elem}'")
            return UNIT
        if name == "set_has":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, "set_has expects 2 arguments (set, elem)")
            st = self._check_expr(args[0])
            if not isinstance(st, SetTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"set_has expects Set<T>, found '{st}'")
            if self._check_expr(args[1]) != st.elem:
                raise JanusError(args[1].file, args[1].line, args[1].column, f"set_has element must be '{st.elem}'")
            return BOOL
        if name == "set_remove":
            if len(args) != 2:
                raise JanusError(call.file, call.line, call.column, "set_remove expects 2 arguments (set, elem)")
            st = self._check_expr(args[0])
            if not isinstance(st, SetTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"set_remove expects Set<T>, found '{st}'")
            self._require_mutable_root(args[0], "set_remove", "set")
            if self._check_expr(args[1]) != st.elem:
                raise JanusError(args[1].file, args[1].line, args[1].column, f"set_remove element must be '{st.elem}'")
            return UNIT
        if name == "set_items":
            if len(args) != 1:
                raise JanusError(call.file, call.line, call.column, "set_items expects 1 argument")
            st = self._check_expr(args[0])
            if not isinstance(st, SetTypeVal):
                raise JanusError(args[0].file, args[0].line, args[0].column, f"set_items expects Set<T>, found '{st}'")
            return ListTypeVal(st.elem)
        if name in ("term_init", "term_restore", "clear_screen"):
            if args:
                raise JanusError(call.file, call.line, call.column, f"{name} expects 0 arguments")
            return UNIT
        if name == "read_key":
            if args:
                raise JanusError(call.file, call.line, call.column, "read_key expects 0 arguments")
            return STRING
        if name == "sleep_ms":
            if len(args) != 1 or self._check_expr(args[0]) != I64:
                raise JanusError(call.file, call.line, call.column, "sleep_ms expects 1 'i64' argument")
            return UNIT
        if name == "print_at":
            if len(args) != 3:
                raise JanusError(call.file, call.line, call.column, "print_at expects 3 arguments (x, y, text)")
            if self._check_expr(args[0]) != I64 or self._check_expr(args[1]) != I64 or self._check_expr(args[2]) != STRING:
                raise JanusError(call.file, call.line, call.column, "print_at expects (i64, i64, String)")
            return UNIT
        # v0.4 OS I/O, args, time, and math primitives.
        if name == "file_exists":
            if len(args) != 1 or self._check_expr(args[0]) != STRING:
                raise JanusError(call.file, call.line, call.column, "file_exists expects 1 'String' argument")
            return BOOL
        if name == "read_file":
            if len(args) != 1 or self._check_expr(args[0]) != STRING:
                raise JanusError(call.file, call.line, call.column, "read_file expects 1 'String' argument")
            return ResultTypeVal(STRING, STRING)
        if name in ("write_file", "append_file"):
            if len(args) != 2 or self._check_expr(args[0]) != STRING or self._check_expr(args[1]) != STRING:
                raise JanusError(call.file, call.line, call.column, f"{name} expects (String, String)")
            return ResultTypeVal(BOOL, STRING)
        if name == "read_line":
            if args:
                raise JanusError(call.file, call.line, call.column, "read_line expects 0 arguments")
            return ResultTypeVal(STRING, STRING)
        if name == "cli_args":
            if args:
                raise JanusError(call.file, call.line, call.column, "cli_args expects 0 arguments")
            return ListTypeVal(STRING)
        if name in ("now_ms", "monotonic_ms"):
            if args:
                raise JanusError(call.file, call.line, call.column, f"{name} expects 0 arguments")
            return I64
        if name == "abs_i64":
            if len(args) != 1 or self._check_expr(args[0]) != I64:
                raise JanusError(call.file, call.line, call.column, "abs_i64 expects 1 'i64' argument")
            return I64
        if name in ("min_i64", "max_i64"):
            if len(args) != 2 or self._check_expr(args[0]) != I64 or self._check_expr(args[1]) != I64:
                raise JanusError(call.file, call.line, call.column, f"{name} expects (i64, i64)")
            return I64
        if name in ("sqrt", "floor", "ceil"):
            if len(args) != 1 or self._check_expr(args[0]) != F64:
                raise JanusError(call.file, call.line, call.column, f"{name} expects 1 'f64' argument")
            return F64
        if name == "pow":
            if len(args) != 2 or self._check_expr(args[0]) != F64 or self._check_expr(args[1]) != F64:
                raise JanusError(call.file, call.line, call.column, "pow expects (f64, f64)")
            return F64
        # v0.5 game runtime primitives (wrapped safely by stdlib/game.jn).
        if name == "game_open_window":
            if len(args) != 3 or self._check_expr(args[0]) != I32 or self._check_expr(args[1]) != I32 or self._check_expr(args[2]) != STRING:
                raise JanusError(call.file, call.line, call.column, "game_open_window expects (i32, i32, String)")
            return UNIT
        if name == "game_set_fps":
            if len(args) != 1 or self._check_expr(args[0]) != I32:
                raise JanusError(call.file, call.line, call.column, "game_set_fps expects 1 'i32' argument")
            return UNIT
        if name in ("game_should_close", "game_key_down", "game_key_pressed", "game_mouse_pressed"):
            if name == "game_should_close":
                if args:
                    raise JanusError(call.file, call.line, call.column, "game_should_close expects 0 arguments")
            else:
                if len(args) != 1 or self._check_expr(args[0]) != I32:
                    raise JanusError(call.file, call.line, call.column, f"{name} expects 1 'i32' argument")
            return BOOL
        if name in ("game_close_window", "game_begin_draw", "game_end_draw", "game_init_audio", "game_close_audio"):
            if args:
                raise JanusError(call.file, call.line, call.column, f"{name} expects 0 arguments")
            return UNIT
        if name == "game_delta_time":
            if args:
                raise JanusError(call.file, call.line, call.column, "game_delta_time expects 0 arguments")
            return F32
        if name == "game_clear":
            if len(args) != 4 or any(self._check_expr(a) != U8 for a in args):
                raise JanusError(call.file, call.line, call.column, "game_clear expects (u8, u8, u8, u8)")
            return UNIT
        if name == "game_draw_rect":
            if len(args) != 8 or any(self._check_expr(a) != I32 for a in args[:4]) or any(self._check_expr(a) != U8 for a in args[4:]):
                raise JanusError(call.file, call.line, call.column, "game_draw_rect expects (i32, i32, i32, i32, u8, u8, u8, u8)")
            return UNIT
        if name == "game_draw_circle":
            if (
                len(args) != 7
                or self._check_expr(args[0]) != I32
                or self._check_expr(args[1]) != I32
                or self._check_expr(args[2]) != F32
                or any(self._check_expr(a) != U8 for a in args[3:])
            ):
                raise JanusError(call.file, call.line, call.column, "game_draw_circle expects (i32, i32, f32, u8, u8, u8, u8)")
            return UNIT
        if name == "game_draw_text":
            if (
                len(args) != 8
                or self._check_expr(args[0]) != STRING
                or any(self._check_expr(a) != I32 for a in args[1:4])
                or any(self._check_expr(a) != U8 for a in args[4:])
            ):
                raise JanusError(call.file, call.line, call.column, "game_draw_text expects (String, i32, i32, i32, u8, u8, u8, u8)")
            return UNIT
        if name in ("game_load_texture", "game_load_sound"):
            if len(args) != 1 or self._check_expr(args[0]) != STRING:
                raise JanusError(call.file, call.line, call.column, f"{name} expects 1 'String' argument")
            return ResultTypeVal(I32, STRING)
        if name == "game_draw_texture":
            if len(args) != 3 or any(self._check_expr(a) != I32 for a in args):
                raise JanusError(call.file, call.line, call.column, "game_draw_texture expects (i32, i32, i32)")
            return UNIT
        if name in ("game_unload_texture", "game_play_sound", "game_unload_sound"):
            if len(args) != 1 or self._check_expr(args[0]) != I32:
                raise JanusError(call.file, call.line, call.column, f"{name} expects 1 'i32' argument")
            return UNIT
        if name in ("game_mouse_x", "game_mouse_y"):
            if args:
                raise JanusError(call.file, call.line, call.column, f"{name} expects 0 arguments")
            return I32

        # Calling a closure stored in a local variable!
        sym = self._lookup(name)
        if sym is not None and isinstance(sym.typ, ClosureTypeVal):
            if len(args) != len(sym.typ.params):
                raise JanusError(call.file, call.line, call.column, f"closure '{name}' expects {len(sym.typ.params)} argument(s), found {len(args)}")
            for expected, arg in zip(sym.typ.params, args):
                got = self._check_expr_with_expected(arg, expected)
                if not self._is_assignable(expected, got):
                    raise JanusError(arg.file, arg.line, arg.column, f"closure argument expects '{expected}', found '{got}'")
            self.closure_call_types[id(call)] = sym.typ
            return sym.typ.return_type

        if name in self.functions:
            sig = self.functions[name]
            if sig.is_extern and self.unsafe_depth == 0:
                raise JanusError(
                    call.file,
                    call.line,
                    call.column,
                    f"call to extern function '{name}' requires an 'unsafe' block",
                    "wrap the call in 'unsafe { ... }'",
                )
            if len(args) != len(sig.params):
                raise JanusError(call.file, call.line, call.column, f"function '{name}' expects {len(sig.params)} argument(s), found {len(args)}")
            for (pname, expected), arg in zip(sig.params, args):
                got = self._check_expr_with_expected(arg, expected)
                if not self._is_assignable(expected, got):
                    raise JanusError(arg.file, arg.line, arg.column, f"argument '{pname}' of '{name}' expects '{expected}', found '{got}'")
            return sig.return_type

        raise JanusError(call.file, call.line, call.column, f"unknown function '{name}'", "check the function name or define it at top level")
