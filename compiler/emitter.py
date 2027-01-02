"""C11 code emitter for JANUS v0.3 with full ARC lowering.

Supports:
- v0.1/v0.2: i64, f64, char, bool, String, [T], struct, weak T, functions,
  interpolation, for/while/if, break/continue, short-circuit and/or/not
- v0.3: ARC-managed recursive enum + match, T? optional, Result<T, E>,
  postfix '?' propagation, Map<K, V>, Set<T>, impl methods, dynamic-dispatch
  interfaces, monomorphized generics, and ARC-captured closures.
"""

from typing import Dict, List, Optional, Tuple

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
    StructDecl,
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
    ClosureInfo,
    ClosureTypeVal,
    EnumTypeVal,
    FnSig,
    InterfaceTypeVal,
    ListTypeVal,
    MapTypeVal,
    OptionalTypeVal,
    ResultTypeVal,
    SetTypeVal,
    StructTypeVal,
    TypeVal,
    WeakTypeVal,
    is_arc_strong,
    is_weak,
    is_wrapper,
)

INT64_MIN = -(1 << 63)

BINOP_HELPERS = {
    "+": "jn_i64_add",
    "-": "jn_i64_sub",
    "*": "jn_i64_mul",
    "/": "jn_i64_div",
    "%": "jn_i64_mod",
}

HASH_FNS = {
    I64: ("jn_hash_i64", "jn_eq_i64"),
    BOOL: ("jn_hash_bool", "jn_eq_bool"),
    CHAR: ("jn_hash_char", "jn_eq_char"),
    STRING: ("jn_hash_string", "jn_eq_string"),
}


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
        elif ch == "?":
            out.append("\\?")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _c_int_literal(value: int) -> str:
    if value == INT64_MIN:
        return "INT64_MIN"
    return f"INT64_C({value})"


class CEmitter:
    """Emits portable, warning-free C11 code for a type-checked v0.3 Program."""

    def __init__(self, check_result: CheckResult) -> None:
        self.check = check_result
        self.lines: List[str] = []
        self.type_lines: List[str] = []
        self.closure_lines: List[str] = []
        self.tmp_counter = 0

        # Wrapper type registries (insertion-ordered = topologically safe).
        self.opt_names: Dict[OptionalTypeVal, str] = {}
        self.res_names: Dict[ResultTypeVal, str] = {}
        self.fn_names: Dict[ClosureTypeVal, str] = {}
        self.iface_emitted: set = set()
        self.vtable_lines: List[str] = []

        # Scope cleanup stack: list of (c_name, TypeVal).
        self.scope_stack: List[List[Tuple[str, TypeVal]]] = []
        self.loop_scope_bases: List[int] = []
        self.current_fn_return: TypeVal = UNIT

    def _fresh_tmp(self) -> str:
        name = f"jn_tmp_{self.tmp_counter}"
        self.tmp_counter += 1
        return name

    def _user_name(self, name: str) -> str:
        return f"jn_u_{name}"

    def _user_fn_name(self, name: str) -> str:
        return f"jn_uf_{name}"

    def _user_type_name(self, name: str) -> str:
        return f"jn_ut_{name}"

    def _emit_line(self, indent: int, text: str) -> None:
        self.lines.append(("    " * indent) + text)

    def _c_type(self, typ: TypeVal) -> str:
        if typ == I64:
            return "int64_t"
        if typ == I32:
            return "int32_t"
        if typ == U8:
            return "uint8_t"
        if typ == F64:
            return "double"
        if typ == F32:
            return "float"
        if typ == CHAR:
            return "uint32_t"
        if typ == BOOL:
            return "bool"
        if typ == STRING:
            return "JnString *"
        if isinstance(typ, ListTypeVal):
            return "JnList *"
        if isinstance(typ, (MapTypeVal, SetTypeVal)):
            return "JnMap *"
        if isinstance(typ, StructTypeVal):
            return f"struct {self._user_type_name(typ.name)} *"
        if isinstance(typ, EnumTypeVal):
            return f"struct {self._user_type_name(typ.name)} *"
        if isinstance(typ, WeakTypeVal):
            return f"struct {self._user_type_name(typ.target.name)} *"
        if isinstance(typ, OptionalTypeVal):
            return self._ensure_opt(typ)
        if isinstance(typ, ResultTypeVal):
            return self._ensure_res(typ)
        if isinstance(typ, InterfaceTypeVal):
            return self._ensure_iface(typ)
        if isinstance(typ, ClosureTypeVal):
            return self._ensure_fn_type(typ)
        if typ == UNIT:
            return "void"
        raise ValueError(f"unsupported C type mapping for '{typ}'")

    def _wrapper_name(self, typ: TypeVal) -> str:
        if isinstance(typ, OptionalTypeVal):
            return self._ensure_opt(typ)
        if isinstance(typ, ResultTypeVal):
            return self._ensure_res(typ)
        if isinstance(typ, InterfaceTypeVal):
            return self._ensure_iface(typ)
        if isinstance(typ, ClosureTypeVal):
            return self._ensure_fn_type(typ)
        raise ValueError(f"not a wrapper type: {typ}")

    def _elem_callbacks(self, typ: TypeVal) -> Tuple[str, str]:
        if is_arc_strong(typ):
            return ("jn_elem_arc_retain", "jn_elem_arc_release")
        if is_wrapper(typ):
            w = self._wrapper_name(typ)
            return (f"{w}_elem_retain", f"{w}_elem_release")
        return ("NULL", "NULL")

    def _retain_stmt(self, c_var: str, typ: TypeVal) -> str:
        if is_arc_strong(typ):
            return f"jn_arc_retain((JnHeader *){c_var});"
        if is_weak(typ):
            return f"jn_arc_weak_retain((JnHeader *){c_var});"
        if is_wrapper(typ):
            return f"{self._wrapper_name(typ)}_retain(&{c_var});"
        return ""

    def _release_stmt(self, c_var: str, typ: TypeVal) -> str:
        if is_arc_strong(typ):
            return f"jn_arc_release((JnHeader *){c_var});"
        if is_weak(typ):
            return f"jn_arc_weak_release((JnHeader *){c_var});"
        if is_wrapper(typ):
            return f"{self._wrapper_name(typ)}_release(&{c_var});"
        return ""

    def _needs_cleanup(self, typ: TypeVal) -> bool:
        return is_arc_strong(typ) or is_weak(typ) or is_wrapper(typ)

    def _emit_release_var(self, c_name: str, typ: TypeVal, indent: int) -> None:
        stmt = self._release_stmt(c_name, typ)
        if stmt:
            self._emit_line(indent, stmt)

    def _emit_scope_cleanup(self, from_depth: int, indent: int) -> None:
        for frame in reversed(self.scope_stack[from_depth:]):
            for c_name, typ in reversed(frame):
                self._emit_release_var(c_name, typ, indent)

    def _track_local(self, c_name: str, typ: TypeVal) -> None:
        if self._needs_cleanup(typ):
            self.scope_stack[-1].append((c_name, typ))

    def _push_temp_scope(self) -> None:
        self.scope_stack.append([])

    def _track_temp(self, c_name: str, typ: TypeVal) -> None:
        if self._needs_cleanup(typ):
            self.scope_stack[-1].append((c_name, typ))

    def _pop_temp_scope(self, indent: int, release: bool = True) -> None:
        frame = self.scope_stack.pop()
        if release:
            for c_name, typ in reversed(frame):
                self._emit_release_var(c_name, typ, indent)

    def _ensure_type_registered(self, typ: TypeVal) -> None:
        if isinstance(typ, ListTypeVal):
            self._ensure_type_registered(typ.elem)
        elif isinstance(typ, MapTypeVal):
            self._ensure_type_registered(typ.key)
            self._ensure_type_registered(typ.val)
        elif isinstance(typ, SetTypeVal):
            self._ensure_type_registered(typ.elem)
        elif isinstance(typ, OptionalTypeVal):
            self._ensure_opt(typ)
        elif isinstance(typ, ResultTypeVal):
            self._ensure_res(typ)
        elif isinstance(typ, InterfaceTypeVal):
            self._ensure_iface(typ)
        elif isinstance(typ, ClosureTypeVal):
            self._ensure_fn_type(typ)

    def _emit_wrapper_helpers(self, wname: str, retain_body: List[str], release_body: List[str]) -> None:
        self.type_lines.append(f"static inline void {wname}_retain({wname} *jn_w) {{")
        self.type_lines.append("    (void)jn_w;")
        self.type_lines.extend(retain_body)
        self.type_lines.append("}")
        self.type_lines.append(f"static inline void {wname}_release({wname} *jn_w) {{")
        self.type_lines.append("    (void)jn_w;")
        self.type_lines.extend(release_body)
        self.type_lines.append("}")
        self.type_lines.append(f"static inline void {wname}_elem_retain(void *jn_slot) {{")
        self.type_lines.append(f"    {wname}_retain(({wname} *)jn_slot);")
        self.type_lines.append("}")
        self.type_lines.append(f"static inline void {wname}_elem_release(void *jn_slot) {{")
        self.type_lines.append(f"    {wname}_release(({wname} *)jn_slot);")
        self.type_lines.append("}")
        self.type_lines.append("")

    def _ensure_opt(self, typ: OptionalTypeVal) -> str:
        if typ in self.opt_names:
            return self.opt_names[typ]
        inner_c = self._c_type(typ.inner)
        wname = f"jn_opt_{len(self.opt_names)}"
        self.opt_names[typ] = wname
        self.type_lines.append(f"typedef struct {wname} {{")
        self.type_lines.append("    bool has_value;")
        self.type_lines.append(f"    {inner_c} value;")
        self.type_lines.append(f"}} {wname};")
        ret_b = [f"    if (jn_w->has_value) {{ {self._retain_stmt('jn_w->value', typ.inner)} }}"] if self._needs_cleanup(typ.inner) else []
        rel_b = [f"    if (jn_w->has_value) {{ {self._release_stmt('jn_w->value', typ.inner)} }}"] if self._needs_cleanup(typ.inner) else []
        self._emit_wrapper_helpers(wname, ret_b, rel_b)
        return wname

    def _ensure_res(self, typ: ResultTypeVal) -> str:
        if typ in self.res_names:
            return self.res_names[typ]
        ok_c = self._c_type(typ.ok_type)
        err_c = self._c_type(typ.err_type)
        wname = f"jn_res_{len(self.res_names)}"
        self.res_names[typ] = wname
        self.type_lines.append(f"typedef struct {wname} {{")
        self.type_lines.append("    bool is_ok;")
        self.type_lines.append(f"    {ok_c} ok_val;")
        self.type_lines.append(f"    {err_c} err_val;")
        self.type_lines.append(f"}} {wname};")
        ret_b: List[str] = []
        rel_b: List[str] = []
        if self._needs_cleanup(typ.ok_type):
            ret_b.append(f"    if (jn_w->is_ok) {{ {self._retain_stmt('jn_w->ok_val', typ.ok_type)} }}")
            rel_b.append(f"    if (jn_w->is_ok) {{ {self._release_stmt('jn_w->ok_val', typ.ok_type)} }}")
        if self._needs_cleanup(typ.err_type):
            ret_b.append(f"    if (!jn_w->is_ok) {{ {self._retain_stmt('jn_w->err_val', typ.err_type)} }}")
            rel_b.append(f"    if (!jn_w->is_ok) {{ {self._release_stmt('jn_w->err_val', typ.err_type)} }}")
        self._emit_wrapper_helpers(wname, ret_b, rel_b)
        return wname

    def _ensure_iface(self, typ: InterfaceTypeVal) -> str:
        wname = f"jn_iface_{typ.name}"
        if typ.name in self.iface_emitted:
            return wname
        self.iface_emitted.add(typ.name)
        info = self.check.interfaces[typ.name]
        vt_name = f"jn_vt_{typ.name}"
        self.type_lines.append(f"typedef struct {vt_name} {{")
        for m in info.methods:
            ret_c = self._c_type(m.return_type)
            params_c = ["JnHeader *"] + [self._c_type(pt) for _, pt in m.params]
            self.type_lines.append(f"    {ret_c} (*jn_{m.name})({', '.join(params_c)});")
        self.type_lines.append(f"}} {vt_name};")
        self.type_lines.append(f"typedef struct {wname} {{")
        self.type_lines.append("    JnHeader *obj;")
        self.type_lines.append(f"    const {vt_name} *vt;")
        self.type_lines.append(f"}} {wname};")
        self._emit_wrapper_helpers(
            wname,
            ["    jn_arc_retain(jn_w->obj);"],
            ["    jn_arc_release(jn_w->obj);"],
        )
        return wname

    def _ensure_fn_type(self, typ: ClosureTypeVal) -> str:
        if typ in self.fn_names:
            return self.fn_names[typ]
        ret_c = self._c_type(typ.return_type)
        params_c = ["JnHeader *"] + [self._c_type(p) for p in typ.params]
        wname = f"jn_fn_{len(self.fn_names)}"
        self.fn_names[typ] = wname
        self.type_lines.append(f"typedef struct {wname} {{")
        self.type_lines.append("    JnHeader *env;")
        self.type_lines.append(f"    {ret_c} (*call)({', '.join(params_c)});")
        self.type_lines.append(f"}} {wname};")
        self._emit_wrapper_helpers(
            wname,
            ["    if (jn_w->env != NULL) { jn_arc_retain(jn_w->env); }"],
            ["    if (jn_w->env != NULL) { jn_arc_release(jn_w->env); }"],
        )
        return wname

    def _emit_struct_and_enum_defs(self, structs: List[StructDecl], enums: List[EnumDecl]) -> None:
        # Forward declarations first so cyclic structs/enums compile cleanly.
        for s in structs:
            ut = self._user_type_name(s.name)
            self.type_lines.append(f"typedef struct {ut} {ut};")
        for e in enums:
            ut = self._user_type_name(e.name)
            self.type_lines.append(f"typedef struct {ut} {ut};")
        if structs or enums:
            self.type_lines.append("")

        # Register wrapper types referenced by fields/variants before emitting bodies.
        for s in structs:
            for f in self.check.structs[s.name].fields:
                self._ensure_type_registered(f.typ)
        for e in enums:
            for v in self.check.enums[e.name].variants:
                for ft in v.fields:
                    self._ensure_type_registered(ft)

        for s in structs:
            info = self.check.structs[s.name]
            ut = self._user_type_name(s.name)
            self.type_lines.append(f"struct {ut} {{")
            self.type_lines.append("    JnHeader header;")
            for f in info.fields:
                self.type_lines.append(f"    {self._c_type(f.typ)} {self._user_name(f.name)};")
            self.type_lines.append("};")
            self.type_lines.append("")
            self.type_lines.append(f"static void {ut}_drop(void *jn_raw) {{")
            self.type_lines.append(f"    struct {ut} *jn_self = (struct {ut} *)jn_raw;")
            self.type_lines.append("    (void)jn_self;")
            for f in info.fields:
                rel = self._release_stmt(f"jn_self->{self._user_name(f.name)}", f.typ)
                if rel:
                    self.type_lines.append(f"    {rel}")
            self.type_lines.append("}")
            self.type_lines.append("")

        for e in enums:
            einfo = self.check.enums[e.name]
            ut = self._user_type_name(e.name)
            self.type_lines.append(f"struct {ut} {{")
            self.type_lines.append("    JnHeader header;")
            self.type_lines.append("    int32_t tag;")
            has_payload = any(v.fields for v in einfo.variants)
            if has_payload:
                self.type_lines.append("    union {")
                for v in einfo.variants:
                    if not v.fields:
                        continue
                    fields_c = " ".join(f"{self._c_type(ft)} f{i};" for i, ft in enumerate(v.fields))
                    self.type_lines.append(f"        struct {{ {fields_c} }} v_{v.name};")
                self.type_lines.append("    } data;")
            self.type_lines.append("};")
            self.type_lines.append("")
            self.type_lines.append(f"static void {ut}_drop(void *jn_raw) {{")
            self.type_lines.append(f"    struct {ut} *jn_self = (struct {ut} *)jn_raw;")
            self.type_lines.append("    (void)jn_self;")
            if has_payload:
                self.type_lines.append("    switch (jn_self->tag) {")
                for v in einfo.variants:
                    rels = [self._release_stmt(f"jn_self->data.v_{v.name}.f{i}", ft) for i, ft in enumerate(v.fields)]
                    rels = [r for r in rels if r]
                    if rels:
                        self.type_lines.append(f"        case {v.tag}:")
                        for r in rels:
                            self.type_lines.append(f"            {r}")
                        self.type_lines.append("            break;")
                self.type_lines.append("        default: break;")
                self.type_lines.append("    }")
            self.type_lines.append("}")
            self.type_lines.append("")

    def _emit_iface_vtables(self) -> None:
        for (iname, tname), mmap in self.check.iface_impls.items():
            iface = self.check.interfaces[iname]
            vt_name = f"jn_vt_{iname}"
            target_c = f"struct {self._user_type_name(tname)} *"
            entries = []
            for m in iface.methods:
                sig = mmap[m.name]
                wrap_name = f"jn_wrap_{iname}_{tname}_{m.name}"
                ret_c = self._c_type(m.return_type)
                extra_params = [f"{self._c_type(pt)} jn_a{i}" for i, (_, pt) in enumerate(m.params)]
                param_sig = ", ".join(["JnHeader *jn_obj"] + extra_params)
                call_args = ", ".join([f"({target_c})jn_obj"] + [f"jn_a{i}" for i in range(len(m.params))])
                self.vtable_lines.append(f"static {ret_c} {wrap_name}({param_sig}) {{")
                if m.return_type == UNIT:
                    self.vtable_lines.append(f"    {sig.c_name}({call_args});")
                else:
                    self.vtable_lines.append(f"    return {sig.c_name}({call_args});")
                self.vtable_lines.append("}")
                entries.append(wrap_name)
            self.vtable_lines.append(f"static const {vt_name} jn_vt_{iname}_{tname} = {{ {', '.join(entries)} }};")
            self.vtable_lines.append("")

    def _fn_signature_c(self, sig: FnSig) -> str:
        ret = self._c_type(sig.return_type)
        c_name = sig.c_name or self._user_fn_name(sig.name)
        qual = "static" if (sig.name == "main" and not sig.c_name) else "static inline"
        if not sig.params:
            return f"{qual} {ret} {c_name}(void)"
        params_c = ", ".join(f"{self._c_type(pt)} {self._user_name(pn)}" for pn, pt in sig.params)
        return f"{qual} {ret} {c_name}({params_c})"

    def emit(self, program: Program) -> str:
        self.lines = []
        self.type_lines = []
        self.closure_lines = []
        self.vtable_lines = []

        # Emit struct/enum forward decls + wrapper types first.
        self._emit_struct_and_enum_defs(program.structs, program.enums)

        # Ensure every type seen anywhere in the program has its wrapper emitted.
        for t in self.check.expr_types.values():
            self._ensure_type_registered(t)
        for t in self.check.stmt_var_types.values():
            self._ensure_type_registered(t)
        for sig in self.check.functions.values():
            for _, pt in sig.params:
                self._ensure_type_registered(pt)
            self._ensure_type_registered(sig.return_type)
        for _, sig in self.check.program_methods:
            for _, pt in sig.params:
                self._ensure_type_registered(pt)
            self._ensure_type_registered(sig.return_type)
        for iface in self.check.interfaces.values():
            self._ensure_iface(InterfaceTypeVal(iface.name))

        # Forward declarations for all extern functions, user functions, and methods.
        fn_decls_c: List[str] = []
        for ext in program.extern_fns:
            sig = self.check.extern_fns[ext.name]
            ret_c = "const char *" if sig.return_type == STRING else self._c_type(sig.return_type)
            if not sig.params:
                fn_decls_c.append(f"extern {ret_c} {sig.name}(void);")
            else:
                params_c = ", ".join(
                    f"{'const char *' if pt == STRING else self._c_type(pt)} {self._user_name(pn)}"
                    for pn, pt in sig.params
                )
                fn_decls_c.append(f"extern {ret_c} {sig.name}({params_c});")
        for fn in program.functions:
            fn_decls_c.append(f"{self._fn_signature_c(self.check.functions[fn.name])};")
        for _, sig in self.check.program_methods:
            fn_decls_c.append(f"{self._fn_signature_c(sig)};")

        # Emit function and method bodies into self.lines.
        for fn in program.functions:
            self._emit_function(fn, self.check.functions[fn.name])
        for m_decl, sig in self.check.program_methods:
            self._emit_function(m_decl, sig)

        # Emit interface vtables after method declarations.
        self._emit_iface_vtables()

        header_lines = [
            "#include <stdbool.h>",
            "#include <stdint.h>",
            '#include "jn_runtime.h"',
            '#include "jn_arc.h"',
            '#include "jn_string.h"',
            '#include "jn_list.h"',
            '#include "jn_map.h"',
            '#include "jn_term.h"',
            '#include "jn_fs.h"',
            '#include "jn_game.h"',
            "",
        ]
        main_lines = [
            "int main(int argc, char **argv) {",
            "    jn_set_cli_args(argc, argv);",
            "    jn_runtime_init();",
            "    jn_uf_main();",
            "    return 0;",
            "}",
            "",
        ]
        return "\n".join(
            header_lines
            + self.type_lines
            + fn_decls_c
            + [""]
            + self.vtable_lines
            + self.closure_lines
            + self.lines
            + main_lines
        )

    def _emit_function(self, fn: FnDecl, sig: FnSig) -> None:
        self.current_fn_return = sig.return_type
        self.scope_stack = [[]]
        self.loop_scope_bases = []

        self._emit_line(0, f"{self._fn_signature_c(sig)} {{")
        for pname, ptype in sig.params:
            c_name = self._user_name(pname)
            self._emit_line(1, f"(void){c_name};")
            ret = self._retain_stmt(c_name, ptype)
            if ret:
                self._emit_line(1, ret)
                self._track_local(c_name, ptype)

        for stmt in fn.body.statements:
            self._emit_stmt(stmt, indent=1)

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

    def _coerce_value(self, val_code: str, got_t: TypeVal, target_t: TypeVal, indent: int) -> str:
        """Convert an owned expression value to target_t (handles T->T?, Struct->Interface, Struct->weak)."""
        if got_t == target_t:
            return val_code
        if isinstance(target_t, OptionalTypeVal) and target_t.inner == got_t:
            w = self._ensure_opt(target_t)
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"{w} {tmp} = {{ .has_value = true, .value = {val_code} }};")
            return tmp
        if isinstance(target_t, InterfaceTypeVal) and isinstance(got_t, (StructTypeVal, EnumTypeVal)):
            w = self._ensure_iface(target_t)
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"{w} {tmp} = {{ .obj = (JnHeader *)({val_code}), .vt = &jn_vt_{target_t.name}_{got_t.name} }};")
            return tmp
        if isinstance(target_t, WeakTypeVal) and is_arc_strong(got_t):
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(target_t)} {tmp} = {val_code};")
            self._emit_line(indent, f"jn_arc_weak_retain((JnHeader *){tmp});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){tmp});")
            return tmp
        return val_code

    def _emit_stmt(self, stmt: Stmt, indent: int) -> None:
        if isinstance(stmt, LetStmt):
            var_type = self.check.stmt_var_types[id(stmt)]
            val_t = self.check.expr_types[id(stmt.value)]
            val_code = self._emit_expr(stmt.value, indent)
            val_code = self._coerce_value(val_code, val_t, var_type, indent)
            c_name = self._user_name(stmt.name)
            self._emit_line(indent, f"{self._c_type(var_type)} {c_name} = {val_code};")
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
                val_t = self.check.expr_types[id(stmt.value)]
                ret_code = self._emit_expr(stmt.value, indent)
                ret_code = self._coerce_value(ret_code, val_t, self.current_fn_return, indent)
                ret_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(self.current_fn_return)} {ret_tmp} = {ret_code};")
                self._emit_scope_cleanup(0, indent)
                self._emit_line(indent, f"return {ret_tmp};")
        elif isinstance(stmt, UnsafeBlock):
            self._emit_block(stmt.body, indent)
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
            self._emit_line(indent + 1, f"(void){c_var};")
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
            self.scope_stack.append([(list_tmp, self.check.expr_types[id(stmt.start_or_iter)])])
            self._emit_line(indent, f"for (int64_t {idx_tmp} = 0; {idx_tmp} < {len_tmp}; {idx_tmp}++) {{")
            self._emit_line(indent + 1, f"{self._c_type(iter_t)} {c_var};")
            self._emit_line(indent + 1, f"jn_list_get({list_tmp}, {idx_tmp}, &{c_var});")
            self._emit_line(indent + 1, f"(void){c_var};")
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
            val_code = self._coerce_value(val_code, val_t, target_t, indent)
            if self._needs_cleanup(target_t):
                new_tmp = self._fresh_tmp()
                old_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(target_t)} {new_tmp} = {val_code};")
                self._emit_line(indent, f"{self._c_type(target_t)} {old_tmp} = {c_name};")
                self._emit_line(indent, f"{c_name} = {new_tmp};")
                self._emit_release_var(old_tmp, target_t, indent)
            else:
                self._emit_line(indent, f"{c_name} = {val_code};")
        elif isinstance(target, FieldAccess):
            obj_code = self._emit_expr(target.target, indent)
            obj_t = self.check.expr_types[id(target.target)]
            obj_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(obj_t)} {obj_tmp} = {obj_code};")
            self._push_temp_scope()
            self._track_temp(obj_tmp, obj_t)
            val_code = self._emit_expr(stmt.value, indent)
            val_code = self._coerce_value(val_code, val_t, target_t, indent)
            field_slot = f"{obj_tmp}->{self._user_name(target.field)}"
            if self._needs_cleanup(target_t):
                new_tmp = self._fresh_tmp()
                old_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(target_t)} {new_tmp} = {val_code};")
                self._emit_line(indent, f"{self._c_type(target_t)} {old_tmp} = {field_slot};")
                self._emit_line(indent, f"{field_slot} = {new_tmp};")
                self._emit_release_var(old_tmp, target_t, indent)
            else:
                self._emit_line(indent, f"{field_slot} = {val_code};")
            self._pop_temp_scope(indent, release=True)
        elif isinstance(target, IndexAccess):
            list_code = self._emit_expr(target.target, indent)
            list_t = self.check.expr_types[id(target.target)]
            list_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{list_tmp} = {list_code};")
            self._push_temp_scope()
            self._track_temp(list_tmp, list_t)
            idx_code = self._emit_expr(target.index, indent)
            idx_tmp = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {idx_tmp} = {idx_code};")
            val_code = self._emit_expr(stmt.value, indent)
            val_code = self._coerce_value(val_code, val_t, target_t, indent)
            val_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(target_t)} {val_tmp} = {val_code};")
            self._emit_line(indent, f"jn_list_set({list_tmp}, {idx_tmp}, &{val_tmp});")
            self._emit_release_var(val_tmp, target_t, indent)
            self._pop_temp_scope(indent, release=True)

    def _emit_if_chain(self, branches: List[Tuple[Expr, Block]], else_block: Optional[Block], indent: int) -> None:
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
        if isinstance(expr, Call) and expr.name == "print" and isinstance(expr.args[0], StringLit):
            self._emit_line(indent, f"jn_print_str({_c_string_literal(expr.args[0].value)});")
            return
        if isinstance(expr, MatchExpr):
            self._emit_match(expr, indent, as_stmt=True)
            return
        expr_t = self.check.expr_types[id(expr)]
        code = self._emit_expr(expr, indent)
        if expr_t == UNIT:
            return
        if self._needs_cleanup(expr_t):
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(expr_t)} {tmp} = {code};")
            self._emit_release_var(tmp, expr_t, indent)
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
        if typ == I32:
            self._emit_line(indent, f"JnString *{tmp} = jn_string_from_i32({code});")
            return tmp
        if typ == U8:
            self._emit_line(indent, f"JnString *{tmp} = jn_string_from_u8({code});")
            return tmp
        if typ == F64:
            self._emit_line(indent, f"JnString *{tmp} = jn_string_from_f64({code});")
            return tmp
        if typ == F32:
            self._emit_line(indent, f"JnString *{tmp} = jn_string_from_f32({code});")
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
        if isinstance(expr, NoneLit):
            if isinstance(expr_t, WeakTypeVal):
                return "NULL"
            w = self._c_type(expr_t)
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"{w} {tmp} = {{ .has_value = false }};")
            return tmp
        if isinstance(expr, StringLit):
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{tmp} = jn_string_from_bytes({_c_string_literal(expr.value)}, {len(expr.value.encode('utf-8'))}U);")
            return tmp
        if isinstance(expr, InterpString):
            acc = self._fresh_tmp()
            self._emit_line(indent, f'JnString *{acc} = jn_string_from_bytes("", 0U);')
            self._push_temp_scope()
            self._track_temp(acc, STRING)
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
                self.scope_stack[-1][-1] = (acc, STRING)
            self._pop_temp_scope(indent, release=False)
            return acc
        if isinstance(expr, VarRef):
            c_name = self._user_name(expr.name)
            if self._needs_cleanup(expr_t):
                tmp = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(expr_t)} {tmp} = {c_name};")
                self._emit_line(indent, self._retain_stmt(tmp, expr_t))
                return tmp
            return c_name
        if isinstance(expr, UnaryOp):
            operand_code = self._emit_expr(expr.operand, indent)
            tmp = self._fresh_tmp()
            if expr.op == "-":
                if expr_t == F64:
                    self._emit_line(indent, f"double {tmp} = -({operand_code});")
                elif expr_t == F32:
                    self._emit_line(indent, f"float {tmp} = -({operand_code});")
                elif expr_t == I32:
                    self._emit_line(indent, f"int32_t {tmp} = jn_i32_neg({operand_code});")
                else:
                    self._emit_line(indent, f"int64_t {tmp} = jn_i64_neg({operand_code});")
            else:
                self._emit_line(indent, f"bool {tmp} = !({operand_code});")
            return tmp
        if isinstance(expr, BinaryOp):
            return self._emit_binop(expr, indent)
        if isinstance(expr, TryOp):
            return self._emit_try(expr, indent)
        if isinstance(expr, Call):
            return self._emit_call(expr, indent)
        if isinstance(expr, MethodCall):
            return self._emit_method_call(expr, indent)
        if isinstance(expr, FieldAccess):
            if id(expr) in self.check.enum_ctors:
                ename, vname = self.check.enum_ctors[id(expr)]
                vinfo = self.check.enums[ename].variant_map[vname]
                ut = self._user_type_name(ename)
                tmp = self._fresh_tmp()
                self._emit_line(indent, f"struct {ut} *{tmp} = (struct {ut} *)jn_arc_alloc(sizeof(struct {ut}), {ut}_drop);")
                self._emit_line(indent, f"{tmp}->tag = {vinfo.tag};")
                return tmp
            target_t = self.check.expr_types[id(expr.target)]
            obj_code = self._emit_expr(expr.target, indent)
            obj_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(target_t)} {obj_tmp} = {obj_code};")
            res_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(expr_t)} {res_tmp} = {obj_tmp}->{self._user_name(expr.field)};")
            ret = self._retain_stmt(res_tmp, expr_t)
            if ret:
                self._emit_line(indent, ret)
            self._emit_release_var(obj_tmp, target_t, indent)
            return res_tmp
        if isinstance(expr, IndexAccess):
            list_code = self._emit_expr(expr.target, indent)
            list_t = self.check.expr_types[id(expr.target)]
            list_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{list_tmp} = {list_code};")
            self._push_temp_scope()
            self._track_temp(list_tmp, list_t)
            idx_code = self._emit_expr(expr.index, indent)
            idx_tmp = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {idx_tmp} = {idx_code};")
            res_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(expr_t)} {res_tmp};")
            self._emit_line(indent, f"jn_list_get({list_tmp}, {idx_tmp}, &{res_tmp});")
            self._pop_temp_scope(indent, release=True)
            return res_tmp
        if isinstance(expr, ListLit):
            assert isinstance(expr_t, ListTypeVal)
            elem_t = expr_t.elem
            list_tmp = self._fresh_tmp()
            ret_cb, rel_cb = self._elem_callbacks(elem_t)
            self._emit_line(indent, f"JnList *{list_tmp} = jn_list_new(sizeof({self._c_type(elem_t)}), {ret_cb}, {rel_cb});")
            self._push_temp_scope()
            self._track_temp(list_tmp, expr_t)
            for el in expr.elements:
                el_t = self.check.expr_types[id(el)]
                el_code = self._emit_expr(el, indent)
                el_code = self._coerce_value(el_code, el_t, elem_t, indent)
                el_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(elem_t)} {el_tmp} = {el_code};")
                self._emit_line(indent, f"jn_list_push({list_tmp}, &{el_tmp});")
                self._emit_release_var(el_tmp, elem_t, indent)
            self._pop_temp_scope(indent, release=False)
            return list_tmp
        if isinstance(expr, StructLit):
            info = self.check.structs[expr.name]
            ut = self._user_type_name(expr.name)
            obj_tmp = self._fresh_tmp()
            self._emit_line(indent, f"struct {ut} *{obj_tmp} = (struct {ut} *)jn_arc_alloc(sizeof(struct {ut}), {ut}_drop);")
            self._push_temp_scope()
            self._track_temp(obj_tmp, expr_t)
            for fname, fval in expr.fields:
                finfo = info.field_map[fname]
                fval_t = self.check.expr_types[id(fval)]
                val_code = self._emit_expr(fval, indent)
                val_code = self._coerce_value(val_code, fval_t, finfo.typ, indent)
                self._emit_line(indent, f"{obj_tmp}->{self._user_name(fname)} = {val_code};")
            self._pop_temp_scope(indent, release=False)
            return obj_tmp
        if isinstance(expr, MatchExpr):
            return self._emit_match(expr, indent, as_stmt=False)
        if isinstance(expr, ClosureExpr):
            return self._emit_closure(expr, indent)
        raise ValueError(f"unsupported expression node in emitter: {expr!r}")

    def _emit_try(self, expr: TryOp, indent: int) -> str:
        op_t = self.check.expr_types[id(expr.operand)]
        op_code = self._emit_expr(expr.operand, indent)
        op_tmp = self._fresh_tmp()
        self._emit_line(indent, f"{self._c_type(op_t)} {op_tmp} = {op_code};")
        ret_c = self._c_type(self.current_fn_return)

        if isinstance(op_t, ResultTypeVal):
            self._emit_line(indent, f"if (!{op_tmp}.is_ok) {{")
            ret_tmp = self._fresh_tmp()
            self._emit_line(indent + 1, f"{ret_c} {ret_tmp};")
            self._emit_line(indent + 1, f"{ret_tmp}.is_ok = false;")
            self._emit_line(indent + 1, f"{ret_tmp}.err_val = {op_tmp}.err_val;")
            self._emit_scope_cleanup(0, indent + 1)
            self._emit_line(indent + 1, f"return {ret_tmp};")
            self._emit_line(indent, "}")
            out_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(op_t.ok_type)} {out_tmp} = {op_tmp}.ok_val;")
            return out_tmp
        else:
            assert isinstance(op_t, OptionalTypeVal)
            self._emit_line(indent, f"if (!{op_tmp}.has_value) {{")
            ret_tmp = self._fresh_tmp()
            self._emit_line(indent + 1, f"{ret_c} {ret_tmp} = {{ .has_value = false }};")
            self._emit_scope_cleanup(0, indent + 1)
            self._emit_line(indent + 1, f"return {ret_tmp};")
            self._emit_line(indent, "}")
            out_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(op_t.inner)} {out_tmp} = {op_tmp}.value;")
            return out_tmp

    def _emit_match(self, expr: MatchExpr, indent: int, as_stmt: bool) -> str:
        subj_t = self.check.expr_types[id(expr.subject)]
        res_t = self.check.expr_types[id(expr)]
        subj_code = self._emit_expr(expr.subject, indent)
        subj_tmp = self._fresh_tmp()
        self._emit_line(indent, f"{self._c_type(subj_t)} {subj_tmp} = {subj_code};")
        self._emit_line(indent, f"(void){subj_tmp};")
        # Track subj_tmp in a wrapper scope so return/break/continue/'?' inside arms release it too.
        self.scope_stack.append([])
        self._track_local(subj_tmp, subj_t)

        res_tmp = ""
        if not as_stmt and res_t != UNIT:
            res_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(res_t)} {res_tmp};")

        first = True
        for arm in expr.arms:
            kw = "if" if first else "else if"
            was_first = first
            first = False
            if arm.kind == "wildcard":
                self._emit_line(indent, "{" if was_first else "else {")
            elif arm.kind == "enum":
                einfo = self.check.enums[arm.enum_name or ""]
                vinfo = einfo.variant_map[arm.variant or ""]
                self._emit_line(indent, f"{kw} ({subj_tmp}->tag == {vinfo.tag}) {{")
            elif arm.kind == "some":
                self._emit_line(indent, f"{kw} ({subj_tmp}.has_value) {{")
            elif arm.kind == "none":
                self._emit_line(indent, f"{kw} (!{subj_tmp}.has_value) {{")
            elif arm.kind == "ok":
                self._emit_line(indent, f"{kw} ({subj_tmp}.is_ok) {{")
            elif arm.kind == "err":
                self._emit_line(indent, f"{kw} (!{subj_tmp}.is_ok) {{")

            # Push arm scope and bind pattern variables (retained cleanly!).
            self.scope_stack.append([])
            if arm.kind == "enum":
                einfo = self.check.enums[arm.enum_name or ""]
                vinfo = einfo.variant_map[arm.variant or ""]
                for i, (bname, btype) in enumerate(zip(arm.bindings, vinfo.fields)):
                    if bname == "_":
                        continue
                    c_b = self._user_name(bname)
                    self._emit_line(indent + 1, f"{self._c_type(btype)} {c_b} = {subj_tmp}->data.v_{vinfo.name}.f{i};")
                    r = self._retain_stmt(c_b, btype)
                    if r:
                        self._emit_line(indent + 1, r)
                        self._track_local(c_b, btype)
            elif arm.kind == "some" and arm.bindings[0] != "_":
                assert isinstance(subj_t, OptionalTypeVal)
                c_b = self._user_name(arm.bindings[0])
                self._emit_line(indent + 1, f"{self._c_type(subj_t.inner)} {c_b} = {subj_tmp}.value;")
                r = self._retain_stmt(c_b, subj_t.inner)
                if r:
                    self._emit_line(indent + 1, r)
                    self._track_local(c_b, subj_t.inner)
            elif arm.kind == "ok" and arm.bindings[0] != "_":
                assert isinstance(subj_t, ResultTypeVal)
                c_b = self._user_name(arm.bindings[0])
                self._emit_line(indent + 1, f"{self._c_type(subj_t.ok_type)} {c_b} = {subj_tmp}.ok_val;")
                r = self._retain_stmt(c_b, subj_t.ok_type)
                if r:
                    self._emit_line(indent + 1, r)
                    self._track_local(c_b, subj_t.ok_type)
            elif arm.kind == "err" and arm.bindings[0] != "_":
                assert isinstance(subj_t, ResultTypeVal)
                c_b = self._user_name(arm.bindings[0])
                self._emit_line(indent + 1, f"{self._c_type(subj_t.err_type)} {c_b} = {subj_tmp}.err_val;")
                r = self._retain_stmt(c_b, subj_t.err_type)
                if r:
                    self._emit_line(indent + 1, r)
                    self._track_local(c_b, subj_t.err_type)

            if isinstance(arm.body, Block):
                for st in arm.body.statements:
                    self._emit_stmt(st, indent + 1)
            else:
                arm_t = self.check.expr_types[id(arm.body)]
                b_code = self._emit_expr(arm.body, indent + 1)
                if res_tmp:
                    b_code = self._coerce_value(b_code, arm_t, res_t, indent + 1)
                    self._emit_line(indent + 1, f"{res_tmp} = {b_code};")
                elif arm_t != UNIT and self._needs_cleanup(arm_t):
                    dt = self._fresh_tmp()
                    self._emit_line(indent + 1, f"{self._c_type(arm_t)} {dt} = {b_code};")
                    self._emit_release_var(dt, arm_t, indent + 1)
                elif arm_t != UNIT:
                    self._emit_line(indent + 1, f"(void)({b_code});")

            self._emit_scope_cleanup(len(self.scope_stack) - 1, indent + 1)
            self.scope_stack.pop()
            self._emit_line(indent, "}")

        self._emit_scope_cleanup(len(self.scope_stack) - 1, indent)
        self.scope_stack.pop()
        return res_tmp

    def _emit_closure(self, expr: ClosureExpr, indent: int) -> str:
        cinfo: ClosureInfo = self.check.closures[id(expr)]
        wname = self._ensure_fn_type(cinfo.typ)
        cid = cinfo.closure_id
        env_struct = f"jn_env_{cid}"
        drop_fn = f"jn_env_{cid}_drop"
        fn_name = f"jn_clos_{cid}"

        # Emit env struct & drop function.
        if cinfo.captures:
            self.type_lines.append(f"typedef struct {env_struct} {{")
            self.type_lines.append("    JnHeader header;")
            for cname, ctype in cinfo.captures:
                self.type_lines.append(f"    {self._c_type(ctype)} {self._user_name(cname)};")
            self.type_lines.append(f"}} {env_struct};")
            self.type_lines.append(f"static void {drop_fn}(void *jn_raw) {{")
            self.type_lines.append(f"    {env_struct} *jn_self = ({env_struct} *)jn_raw;")
            self.type_lines.append("    (void)jn_self;")
            for cname, ctype in cinfo.captures:
                rel = self._release_stmt(f"jn_self->{self._user_name(cname)}", ctype)
                if rel:
                    self.type_lines.append(f"    {rel}")
            self.type_lines.append("}")
            self.type_lines.append("")

        # Emit closure body function using a temporary emitter buffer swap.
        saved_lines = self.lines
        saved_scopes = self.scope_stack
        saved_loops = self.loop_scope_bases
        saved_ret = self.current_fn_return

        self.lines = []
        self.scope_stack = [[]]
        self.loop_scope_bases = []
        self.current_fn_return = cinfo.typ.return_type

        ret_c = self._c_type(cinfo.typ.return_type)
        params_c = ["JnHeader *jn_env_raw"] + [f"{self._c_type(pt)} {self._user_name(pn)}" for pn, pt in zip(cinfo.param_names, cinfo.typ.params)]
        self._emit_line(0, f"static {ret_c} {fn_name}({', '.join(params_c)}) {{")
        if cinfo.captures:
            self._emit_line(1, f"{env_struct} *jn_env = ({env_struct} *)jn_env_raw;")
            for cname, ctype in cinfo.captures:
                cu = self._user_name(cname)
                self._emit_line(1, f"{self._c_type(ctype)} {cu} = jn_env->{cu};")
                r = self._retain_stmt(cu, ctype)
                if r:
                    self._emit_line(1, r)
                    self._track_local(cu, ctype)
        else:
            self._emit_line(1, "(void)jn_env_raw;")
        for pn, pt in zip(cinfo.param_names, cinfo.typ.params):
            pu = self._user_name(pn)
            r = self._retain_stmt(pu, pt)
            if r:
                self._emit_line(1, r)
                self._track_local(pu, pt)

        if cinfo.block_body is not None:
            for st in cinfo.block_body.statements:
                self._emit_stmt(st, indent=1)
            if cinfo.typ.return_type == UNIT:
                self._emit_scope_cleanup(0, indent=1)
        elif cinfo.expr_body is not None:
            body_t = self.check.expr_types[id(cinfo.expr_body)]
            code = self._emit_expr(cinfo.expr_body, indent=1)
            code = self._coerce_value(code, body_t, cinfo.typ.return_type, indent=1)
            if cinfo.typ.return_type == UNIT:
                self._emit_scope_cleanup(0, indent=1)
            else:
                res_t = self._fresh_tmp()
                self._emit_line(1, f"{ret_c} {res_t} = {code};")
                self._emit_scope_cleanup(0, indent=1)
                self._emit_line(1, f"return {res_t};")
        self._emit_line(0, "}")
        self._emit_line(0, "")

        self.closure_lines.extend(self.lines)
        self.lines = saved_lines
        self.scope_stack = saved_scopes
        self.loop_scope_bases = saved_loops
        self.current_fn_return = saved_ret

        # Instantiate closure value at current site.
        env_ptr = "NULL"
        if cinfo.captures:
            env_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{env_struct} *{env_tmp} = ({env_struct} *)jn_arc_alloc(sizeof({env_struct}), {drop_fn});")
            for cname, ctype in cinfo.captures:
                cu = self._user_name(cname)
                self._emit_line(indent, f"{env_tmp}->{cu} = {cu};")
                r = self._retain_stmt(f"{env_tmp}->{cu}", ctype)
                if r:
                    self._emit_line(indent, r)
            env_ptr = f"(JnHeader *){env_tmp}"
        c_tmp = self._fresh_tmp()
        self._emit_line(indent, f"{wname} {c_tmp} = {{ .env = {env_ptr}, .call = {fn_name} }};")
        return c_tmp

    def _emit_binop(self, expr: BinaryOp, indent: int) -> str:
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
        self._emit_line(indent, f"{self._c_type(left_t)} {left_tmp} = {left_code};")

        self._push_temp_scope()
        self._track_temp(left_tmp, left_t)
        right_code = self._emit_expr(expr.right, indent)
        right_tmp = self._fresh_tmp()
        self._emit_line(indent, f"{self._c_type(right_t)} {right_tmp} = {right_code};")
        self._pop_temp_scope(indent, release=False)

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
        if left_t == F32 and right_t == F32 and expr.op in ("+", "-", "*", "/"):
            self._emit_line(indent, f"float {res_tmp} = ({left_tmp} {expr.op} {right_tmp});")
            return res_tmp
        if left_t == I32 and right_t == I32 and expr.op in BINOP_HELPERS:
            helper = BINOP_HELPERS[expr.op].replace("jn_i64_", "jn_i32_")
            self._emit_line(indent, f"int32_t {res_tmp} = {helper}({left_tmp}, {right_tmp});")
            return res_tmp
        if left_t == U8 and right_t == U8 and expr.op in BINOP_HELPERS:
            helper = BINOP_HELPERS[expr.op].replace("jn_i64_", "jn_u8_")
            self._emit_line(indent, f"uint8_t {res_tmp} = {helper}({left_tmp}, {right_tmp});")
            return res_tmp

        if expr.op in BINOP_HELPERS:
            self._emit_line(indent, f"int64_t {res_tmp} = {BINOP_HELPERS[expr.op]}({left_tmp}, {right_tmp});")
        else:
            self._emit_line(indent, f"bool {res_tmp} = ({left_tmp} {expr.op} {right_tmp});")
        return res_tmp

    def _emit_method_call(self, mc: MethodCall, indent: int) -> str:
        kind, target_name = self.check.method_targets[id(mc)]
        ret_t = self.check.expr_types[id(mc)]

        if kind == "enum":
            ename, vname = self.check.enum_ctors[id(mc)]
            vinfo = self.check.enums[ename].variant_map[vname]
            ut = self._user_type_name(ename)
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"struct {ut} *{tmp} = (struct {ut} *)jn_arc_alloc(sizeof(struct {ut}), {ut}_drop);")
            self._emit_line(indent, f"{tmp}->tag = {vinfo.tag};")
            self._push_temp_scope()
            self._track_temp(tmp, ret_t)
            for i, (arg, expected_t) in enumerate(zip(mc.args, vinfo.fields)):
                got_t = self.check.expr_types[id(arg)]
                code = self._emit_expr(arg, indent)
                code = self._coerce_value(code, got_t, expected_t, indent)
                self._emit_line(indent, f"{tmp}->data.v_{vname}.f{i} = {code};")
            self._pop_temp_scope(indent, release=False)
            return tmp

        recv_t = self.check.expr_types[id(mc.target)]
        recv_code = self._emit_expr(mc.target, indent)
        recv_tmp = self._fresh_tmp()
        self._emit_line(indent, f"{self._c_type(recv_t)} {recv_tmp} = {recv_code};")
        self._push_temp_scope()
        self._track_temp(recv_tmp, recv_t)

        if kind == "interface":
            iface = self.check.interfaces[target_name]
            sig = iface.method_map[mc.name]
            expected_args = sig.params
            arg_tmps: List[Tuple[str, TypeVal]] = []
            for (_, exp_t), arg in zip(expected_args, mc.args):
                got_t = self.check.expr_types[id(arg)]
                code = self._emit_expr(arg, indent)
                code = self._coerce_value(code, got_t, exp_t, indent)
                t = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(exp_t)} {t} = {code};")
                self._track_temp(t, exp_t)
                arg_tmps.append((t, exp_t))
            call_args = ", ".join([f"{recv_tmp}.obj"] + [t for t, _ in arg_tmps])
            res = ""
            if ret_t == UNIT:
                self._emit_line(indent, f"{recv_tmp}.vt->jn_{mc.name}({call_args});")
            else:
                res = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(ret_t)} {res} = {recv_tmp}.vt->jn_{mc.name}({call_args});")
            self._pop_temp_scope(indent, release=True)
            return res

        # Regular impl method.
        sig = self.check.impl_methods[(recv_t.name, mc.name)]  # type: ignore[union-attr]
        arg_tmps = []
        for (_, exp_t), arg in zip(sig.params[1:], mc.args):
            got_t = self.check.expr_types[id(arg)]
            code = self._emit_expr(arg, indent)
            code = self._coerce_value(code, got_t, exp_t, indent)
            t = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(exp_t)} {t} = {code};")
            self._track_temp(t, exp_t)
            arg_tmps.append((t, exp_t))
        call_args = ", ".join([recv_tmp] + [t for t, _ in arg_tmps])
        res = ""
        if ret_t == UNIT:
            self._emit_line(indent, f"{target_name}({call_args});")
        else:
            res = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(ret_t)} {res} = {target_name}({call_args});")
        self._pop_temp_scope(indent, release=True)
        return res

    def _emit_call(self, expr: Call, indent: int) -> str:
        name = expr.name
        args = expr.args
        expr_t = self.check.expr_types[id(expr)]

        if name == "print":
            arg_t = self.check.expr_types[id(args[0])]
            arg_code = self._emit_expr(args[0], indent)
            if arg_t == STRING:
                tmp = self._fresh_tmp()
                self._emit_line(indent, f"JnString *{tmp} = {arg_code};")
                self._emit_line(indent, f"jn_print_string({tmp});")
                self._emit_line(indent, f"jn_arc_release((JnHeader *){tmp});")
            elif arg_t == I64:
                self._emit_line(indent, f"jn_print_i64({arg_code});")
            elif arg_t == I32:
                self._emit_line(indent, f"jn_print_i32({arg_code});")
            elif arg_t == U8:
                self._emit_line(indent, f"jn_print_u8({arg_code});")
            elif arg_t == F64:
                self._emit_line(indent, f"jn_print_f64({arg_code});")
            elif arg_t == F32:
                self._emit_line(indent, f"jn_print_f32({arg_code});")
            elif arg_t == CHAR:
                self._emit_line(indent, f"jn_print_char({arg_code});")
            elif arg_t == BOOL:
                self._emit_line(indent, f"jn_print_bool({arg_code});")
            return ""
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
        if name == "to_f64":
            res = self._fresh_tmp()
            self._emit_line(indent, f"double {res} = (double)({self._emit_expr(args[0], indent)});")
            return res
        if name == "to_f32":
            res = self._fresh_tmp()
            self._emit_line(indent, f"float {res} = jn_f64_to_f32((double)({self._emit_expr(args[0], indent)}));")
            return res
        if name == "to_i64":
            a_t = self.check.expr_types[id(args[0])]
            res = self._fresh_tmp()
            if a_t in (F64, F32):
                self._emit_line(indent, f"int64_t {res} = jn_to_i64((double)({self._emit_expr(args[0], indent)}));")
            else:
                self._emit_line(indent, f"int64_t {res} = (int64_t)({self._emit_expr(args[0], indent)});")
            return res
        if name == "to_i32":
            a_t = self.check.expr_types[id(args[0])]
            res = self._fresh_tmp()
            if a_t in (F64, F32):
                self._emit_line(indent, f"int32_t {res} = jn_i64_to_i32(jn_to_i64((double)({self._emit_expr(args[0], indent)})));")
            else:
                self._emit_line(indent, f"int32_t {res} = jn_i64_to_i32((int64_t)({self._emit_expr(args[0], indent)}));")
            return res
        if name == "to_u8":
            a_t = self.check.expr_types[id(args[0])]
            res = self._fresh_tmp()
            if a_t in (F64, F32):
                self._emit_line(indent, f"uint8_t {res} = jn_i64_to_u8(jn_to_i64((double)({self._emit_expr(args[0], indent)})));")
            else:
                self._emit_line(indent, f"uint8_t {res} = jn_i64_to_u8((int64_t)({self._emit_expr(args[0], indent)}));")
            return res
        if name == "char_at":
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{t0} = {self._emit_expr(args[0], indent)};")
            self._push_temp_scope()
            self._track_temp(t0, STRING)
            t1 = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {t1} = {self._emit_expr(args[1], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"uint32_t {res} = jn_char_at({t0}, {t1});")
            self._pop_temp_scope(indent, release=True)
            return res
        if name == "is_digit":
            res = self._fresh_tmp()
            self._emit_line(indent, f"bool {res} = jn_is_digit({self._emit_expr(args[0], indent)});")
            return res
        if name == "char_to_i64":
            res = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {res} = jn_char_to_i64({self._emit_expr(args[0], indent)});")
            return res
        if name == "len":
            arg_t = self.check.expr_types[id(args[0])]
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(arg_t)} {t0} = {self._emit_expr(args[0], indent)};")
            res = self._fresh_tmp()
            if arg_t == STRING:
                self._emit_line(indent, f"int64_t {res} = jn_string_len({t0});")
            elif isinstance(arg_t, ListTypeVal):
                self._emit_line(indent, f"int64_t {res} = jn_list_len({t0});")
            else:
                self._emit_line(indent, f"int64_t {res} = jn_map_len({t0});")
            self._emit_release_var(t0, arg_t, indent)
            return res
        if name == "push":
            lst_t_val = self.check.expr_types[id(args[0])]
            assert isinstance(lst_t_val, ListTypeVal)
            lst_t = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{lst_t} = {self._emit_expr(args[0], indent)};")
            self._push_temp_scope()
            self._track_temp(lst_t, lst_t_val)
            val_t = self.check.expr_types[id(args[1])]
            val_code = self._coerce_value(self._emit_expr(args[1], indent), val_t, lst_t_val.elem, indent)
            v_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(lst_t_val.elem)} {v_tmp} = {val_code};")
            self._emit_line(indent, f"jn_list_push({lst_t}, &{v_tmp});")
            self._emit_release_var(v_tmp, lst_t_val.elem, indent)
            self._pop_temp_scope(indent, release=True)
            return ""
        if name == "pop":
            lst_t = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{lst_t} = {self._emit_expr(args[0], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(expr_t)} {res};")
            self._emit_line(indent, f"jn_list_pop({lst_t}, &{res});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){lst_t});")
            return res
        if name == "is_alive":
            arg_t = self.check.expr_types[id(args[0])]
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(arg_t)} {t0} = {self._emit_expr(args[0], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"bool {res} = jn_arc_weak_is_alive((const JnHeader *){t0});")
            self._emit_line(indent, f"jn_arc_weak_release((JnHeader *){t0});")
            return res
        if name == "weak_get":
            arg_t = self.check.expr_types[id(args[0])]
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(arg_t)} {t0} = {self._emit_expr(args[0], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(expr_t)} {res} = ({self._c_type(expr_t)})jn_arc_weak_upgrade((JnHeader *){t0});")
            self._emit_line(indent, f"jn_arc_weak_release((JnHeader *){t0});")
            self._emit_line(indent, f"if ({res} == NULL) {{ jn_runtime_trap(\"weak_get failed: referenced object has been destroyed\"); }}")
            return res
        if name == "weak_upgrade":
            assert isinstance(expr_t, OptionalTypeVal)
            arg_t = self.check.expr_types[id(args[0])]
            w = self._ensure_opt(expr_t)
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(arg_t)} {t0} = {self._emit_expr(args[0], indent)};")
            up = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(expr_t.inner)} {up} = ({self._c_type(expr_t.inner)})jn_arc_weak_upgrade((JnHeader *){t0});")
            self._emit_line(indent, f"jn_arc_weak_release((JnHeader *){t0});")
            res = self._fresh_tmp()
            self._emit_line(indent, f"{w} {res} = {{ .has_value = ({up} != NULL), .value = {up} }};")
            return res
        if name == "some":
            assert isinstance(expr_t, OptionalTypeVal)
            w = self._ensure_opt(expr_t)
            val_code = self._coerce_value(self._emit_expr(args[0], indent), self.check.expr_types[id(args[0])], expr_t.inner, indent)
            res = self._fresh_tmp()
            self._emit_line(indent, f"{w} {res} = {{ .has_value = true, .value = {val_code} }};")
            return res
        if name == "is_some":
            arg_t = self.check.expr_types[id(args[0])]
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(arg_t)} {t0} = {self._emit_expr(args[0], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"bool {res} = {t0}.has_value;")
            self._emit_release_var(t0, arg_t, indent)
            return res
        if name == "unwrap":
            arg_t = self.check.expr_types[id(args[0])]
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(arg_t)} {t0} = {self._emit_expr(args[0], indent)};")
            self._emit_line(indent, f"if (!{t0}.has_value) {{ jn_runtime_trap(\"unwrap failed: optional value is none\"); }}")
            res = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(expr_t)} {res} = {t0}.value;")
            return res
        if name == "ok":
            assert isinstance(expr_t, ResultTypeVal)
            w = self._ensure_res(expr_t)
            val_code = self._coerce_value(self._emit_expr(args[0], indent), self.check.expr_types[id(args[0])], expr_t.ok_type, indent)
            res = self._fresh_tmp()
            self._emit_line(indent, f"{w} {res}; {res}.is_ok = true; {res}.ok_val = {val_code};")
            return res
        if name == "err":
            assert isinstance(expr_t, ResultTypeVal)
            w = self._ensure_res(expr_t)
            val_code = self._coerce_value(self._emit_expr(args[0], indent), self.check.expr_types[id(args[0])], expr_t.err_type, indent)
            res = self._fresh_tmp()
            self._emit_line(indent, f"{w} {res}; {res}.is_ok = false; {res}.err_val = {val_code};")
            return res
        if name == "map_new":
            assert isinstance(expr_t, MapTypeVal)
            hf, ef = HASH_FNS[expr_t.key]
            kr, kl = self._elem_callbacks(expr_t.key)
            vr, vl = self._elem_callbacks(expr_t.val)
            res = self._fresh_tmp()
            self._emit_line(indent, f"JnMap *{res} = jn_map_new(sizeof({self._c_type(expr_t.key)}), sizeof({self._c_type(expr_t.val)}), {hf}, {ef}, {kr}, {kl}, {vr}, {vl});")
            return res
        if name == "set_new":
            assert isinstance(expr_t, SetTypeVal)
            hf, ef = HASH_FNS[expr_t.elem]
            kr, kl = self._elem_callbacks(expr_t.elem)
            res = self._fresh_tmp()
            self._emit_line(indent, f"JnMap *{res} = jn_map_new(sizeof({self._c_type(expr_t.elem)}), 0U, {hf}, {ef}, {kr}, {kl}, NULL, NULL);")
            return res
        if name == "map_set":
            mt = self.check.expr_types[id(args[0])]
            assert isinstance(mt, MapTypeVal)
            m_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnMap *{m_tmp} = {self._emit_expr(args[0], indent)};")
            self._push_temp_scope()
            self._track_temp(m_tmp, mt)
            k_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(mt.key)} {k_tmp} = {self._emit_expr(args[1], indent)};")
            self._track_temp(k_tmp, mt.key)
            v_code = self._coerce_value(self._emit_expr(args[2], indent), self.check.expr_types[id(args[2])], mt.val, indent)
            v_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(mt.val)} {v_tmp} = {v_code};")
            self._emit_line(indent, f"jn_map_set({m_tmp}, &{k_tmp}, &{v_tmp});")
            self._emit_release_var(v_tmp, mt.val, indent)
            self._pop_temp_scope(indent, release=True)
            return ""
        if name == "map_get":
            mt = self.check.expr_types[id(args[0])]
            assert isinstance(mt, MapTypeVal) and isinstance(expr_t, OptionalTypeVal)
            w = self._ensure_opt(expr_t)
            m_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnMap *{m_tmp} = {self._emit_expr(args[0], indent)};")
            self._push_temp_scope()
            self._track_temp(m_tmp, mt)
            k_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(mt.key)} {k_tmp} = {self._emit_expr(args[1], indent)};")
            self._track_temp(k_tmp, mt.key)
            res = self._fresh_tmp()
            self._emit_line(indent, f"{w} {res}; {res}.has_value = jn_map_get({m_tmp}, &{k_tmp}, &{res}.value);")
            self._pop_temp_scope(indent, release=True)
            return res
        if name in ("map_has", "set_has"):
            col_t = self.check.expr_types[id(args[0])]
            kt = col_t.key if isinstance(col_t, MapTypeVal) else col_t.elem  # type: ignore[union-attr]
            m_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnMap *{m_tmp} = {self._emit_expr(args[0], indent)};")
            self._push_temp_scope()
            self._track_temp(m_tmp, col_t)
            k_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(kt)} {k_tmp} = {self._emit_expr(args[1], indent)};")
            self._track_temp(k_tmp, kt)
            res = self._fresh_tmp()
            self._emit_line(indent, f"bool {res} = jn_map_has({m_tmp}, &{k_tmp});")
            self._pop_temp_scope(indent, release=True)
            return res
        if name in ("map_remove", "set_remove"):
            col_t = self.check.expr_types[id(args[0])]
            kt = col_t.key if isinstance(col_t, MapTypeVal) else col_t.elem  # type: ignore[union-attr]
            m_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnMap *{m_tmp} = {self._emit_expr(args[0], indent)};")
            self._push_temp_scope()
            self._track_temp(m_tmp, col_t)
            k_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(kt)} {k_tmp} = {self._emit_expr(args[1], indent)};")
            self._track_temp(k_tmp, kt)
            self._emit_line(indent, f"jn_map_remove({m_tmp}, &{k_tmp});")
            self._pop_temp_scope(indent, release=True)
            return ""
        if name in ("map_keys", "set_items"):
            m_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnMap *{m_tmp} = {self._emit_expr(args[0], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{res} = jn_map_keys({m_tmp});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){m_tmp});")
            return res
        if name == "set_add":
            st = self.check.expr_types[id(args[0])]
            assert isinstance(st, SetTypeVal)
            s_tmp = self._fresh_tmp()
            self._emit_line(indent, f"JnMap *{s_tmp} = {self._emit_expr(args[0], indent)};")
            self._push_temp_scope()
            self._track_temp(s_tmp, st)
            e_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(st.elem)} {e_tmp} = {self._emit_expr(args[1], indent)};")
            self._track_temp(e_tmp, st.elem)
            self._emit_line(indent, f"jn_map_set({s_tmp}, &{e_tmp}, NULL);")
            self._pop_temp_scope(indent, release=True)
            return ""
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
            self._emit_line(indent, f"jn_sleep_ms({self._emit_expr(args[0], indent)});")
            return ""
        if name == "print_at":
            tx = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {tx} = {self._emit_expr(args[0], indent)};")
            ty = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {ty} = {self._emit_expr(args[1], indent)};")
            tt = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{tt} = {self._emit_expr(args[2], indent)};")
            self._emit_line(indent, f"jn_print_at({tx}, {ty}, {tt});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){tt});")
            return ""
        # v0.4 OS I/O, args, time, and math primitives.
        if name == "file_exists":
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{t0} = {self._emit_expr(args[0], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"bool {res} = jn_file_exists({t0});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){t0});")
            return res
        if name == "read_file":
            assert isinstance(expr_t, ResultTypeVal)
            w = self._ensure_res(expr_t)
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{t0} = {self._emit_expr(args[0], indent)};")
            ok_v = self._fresh_tmp()
            err_v = self._fresh_tmp()
            flag = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{ok_v} = NULL;")
            self._emit_line(indent, f"JnString *{err_v} = NULL;")
            self._emit_line(indent, f"bool {flag} = jn_fs_read_file({t0}, &{ok_v}, &{err_v});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){t0});")
            res = self._fresh_tmp()
            self._emit_line(indent, f"{w} {res} = {{ .is_ok = {flag}, .ok_val = {ok_v}, .err_val = {err_v} }};")
            return res
        if name in ("write_file", "append_file"):
            assert isinstance(expr_t, ResultTypeVal)
            w = self._ensure_res(expr_t)
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{t0} = {self._emit_expr(args[0], indent)};")
            t1 = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{t1} = {self._emit_expr(args[1], indent)};")
            err_v = self._fresh_tmp()
            flag = self._fresh_tmp()
            fn_c = "jn_fs_write_file" if name == "write_file" else "jn_fs_append_file"
            self._emit_line(indent, f"JnString *{err_v} = NULL;")
            self._emit_line(indent, f"bool {flag} = {fn_c}({t0}, {t1}, &{err_v});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){t0});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){t1});")
            res = self._fresh_tmp()
            self._emit_line(indent, f"{w} {res} = {{ .is_ok = {flag}, .ok_val = {flag}, .err_val = {err_v} }};")
            return res
        if name == "read_line":
            assert isinstance(expr_t, ResultTypeVal)
            w = self._ensure_res(expr_t)
            ok_v = self._fresh_tmp()
            err_v = self._fresh_tmp()
            flag = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{ok_v} = NULL;")
            self._emit_line(indent, f"JnString *{err_v} = NULL;")
            self._emit_line(indent, f"bool {flag} = jn_fs_read_line(&{ok_v}, &{err_v});")
            res = self._fresh_tmp()
            self._emit_line(indent, f"{w} {res} = {{ .is_ok = {flag}, .ok_val = {ok_v}, .err_val = {err_v} }};")
            return res
        if name == "cli_args":
            res = self._fresh_tmp()
            self._emit_line(indent, f"JnList *{res} = jn_cli_args();")
            return res
        if name in ("now_ms", "monotonic_ms"):
            res = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {res} = jn_{name}();")
            return res
        if name == "abs_i64":
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {t0} = {self._emit_expr(args[0], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {res} = jn_abs_i64({t0});")
            return res
        if name in ("min_i64", "max_i64"):
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {t0} = {self._emit_expr(args[0], indent)};")
            t1 = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {t1} = {self._emit_expr(args[1], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"int64_t {res} = jn_{name}({t0}, {t1});")
            return res
        if name in ("sqrt", "floor", "ceil"):
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"double {t0} = {self._emit_expr(args[0], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"double {res} = jn_{name}({t0});")
            return res
        if name == "pow":
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"double {t0} = {self._emit_expr(args[0], indent)};")
            t1 = self._fresh_tmp()
            self._emit_line(indent, f"double {t1} = {self._emit_expr(args[1], indent)};")
            res = self._fresh_tmp()
            self._emit_line(indent, f"double {res} = jn_pow({t0}, {t1});")
            return res
        # v0.5 game runtime primitives.
        if name == "game_open_window":
            tw = self._fresh_tmp()
            self._emit_line(indent, f"int32_t {tw} = {self._emit_expr(args[0], indent)};")
            th = self._fresh_tmp()
            self._emit_line(indent, f"int32_t {th} = {self._emit_expr(args[1], indent)};")
            tt = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{tt} = {self._emit_expr(args[2], indent)};")
            self._emit_line(indent, f"jn_game_open_window({tw}, {th}, {tt});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){tt});")
            return ""
        if name == "game_set_fps":
            self._emit_line(indent, f"jn_game_set_fps({self._emit_expr(args[0], indent)});")
            return ""
        if name == "game_should_close":
            res = self._fresh_tmp()
            self._emit_line(indent, f"bool {res} = jn_game_should_close();")
            return res
        if name in ("game_close_window", "game_begin_draw", "game_end_draw", "game_init_audio", "game_close_audio"):
            self._emit_line(indent, f"jn_{name}();")
            return ""
        if name == "game_delta_time":
            res = self._fresh_tmp()
            self._emit_line(indent, f"float {res} = jn_game_delta_time();")
            return res
        if name == "game_clear":
            tmps = []
            for a in args:
                t = self._fresh_tmp()
                self._emit_line(indent, f"uint8_t {t} = {self._emit_expr(a, indent)};")
                tmps.append(t)
            self._emit_line(indent, f"jn_game_clear({', '.join(tmps)});")
            return ""
        if name == "game_draw_rect":
            tmps = []
            for i, a in enumerate(args):
                t = self._fresh_tmp()
                ct = "int32_t" if i < 4 else "uint8_t"
                self._emit_line(indent, f"{ct} {t} = {self._emit_expr(a, indent)};")
                tmps.append(t)
            self._emit_line(indent, f"jn_game_draw_rect({', '.join(tmps)});")
            return ""
        if name == "game_draw_circle":
            tmps = []
            for i, a in enumerate(args):
                t = self._fresh_tmp()
                ct = "int32_t" if i < 2 else ("float" if i == 2 else "uint8_t")
                self._emit_line(indent, f"{ct} {t} = {self._emit_expr(a, indent)};")
                tmps.append(t)
            self._emit_line(indent, f"jn_game_draw_circle({', '.join(tmps)});")
            return ""
        if name == "game_draw_text":
            tt = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{tt} = {self._emit_expr(args[0], indent)};")
            self._push_temp_scope()
            self._track_temp(tt, STRING)
            tmps = [tt]
            for i, a in enumerate(args[1:]):
                t = self._fresh_tmp()
                ct = "int32_t" if i < 3 else "uint8_t"
                self._emit_line(indent, f"{ct} {t} = {self._emit_expr(a, indent)};")
                tmps.append(t)
            self._emit_line(indent, f"jn_game_draw_text({', '.join(tmps)});")
            self._pop_temp_scope(indent, release=True)
            return ""
        if name in ("game_load_texture", "game_load_sound"):
            assert isinstance(expr_t, ResultTypeVal)
            w = self._ensure_res(expr_t)
            t0 = self._fresh_tmp()
            self._emit_line(indent, f"JnString *{t0} = {self._emit_expr(args[0], indent)};")
            ok_v = self._fresh_tmp()
            err_v = self._fresh_tmp()
            flag = self._fresh_tmp()
            self._emit_line(indent, f"int32_t {ok_v} = -1;")
            self._emit_line(indent, f"JnString *{err_v} = NULL;")
            self._emit_line(indent, f"bool {flag} = jn_{name}({t0}, &{ok_v}, &{err_v});")
            self._emit_line(indent, f"jn_arc_release((JnHeader *){t0});")
            res = self._fresh_tmp()
            self._emit_line(indent, f"{w} {res} = {{ .is_ok = {flag}, .ok_val = {ok_v}, .err_val = {err_v} }};")
            return res
        if name == "game_draw_texture":
            tmps = []
            for a in args:
                t = self._fresh_tmp()
                self._emit_line(indent, f"int32_t {t} = {self._emit_expr(a, indent)};")
                tmps.append(t)
            self._emit_line(indent, f"jn_game_draw_texture({', '.join(tmps)});")
            return ""
        if name in ("game_unload_texture", "game_play_sound", "game_unload_sound"):
            self._emit_line(indent, f"jn_{name}({self._emit_expr(args[0], indent)});")
            return ""
        if name in ("game_key_down", "game_key_pressed", "game_mouse_pressed"):
            res = self._fresh_tmp()
            self._emit_line(indent, f"bool {res} = jn_{name}({self._emit_expr(args[0], indent)});")
            return res
        if name in ("game_mouse_x", "game_mouse_y"):
            res = self._fresh_tmp()
            self._emit_line(indent, f"int32_t {res} = jn_{name}();")
            return res

        # Closure variable call.
        if name not in self.check.functions:
            c_var = self._user_name(name)
            w_tmp = self._fresh_tmp()
            ctype = self.check.closure_call_types[id(expr)]
            wname = self._ensure_fn_type(ctype)
            self._push_temp_scope()
            arg_tmps: List[Tuple[str, TypeVal]] = []
            for expected_t, arg in zip(ctype.params, args):
                got_t = self.check.expr_types[id(arg)]
                code = self._emit_expr(arg, indent)
                code = self._coerce_value(code, got_t, expected_t, indent)
                t = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(expected_t)} {t} = {code};")
                self._track_temp(t, expected_t)
                arg_tmps.append((t, expected_t))
            self._emit_line(indent, f"{wname} {w_tmp} = {c_var};")
            self._emit_line(indent, f"{wname}_retain(&{w_tmp});")
            call_args = ", ".join([f"{w_tmp}.env"] + [t for t, _ in arg_tmps])
            res_tmp = ""
            if expr_t == UNIT:
                self._emit_line(indent, f"{w_tmp}.call({call_args});")
            else:
                res_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(expr_t)} {res_tmp} = {w_tmp}.call({call_args});")
            self._emit_line(indent, f"{wname}_release(&{w_tmp});")
            self._pop_temp_scope(indent, release=True)
            return res_tmp

        # Extern C function call (un-prefixed, wrapped inside unsafe { ... }).
        sig = self.check.functions[name]
        if sig.is_extern:
            self._push_temp_scope()
            ext_args: List[str] = []
            for (_, expected_t), arg in zip(sig.params, args):
                got_t = self.check.expr_types[id(arg)]
                code = self._emit_expr(arg, indent)
                code = self._coerce_value(code, got_t, expected_t, indent)
                tmp = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(expected_t)} {tmp} = {code};")
                self._track_temp(tmp, expected_t)
                ext_args.append(f"jn_string_cstr({tmp})" if expected_t == STRING else tmp)
            arg_list_c = ", ".join(ext_args)
            res_tmp = ""
            if sig.return_type == UNIT:
                self._emit_line(indent, f"{sig.name}({arg_list_c});")
            elif sig.return_type == STRING:
                raw_tmp = self._fresh_tmp()
                res_tmp = self._fresh_tmp()
                self._emit_line(indent, f"const char *{raw_tmp} = {sig.name}({arg_list_c});")
                self._emit_line(indent, f"JnString *{res_tmp} = jn_string_from_cstr({raw_tmp} != NULL ? {raw_tmp} : \"\");")
            else:
                res_tmp = self._fresh_tmp()
                self._emit_line(indent, f"{self._c_type(sig.return_type)} {res_tmp} = {sig.name}({arg_list_c});")
            self._pop_temp_scope(indent, release=True)
            return res_tmp

        # Regular free function call.
        self._push_temp_scope()
        arg_tmps = []
        for (_, expected_t), arg in zip(sig.params, args):
            got_t = self.check.expr_types[id(arg)]
            code = self._emit_expr(arg, indent)
            code = self._coerce_value(code, got_t, expected_t, indent)
            tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(expected_t)} {tmp} = {code};")
            self._track_temp(tmp, expected_t)
            arg_tmps.append((tmp, expected_t))
        arg_list_c = ", ".join(t for t, _ in arg_tmps)
        res_tmp = ""
        if sig.return_type == UNIT:
            self._emit_line(indent, f"{self._user_fn_name(name)}({arg_list_c});")
        else:
            res_tmp = self._fresh_tmp()
            self._emit_line(indent, f"{self._c_type(sig.return_type)} {res_tmp} = {self._user_fn_name(name)}({arg_list_c});")
        self._pop_temp_scope(indent, release=True)
        return res_tmp
