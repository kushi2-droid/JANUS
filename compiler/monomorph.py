"""Compile-time generic monomorphization pass for JANUS v0.3.

Replaces generic struct/enum/function declarations and their concrete
instantiations (e.g. Box<i64>, swap<String>) with specialized top-level
declarations before type checking and C11 emission.
"""

import copy
from dataclasses import replace
from typing import Dict, List, Optional, Set, Tuple, Union

from compiler.ast_nodes import (
    AssignStmt,
    BinaryOp,
    Block,
    BreakStmt,
    Call,
    ClosureExpr,
    ContinueStmt,
    EnumDecl,
    Expr,
    ExprStmt,
    FieldAccess,
    FieldDecl,
    FnDecl,
    FnType,
    ForStmt,
    GenericCall,
    GenericType,
    IfStmt,
    ImplBlock,
    IndexAccess,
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
    VariantDecl,
    WeakType,
    WhileStmt,
)

from compiler.diagnostics import JanusError

BUILTIN_GENERIC_TYPES = {"Result", "Map", "Set"}


def _mangle_type(t: TypeNode) -> str:
    if isinstance(t, SimpleType):
        return t.name
    if isinstance(t, ListType):
        return f"List_{_mangle_type(t.elem)}"
    if isinstance(t, WeakType):
        return f"Weak_{_mangle_type(t.target)}"
    if isinstance(t, OptionalType):
        return f"Opt_{_mangle_type(t.inner)}"
    if isinstance(t, GenericType):
        args = "_".join(_mangle_type(a) for a in t.args)
        return f"{t.name}__{args}"
    if isinstance(t, FnType):
        ps = "_".join(_mangle_type(p) for p in t.params)
        rt = _mangle_type(t.return_type) if t.return_type else "unit"
        return f"Fn_{ps}_to_{rt}"
    return "T"


def _mangle_name(base: str, args: List[TypeNode]) -> str:
    return f"{base}__{'_'.join(_mangle_type(a) for a in args)}"


def monomorphize(program: Program) -> Program:
    generic_structs: Dict[str, StructDecl] = {}
    concrete_structs: List[StructDecl] = []
    for s in program.structs:
        if s.type_params:
            generic_structs[s.name] = s
        else:
            concrete_structs.append(s)

    generic_enums: Dict[str, EnumDecl] = {}
    concrete_enums: List[EnumDecl] = []
    for e in program.enums:
        if e.type_params:
            generic_enums[e.name] = e
        else:
            concrete_enums.append(e)

    generic_fns: Dict[str, FnDecl] = {}
    concrete_fns: List[FnDecl] = []
    for f in program.functions:
        if f.type_params:
            generic_fns[f.name] = f
        else:
            concrete_fns.append(f)

    if not generic_structs and not generic_enums and not generic_fns:
        return program

    inst_structs: Dict[str, StructDecl] = {}
    inst_enums: Dict[str, EnumDecl] = {}
    inst_fns: Dict[str, FnDecl] = {}
    pending_structs: List[Tuple[str, List[TypeNode]]] = []
    pending_enums: List[Tuple[str, List[TypeNode]]] = []
    pending_fns: List[Tuple[str, List[TypeNode]]] = []
    seen_struct_keys: Set[str] = set()
    seen_enum_keys: Set[str] = set()
    seen_fn_keys: Set[str] = set()

    def subst_type(t: Optional[TypeNode], env: Dict[str, TypeNode]) -> Optional[TypeNode]:
        if t is None:
            return None
        if isinstance(t, SimpleType):
            if t.name in env:
                return env[t.name]
            return t
        if isinstance(t, ListType):
            return replace(t, elem=subst_type(t.elem, env))  # type: ignore[arg-type]
        if isinstance(t, WeakType):
            return replace(t, target=subst_type(t.target, env))  # type: ignore[arg-type]
        if isinstance(t, OptionalType):
            return replace(t, inner=subst_type(t.inner, env))  # type: ignore[arg-type]
        if isinstance(t, FnType):
            return replace(
                t,
                params=[subst_type(p, env) for p in t.params],  # type: ignore[misc]
                return_type=subst_type(t.return_type, env),
            )
        if isinstance(t, GenericType):
            new_args: List[TypeNode] = [subst_type(a, env) for a in t.args]  # type: ignore[misc]
            if t.name in BUILTIN_GENERIC_TYPES:
                return replace(t, args=new_args)
            if t.name in generic_structs:
                mangled = _mangle_name(t.name, new_args)
                if mangled not in seen_struct_keys:
                    seen_struct_keys.add(mangled)
                    pending_structs.append((t.name, new_args))
                return SimpleType(mangled, t.file, t.line, t.column)
            if t.name in generic_enums:
                mangled = _mangle_name(t.name, new_args)
                if mangled not in seen_enum_keys:
                    seen_enum_keys.add(mangled)
                    pending_enums.append((t.name, new_args))
                return SimpleType(mangled, t.file, t.line, t.column)
            return replace(t, args=new_args)
        return t

    def rewrite_expr(e: Expr, env: Dict[str, TypeNode]) -> Expr:
        if isinstance(e, InterpString):
            return replace(e, parts=[p if isinstance(p, str) else rewrite_expr(p, env) for p in e.parts])
        if isinstance(e, UnaryOp):
            return replace(e, operand=rewrite_expr(e.operand, env))
        if isinstance(e, BinaryOp):
            return replace(e, left=rewrite_expr(e.left, env), right=rewrite_expr(e.right, env))
        if isinstance(e, Call):
            return replace(e, args=[rewrite_expr(a, env) for a in e.args])
        if isinstance(e, GenericCall):
            new_targs: List[TypeNode] = [subst_type(ta, env) for ta in e.type_args]  # type: ignore[misc]
            new_args = [rewrite_expr(a, env) for a in e.args]
            if e.name in generic_fns:
                mangled = _mangle_name(e.name, new_targs)
                if mangled not in seen_fn_keys:
                    seen_fn_keys.add(mangled)
                    pending_fns.append((e.name, new_targs))
                return Call(name=mangled, args=new_args, file=e.file, line=e.line, column=e.column)
            return replace(e, type_args=new_targs, args=new_args)
        if isinstance(e, MethodCall):
            return replace(e, target=rewrite_expr(e.target, env), args=[rewrite_expr(a, env) for a in e.args])
        if isinstance(e, TryOp):
            return replace(e, operand=rewrite_expr(e.operand, env))
        if isinstance(e, FieldAccess):
            return replace(e, target=rewrite_expr(e.target, env))
        if isinstance(e, IndexAccess):
            return replace(e, target=rewrite_expr(e.target, env), index=rewrite_expr(e.index, env))
        if isinstance(e, ListLit):
            return replace(e, elements=[rewrite_expr(el, env) for el in e.elements])
        if isinstance(e, StructLit):
            new_fields = [(fn, rewrite_expr(fv, env)) for fn, fv in e.fields]
            if e.type_args:
                new_targs: List[TypeNode] = [subst_type(ta, env) for ta in e.type_args]  # type: ignore[misc]
                if e.name not in generic_structs:
                    raise JanusError(
                        e.file,
                        e.line,
                        e.column,
                        f"struct '{e.name}' does not take type arguments",
                        "remove '<...>' or declare type parameters on the struct",
                    )
                decl = generic_structs[e.name]
                if len(new_targs) != len(decl.type_params):
                    raise JanusError(
                        e.file,
                        e.line,
                        e.column,
                        f"struct '{e.name}' expects {len(decl.type_params)} type argument(s), found {len(new_targs)}",
                    )
                mangled = _mangle_name(e.name, new_targs)
                if mangled not in seen_struct_keys:
                    seen_struct_keys.add(mangled)
                    pending_structs.append((e.name, new_targs))
                return StructLit(name=mangled, fields=new_fields, file=e.file, line=e.line, column=e.column, type_args=[])
            return replace(e, fields=new_fields)
        if isinstance(e, MatchExpr):
            new_arms: List[MatchArm] = []
            for arm in e.arms:
                new_body: Union[Expr, Block] = (
                    rewrite_block(arm.body, env) if isinstance(arm.body, Block) else rewrite_expr(arm.body, env)
                )
                new_arms.append(replace(arm, body=new_body))
            return replace(e, subject=rewrite_expr(e.subject, env), arms=new_arms)
        if isinstance(e, ClosureExpr):
            new_params = [replace(p, type_node=subst_type(p.type_node, env)) for p in e.params]  # type: ignore[arg-type]
            new_body = rewrite_block(e.body, env) if isinstance(e.body, Block) else rewrite_expr(e.body, env)
            return replace(e, params=new_params, return_type=subst_type(e.return_type, env), body=new_body)
        return e

    def rewrite_stmt(s: Stmt, env: Dict[str, TypeNode]) -> Stmt:
        if isinstance(s, LetStmt):
            return replace(s, type_ann=subst_type(s.type_ann, env), value=rewrite_expr(s.value, env))
        if isinstance(s, AssignStmt):
            return replace(s, target=rewrite_expr(s.target, env), value=rewrite_expr(s.value, env))
        if isinstance(s, IfStmt):
            new_branches = [(rewrite_expr(c, env), rewrite_block(b, env)) for c, b in s.branches]
            new_else = rewrite_block(s.else_block, env) if s.else_block is not None else None
            return replace(s, branches=new_branches, else_block=new_else)
        if isinstance(s, WhileStmt):
            return replace(s, condition=rewrite_expr(s.condition, env), body=rewrite_block(s.body, env))
        if isinstance(s, ForStmt):
            return replace(
                s,
                start_or_iter=rewrite_expr(s.start_or_iter, env),
                end_expr=rewrite_expr(s.end_expr, env) if s.end_expr is not None else None,
                body=rewrite_block(s.body, env),
            )
        if isinstance(s, ReturnStmt):
            return replace(s, value=rewrite_expr(s.value, env) if s.value is not None else None)
        if isinstance(s, ExprStmt):
            return replace(s, expr=rewrite_expr(s.expr, env))
        if isinstance(s, UnsafeBlock):
            return replace(s, body=rewrite_block(s.body, env))
        return s

    def rewrite_block(b: Block, env: Dict[str, TypeNode]) -> Block:
        return replace(b, statements=[rewrite_stmt(st, env) for st in b.statements])

    def rewrite_fn(fn: FnDecl, env: Dict[str, TypeNode], new_name: Optional[str] = None) -> FnDecl:
        return replace(
            fn,
            name=new_name or fn.name,
            params=[replace(p, type_node=subst_type(p.type_node, env)) for p in fn.params],  # type: ignore[arg-type]
            return_type=subst_type(fn.return_type, env),
            body=rewrite_block(fn.body, env),
            type_params=[],
        )

    # First rewrite non-generic items to discover all requested instantiations.
    new_structs = [
        replace(s, fields=[replace(f, type_node=subst_type(f.type_node, {})) for f in s.fields])  # type: ignore[arg-type]
        for s in concrete_structs
    ]
    new_enums = [
        replace(
            e,
            variants=[
                replace(v, fields=[subst_type(ft, {}) for ft in v.fields])  # type: ignore[misc]
                for v in e.variants
            ],
        )
        for e in concrete_enums
    ]
    new_fns = [rewrite_fn(f, {}) for f in concrete_fns]
    new_impls = [
        replace(imp, methods=[rewrite_fn(m, {}) for m in imp.methods])
        for imp in program.impls
    ]

    # Fixed-point loop for nested generic instantiations.
    while pending_structs or pending_enums or pending_fns:
        while pending_structs:
            gname, targs = pending_structs.pop(0)
            decl = generic_structs[gname]
            if len(targs) != len(decl.type_params):
                continue
            env = dict(zip(decl.type_params, targs))
            mangled = _mangle_name(gname, targs)
            fields = [
                FieldDecl(f.name, subst_type(f.type_node, env), f.is_weak, f.file, f.line, f.column)  # type: ignore[arg-type]
                for f in decl.fields
            ]
            inst_structs[mangled] = StructDecl(mangled, fields, decl.file, decl.line, decl.column, [])
        while pending_enums:
            gname, targs = pending_enums.pop(0)
            decl = generic_enums[gname]
            if len(targs) != len(decl.type_params):
                continue
            env = dict(zip(decl.type_params, targs))
            mangled = _mangle_name(gname, targs)
            variants = [
                VariantDecl(v.name, [subst_type(ft, env) for ft in v.fields], v.file, v.line, v.column)  # type: ignore[misc]
                for v in decl.variants
            ]
            inst_enums[mangled] = EnumDecl(mangled, variants, decl.file, decl.line, decl.column, [])
        while pending_fns:
            gname, targs = pending_fns.pop(0)
            decl = generic_fns[gname]
            if len(targs) != len(decl.type_params):
                continue
            env = dict(zip(decl.type_params, targs))
            mangled = _mangle_name(gname, targs)
            inst_fns[mangled] = rewrite_fn(copy.deepcopy(decl), env, new_name=mangled)

    return replace(
        program,
        structs=new_structs + list(inst_structs.values()),
        enums=new_enums + list(inst_enums.values()),
        functions=new_fns + list(inst_fns.values()),
        impls=new_impls,
    )
