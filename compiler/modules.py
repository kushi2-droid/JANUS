"""Multi-file import loader and module namespace mangler for JANUS v0.4.

Supports:
  import "strings"              -> stdlib/strings.jn (alias: "strings")
  import "./helpers.jn"         -> relative to importing file (alias: "helpers")
  import "strings" as s         -> explicit alias "s"

Each imported module gets a unique internal symbol prefix (e.g. m_1_),
preventing collisions between modules while merging into a single Program AST
for monomorphize -> TypeChecker -> CEmitter.
"""

from dataclasses import dataclass, replace
from pathlib import Path
import posixpath
from typing import Dict, List, Optional, Set, Tuple, Union

from compiler.ast_nodes import (
    AssignStmt,
    BinaryOp,
    Block,
    Call,
    ClosureExpr,
    EnumDecl,
    Expr,
    ExprStmt,
    ExternFnDecl,
    FieldAccess,
    FieldDecl,
    FnDecl,
    FnType,
    ForStmt,
    GenericCall,
    GenericType,
    IfStmt,
    ImplBlock,
    ImportDecl,
    IndexAccess,
    InterfaceDecl,
    InterpString,
    LetStmt,
    ListLit,
    ListType,
    MatchArm,
    MatchExpr,
    MethodCall,
    OptionalType,
    Param,
    Program,
    ReturnStmt,
    SimpleType,
    Stmt,
    StructDecl,
    StructLit,
    TryOp,
    TypeNode,
    UnaryOp,
    UnsafeBlock,
    VarRef,
    VariantDecl,
    WeakType,
    WhileStmt,
)
from compiler.diagnostics import JanusError
from compiler.lexer import Lexer
from compiler.parser import Parser

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STDLIB_DIR = REPO_ROOT / "stdlib"
BUILTIN_TYPES = {"i64", "i32", "u8", "f64", "f32", "char", "bool", "String", "Result", "Map", "Set"}


@dataclass
class _LoadedModule:
    key: str
    prefix: str
    is_entry: bool
    program: Program
    exports: Set[str]
    import_map: Dict[str, str]  # alias -> target module key


def _default_alias(import_path: str) -> str:
    stem = posixpath.basename(import_path.replace("\\", "/"))
    if stem.endswith(".jn"):
        stem = stem[:-3]
    return stem


def _normalize_vfs_path(raw: str) -> str:
    norm = posixpath.normpath(raw.replace("\\", "/"))
    return norm.lstrip("./") if norm.startswith("./") else norm


def _resolve_import_target(
    imp: ImportDecl,
    from_key: str,
    stdlib_dir: Path,
    vfs: Optional[Dict[str, str]],
) -> Tuple[str, str]:
    """Return (canonical_key, source_text) for an import declaration."""
    raw = imp.path.replace("\\", "/")
    is_relative = raw.startswith("./") or raw.startswith("../") or raw.endswith(".jn")

    if vfs is not None:
        if is_relative:
            base_dir = posixpath.dirname(from_key)
            cand = _normalize_vfs_path(posixpath.join(base_dir, raw))
            if not cand.endswith(".jn"):
                cand += ".jn"
            if cand in vfs:
                return cand, vfs[cand]
        else:
            cand = f"stdlib/{raw}.jn"
            if cand in vfs:
                return cand, vfs[cand]
        raise JanusError(
            imp.file,
            imp.line,
            imp.column,
            f"cannot find imported module '{imp.path}'",
            "check the module name or relative '.jn' path",
        )

    if is_relative:
        from_dir = Path(from_key).parent
        cand_path = (from_dir / raw).resolve()
        if cand_path.suffix != ".jn":
            cand_path = cand_path.with_suffix(".jn")
    else:
        cand_path = (stdlib_dir / f"{raw}.jn").resolve()

    if not cand_path.is_file():
        raise JanusError(
            imp.file,
            imp.line,
            imp.column,
            f"cannot find imported module '{imp.path}' (looked at '{cand_path}')",
            "check the module name or relative '.jn' path",
        )
    try:
        text = cand_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise JanusError(imp.file, imp.line, imp.column, f"could not read module '{imp.path}': {exc}")
    except UnicodeDecodeError:
        raise JanusError(imp.file, imp.line, imp.column, f"module '{imp.path}' is not valid UTF-8")
    return str(cand_path), text


def _collect_exports(prog: Program, is_entry: bool) -> Set[str]:
    names: Set[str] = set()
    for s in prog.structs:
        names.add(s.name)
    for e in prog.enums:
        names.add(e.name)
    for iface in prog.interfaces:
        names.add(iface.name)
    for fn in prog.functions:
        if not (is_entry and fn.name == "main"):
            names.add(fn.name)
    return names


def _rewrite_module(
    mod: _LoadedModule,
    modules_by_key: Dict[str, _LoadedModule],
) -> Program:
    prefix = mod.prefix
    own_names = mod.exports
    import_map = mod.import_map

    def map_sym(name: str, file: str, line: int, col: int, is_type: bool = False) -> str:
        if "." in name:
            alias, sym = name.split(".", 1)
            if alias not in import_map:
                raise JanusError(
                    file,
                    line,
                    col,
                    f"unknown module alias '{alias}'",
                    f'add \'import "{alias}"\' at the top of the file',
                )
            target = modules_by_key[import_map[alias]]
            if sym not in target.exports:
                raise JanusError(
                    file,
                    line,
                    col,
                    f"module '{alias}' has no symbol '{sym}'",
                    "check the spelling of the exported function or type",
                )
            return f"{target.prefix}{sym}"
        if name in own_names:
            return f"{prefix}{name}"
        if is_type and name in BUILTIN_TYPES:
            return name
        return name

    def rw_type(t: Optional[TypeNode], tparams: Set[str]) -> Optional[TypeNode]:
        if t is None:
            return None
        if isinstance(t, SimpleType):
            if t.name in tparams:
                return t
            return replace(t, name=map_sym(t.name, t.file, t.line, t.column, is_type=True))
        if isinstance(t, GenericType):
            new_args: List[TypeNode] = [rw_type(a, tparams) for a in t.args]  # type: ignore[misc]
            new_name = map_sym(t.name, t.file, t.line, t.column, is_type=True)
            return replace(t, name=new_name, args=new_args)
        if isinstance(t, ListType):
            return replace(t, elem=rw_type(t.elem, tparams))  # type: ignore[arg-type]
        if isinstance(t, WeakType):
            return replace(t, target=rw_type(t.target, tparams))  # type: ignore[arg-type]
        if isinstance(t, OptionalType):
            return replace(t, inner=rw_type(t.inner, tparams))  # type: ignore[arg-type]
        if isinstance(t, FnType):
            return replace(
                t,
                params=[rw_type(p, tparams) for p in t.params],  # type: ignore[misc]
                return_type=rw_type(t.return_type, tparams),
            )
        return t

    def rw_expr(e: Expr, locals_set: Set[str], tparams: Set[str]) -> Expr:
        if isinstance(e, InterpString):
            return replace(e, parts=[p if isinstance(p, str) else rw_expr(p, locals_set, tparams) for p in e.parts])
        if isinstance(e, UnaryOp):
            return replace(e, operand=rw_expr(e.operand, locals_set, tparams))
        if isinstance(e, BinaryOp):
            return replace(e, left=rw_expr(e.left, locals_set, tparams), right=rw_expr(e.right, locals_set, tparams))
        if isinstance(e, Call):
            new_args = [rw_expr(a, locals_set, tparams) for a in e.args]
            new_name = e.name if e.name in locals_set else map_sym(e.name, e.file, e.line, e.column)
            return replace(e, name=new_name, args=new_args)
        if isinstance(e, GenericCall):
            new_targs: List[TypeNode] = [rw_type(ta, tparams) for ta in e.type_args]  # type: ignore[misc]
            new_args = [rw_expr(a, locals_set, tparams) for a in e.args]
            new_name = map_sym(e.name, e.file, e.line, e.column)
            return replace(e, name=new_name, type_args=new_targs, args=new_args)
        if isinstance(e, MethodCall):
            # Check module.func(args)
            if isinstance(e.target, VarRef) and e.target.name in import_map and e.target.name not in locals_set:
                full = map_sym(f"{e.target.name}.{e.name}", e.file, e.line, e.column)
                return Call(full, [rw_expr(a, locals_set, tparams) for a in e.args], e.file, e.line, e.column)
            # Check module.Enum.Variant(args)
            if (
                isinstance(e.target, FieldAccess)
                and isinstance(e.target.target, VarRef)
                and e.target.target.name in import_map
                and e.target.target.name not in locals_set
            ):
                full_enum = map_sym(f"{e.target.target.name}.{e.target.field}", e.file, e.line, e.column, is_type=True)
                return MethodCall(
                    VarRef(full_enum, e.target.file, e.target.line, e.target.column),
                    e.name,
                    [rw_expr(a, locals_set, tparams) for a in e.args],
                    e.file,
                    e.line,
                    e.column,
                )
            # Check local Enum.Variant(args)
            if isinstance(e.target, VarRef) and e.target.name not in locals_set and e.target.name in own_names:
                return replace(
                    e,
                    target=VarRef(f"{prefix}{e.target.name}", e.target.file, e.target.line, e.target.column),
                    args=[rw_expr(a, locals_set, tparams) for a in e.args],
                )
            return replace(
                e,
                target=rw_expr(e.target, locals_set, tparams),
                args=[rw_expr(a, locals_set, tparams) for a in e.args],
            )
        if isinstance(e, FieldAccess):
            # Check module.Enum.Variant (unit variant)
            if (
                isinstance(e.target, FieldAccess)
                and isinstance(e.target.target, VarRef)
                and e.target.target.name in import_map
                and e.target.target.name not in locals_set
            ):
                full_enum = map_sym(f"{e.target.target.name}.{e.target.field}", e.file, e.line, e.column, is_type=True)
                return FieldAccess(
                    VarRef(full_enum, e.target.file, e.target.line, e.target.column),
                    e.field,
                    e.file,
                    e.line,
                    e.column,
                )
            # Check local Enum.Variant
            if isinstance(e.target, VarRef) and e.target.name not in locals_set and e.target.name in own_names:
                return replace(e, target=VarRef(f"{prefix}{e.target.name}", e.target.file, e.target.line, e.target.column))
            return replace(e, target=rw_expr(e.target, locals_set, tparams))
        if isinstance(e, IndexAccess):
            return replace(e, target=rw_expr(e.target, locals_set, tparams), index=rw_expr(e.index, locals_set, tparams))
        if isinstance(e, TryOp):
            return replace(e, operand=rw_expr(e.operand, locals_set, tparams))
        if isinstance(e, ListLit):
            return replace(e, elements=[rw_expr(el, locals_set, tparams) for el in e.elements])
        if isinstance(e, StructLit):
            new_targs: List[TypeNode] = [rw_type(ta, tparams) for ta in e.type_args]  # type: ignore[misc]
            new_name = map_sym(e.name, e.file, e.line, e.column, is_type=True)
            return replace(
                e,
                name=new_name,
                fields=[(fn, rw_expr(fv, locals_set, tparams)) for fn, fv in e.fields],
                type_args=new_targs,
            )
        if isinstance(e, MatchExpr):
            subj = rw_expr(e.subject, locals_set, tparams)
            arms: List[MatchArm] = []
            for arm in e.arms:
                new_enum = arm.enum_name
                if arm.kind == "enum" and arm.enum_name is not None:
                    new_enum = map_sym(arm.enum_name, arm.file, arm.line, arm.column, is_type=True)
                arm_locals = set(locals_set) | {b for b in arm.bindings if b != "_"}
                new_body: Union[Expr, Block] = (
                    rw_block(arm.body, arm_locals, tparams)
                    if isinstance(arm.body, Block)
                    else rw_expr(arm.body, arm_locals, tparams)
                )
                arms.append(replace(arm, enum_name=new_enum, body=new_body))
            return replace(e, subject=subj, arms=arms)
        if isinstance(e, ClosureExpr):
            cl_locals = set(locals_set)
            new_params: List[Param] = []
            for p in e.params:
                cl_locals.add(p.name)
                new_params.append(replace(p, type_node=rw_type(p.type_node, tparams)))  # type: ignore[arg-type]
            new_ret = rw_type(e.return_type, tparams)
            new_body = (
                rw_block(e.body, cl_locals, tparams)
                if isinstance(e.body, Block)
                else rw_expr(e.body, cl_locals, tparams)
            )
            return replace(e, params=new_params, return_type=new_ret, body=new_body)
        return e

    def rw_stmt(s: Stmt, locals_set: Set[str], tparams: Set[str]) -> Stmt:
        if isinstance(s, LetStmt):
            val = rw_expr(s.value, locals_set, tparams)
            ta = rw_type(s.type_ann, tparams)
            locals_set.add(s.name)
            return replace(s, type_ann=ta, value=val)
        if isinstance(s, AssignStmt):
            return replace(s, target=rw_expr(s.target, locals_set, tparams), value=rw_expr(s.value, locals_set, tparams))
        if isinstance(s, IfStmt):
            branches = [(rw_expr(c, locals_set, tparams), rw_block(b, set(locals_set), tparams)) for c, b in s.branches]
            else_b = rw_block(s.else_block, set(locals_set), tparams) if s.else_block is not None else None
            return replace(s, branches=branches, else_block=else_b)
        if isinstance(s, WhileStmt):
            return replace(s, condition=rw_expr(s.condition, locals_set, tparams), body=rw_block(s.body, set(locals_set), tparams))
        if isinstance(s, ForStmt):
            start_or_iter = rw_expr(s.start_or_iter, locals_set, tparams)
            end_expr = rw_expr(s.end_expr, locals_set, tparams) if s.end_expr is not None else None
            body_locals = set(locals_set) | {s.var_name}
            return replace(s, start_or_iter=start_or_iter, end_expr=end_expr, body=rw_block(s.body, body_locals, tparams))
        if isinstance(s, ReturnStmt):
            return replace(s, value=rw_expr(s.value, locals_set, tparams) if s.value is not None else None)
        if isinstance(s, ExprStmt):
            return replace(s, expr=rw_expr(s.expr, locals_set, tparams))
        if isinstance(s, UnsafeBlock):
            return replace(s, body=rw_block(s.body, set(locals_set), tparams))
        return s

    def rw_block(b: Block, locals_set: Set[str], tparams: Set[str]) -> Block:
        return replace(b, statements=[rw_stmt(st, locals_set, tparams) for st in b.statements])

    def rw_fn(fn: FnDecl, rename: bool) -> FnDecl:
        tparams = set(fn.type_params)
        locals_set: Set[str] = {"self"} if fn.has_self else set()
        new_params: List[Param] = []
        for p in fn.params:
            locals_set.add(p.name)
            new_params.append(replace(p, type_node=rw_type(p.type_node, tparams)))  # type: ignore[arg-type]
        new_name = f"{prefix}{fn.name}" if (rename and fn.name in own_names) else fn.name
        return replace(
            fn,
            name=new_name,
            params=new_params,
            return_type=rw_type(fn.return_type, tparams),
            body=rw_block(fn.body, locals_set, tparams),
        )

    prog = mod.program
    new_structs = [
        replace(
            s,
            name=f"{prefix}{s.name}" if s.name in own_names else s.name,
            fields=[
                FieldDecl(f.name, rw_type(f.type_node, set(s.type_params)), f.is_weak, f.file, f.line, f.column)  # type: ignore[arg-type]
                for f in s.fields
            ],
        )
        for s in prog.structs
    ]
    new_enums = [
        replace(
            e,
            name=f"{prefix}{e.name}" if e.name in own_names else e.name,
            variants=[
                VariantDecl(v.name, [rw_type(ft, set(e.type_params)) for ft in v.fields], v.file, v.line, v.column)  # type: ignore[misc]
                for v in e.variants
            ],
        )
        for e in prog.enums
    ]
    new_ifaces = [
        replace(
            iface,
            name=f"{prefix}{iface.name}" if iface.name in own_names else iface.name,
            methods=[
                replace(
                    m,
                    params=[replace(p, type_node=rw_type(p.type_node, set())) for p in m.params],  # type: ignore[arg-type]
                    return_type=rw_type(m.return_type, set()),
                )
                for m in iface.methods
            ],
        )
        for iface in prog.interfaces
    ]
    new_impls = [
        replace(
            imp,
            interface_name=map_sym(imp.interface_name, imp.file, imp.line, imp.column, is_type=True)
            if imp.interface_name
            else None,
            target_name=map_sym(imp.target_name, imp.file, imp.line, imp.column, is_type=True),
            methods=[rw_fn(m, rename=False) for m in imp.methods],
        )
        for imp in prog.impls
    ]
    new_fns = [rw_fn(f, rename=True) for f in prog.functions]

    return Program(
        structs=new_structs,
        functions=new_fns,
        enums=new_enums,
        interfaces=new_ifaces,
        impls=new_impls,
        imports=[],
        file=prog.file,
        line=prog.line,
        column=prog.column,
    )


def load_program(
    entry_path: str,
    entry_source: Optional[str] = None,
    stdlib_dir: Optional[Path] = None,
    vfs: Optional[Dict[str, str]] = None,
) -> Program:
    """Parse entry file and recursively load/merge all imported modules."""
    stdlib = stdlib_dir or DEFAULT_STDLIB_DIR
    if entry_source is None:
        p = Path(entry_path).resolve()
        entry_source = p.read_text(encoding="utf-8")
        entry_key = str(p)
    else:
        entry_key = _normalize_vfs_path(entry_path) if vfs is not None else str(Path(entry_path).resolve())

    modules_by_key: Dict[str, _LoadedModule] = {}
    order: List[_LoadedModule] = []
    stack: List[str] = []
    counter = 0

    def visit(key: str, source: str, file_label: str, is_entry: bool) -> _LoadedModule:
        nonlocal counter
        if key in modules_by_key:
            return modules_by_key[key]
        if key in stack:
            cycle = " -> ".join(stack[stack.index(key) :] + [key])
            raise JanusError(file_label, 1, 1, f"circular import detected: {cycle}", "break the import cycle")

        stack.append(key)
        try:
            tokens = Lexer(source, file_label).tokenize()
            prog = Parser(tokens).parse()
            import_map: Dict[str, str] = {}
            for imp in prog.imports:
                alias = imp.alias or _default_alias(imp.path)
                if alias in import_map:
                    raise JanusError(
                        imp.file,
                        imp.line,
                        imp.column,
                        f"duplicate import alias '{alias}'",
                        "give one of the imports a different alias with 'as <name>'",
                    )
                dep_key, dep_src = _resolve_import_target(imp, key, stdlib, vfs)
                if dep_key in stack:
                    cycle = " -> ".join(stack[stack.index(dep_key) :] + [dep_key])
                    raise JanusError(imp.file, imp.line, imp.column, f"circular import detected: {cycle}", "break the import cycle")
                visit(dep_key, dep_src, dep_key, is_entry=False)
                import_map[alias] = dep_key

            if is_entry:
                prefix = ""
            else:
                counter += 1
                prefix = f"m_{counter}_"

            mod = _LoadedModule(
                key=key,
                prefix=prefix,
                is_entry=is_entry,
                program=prog,
                exports=_collect_exports(prog, is_entry=is_entry),
                import_map=import_map,
            )
            modules_by_key[key] = mod
            order.append(mod)
            return mod
        finally:
            stack.pop()

    visit(entry_key, entry_source, entry_path, is_entry=True)

    # Fast path: single file with no imports.
    if len(order) == 1 and not order[0].program.imports:
        return order[0].program

    all_structs: List[StructDecl] = []
    all_enums: List[EnumDecl] = []
    all_ifaces: List[InterfaceDecl] = []
    all_impls: List[ImplBlock] = []
    all_fns: List[FnDecl] = []
    all_externs: List[ExternFnDecl] = []
    seen_extern_names: Set[str] = set()

    for mod in order:
        rewritten = _rewrite_module(mod, modules_by_key)
        all_structs.extend(rewritten.structs)
        all_enums.extend(rewritten.enums)
        all_ifaces.extend(rewritten.interfaces)
        all_impls.extend(rewritten.impls)
        all_fns.extend(rewritten.functions)
        for ext in mod.program.extern_fns:
            if ext.name not in seen_extern_names:
                seen_extern_names.add(ext.name)
                all_externs.append(ext)

    entry = order[-1].program
    return Program(
        structs=all_structs,
        functions=all_fns,
        enums=all_enums,
        interfaces=all_ifaces,
        impls=all_impls,
        imports=[],
        extern_fns=all_externs,
        file=entry.file,
        line=entry.line,
        column=entry.column,
    )
