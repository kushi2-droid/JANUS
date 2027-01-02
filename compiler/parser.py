"""Recursive-descent parser for JANUS v0.3."""

from typing import List, Optional, Tuple, Union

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
    FieldDecl,
    FloatLit,
    FnDecl,
    FnType,
    ForStmt,
    GenericCall,
    GenericType,
    IfStmt,
    ImplBlock,
    ImportDecl,
    IndexAccess,
    IntLit,
    InterfaceDecl,
    InterpString,
    LetStmt,
    ListLit,
    ListType,
    MatchArm,
    MatchExpr,
    MethodCall,
    MethodSigDecl,
    NoneLit,
    OptionalType,
    Param,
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
    VariantDecl,
    WeakType,
    WhileStmt,
)
from compiler.diagnostics import JanusError
from compiler.lexer import Token

INT64_MAX = (1 << 63) - 1
INT64_MIN_MAG = 1 << 63
MAX_EXPR_DEPTH = 64
MAX_BLOCK_DEPTH = 64
MAX_TYPE_DEPTH = 64


class Parser:
    """Parses a token stream into a JANUS v0.3 Program AST."""

    def __init__(self, tokens: List[Token]) -> None:
        self.tokens = tokens
        self.pos = 0
        self.delim_depth = 0
        self.expr_depth = 0
        self.block_depth = 0
        self.type_depth = 0
        self.if_branch_depth = 0
        self.allow_struct_lit = True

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
        if tok.kind == "ELSE" and self.if_branch_depth > 0:
            return
        raise JanusError(
            tok.file,
            tok.line,
            tok.column,
            f"expected newline after statement, found '{tok.value or tok.kind}'",
            "put each statement on its own line",
        )

    def parse(self) -> Program:
        start_tok = self._current()
        self._skip_newlines()
        structs: List[StructDecl] = []
        enums: List[EnumDecl] = []
        interfaces: List[InterfaceDecl] = []
        impls: List[ImplBlock] = []
        functions: List[FnDecl] = []
        imports: List[ImportDecl] = []
        extern_fns: List[ExternFnDecl] = []

        if self._current().kind == "EOF":
            raise JanusError(
                start_tok.file,
                start_tok.line,
                start_tok.column,
                "expected 'fn main() { ... }'",
                "start your program with 'fn main() {'",
            )

        while self._current().kind != "EOF":
            tok = self._current()
            if tok.kind == "IMPORT":
                imports.append(self._parse_import_decl())
            elif tok.kind == "EXTERN":
                extern_fns.append(self._parse_extern_fn_decl())
            elif tok.kind == "FN":
                functions.append(self._parse_fn_decl())
            elif tok.kind == "STRUCT":
                structs.append(self._parse_struct_decl())
            elif tok.kind == "ENUM":
                enums.append(self._parse_enum_decl())
            elif tok.kind == "INTERFACE":
                interfaces.append(self._parse_interface_decl())
            elif tok.kind == "IMPL":
                impls.append(self._parse_impl_block())
            else:
                raise JanusError(
                    tok.file,
                    tok.line,
                    tok.column,
                    f"expected top-level declaration, found '{tok.value or tok.kind}'",
                    "use 'import', 'fn', 'struct', 'enum', 'interface', or 'impl' at top level",
                )
            self._skip_newlines()

        return Program(
            structs=structs,
            functions=functions,
            enums=enums,
            interfaces=interfaces,
            impls=impls,
            imports=imports,
            extern_fns=extern_fns,
            file=start_tok.file,
            line=start_tok.line,
            column=start_tok.column,
        )

    def _parse_extern_fn_decl(self) -> ExternFnDecl:
        kw = self._expect("EXTERN", "expected 'extern'")
        self._expect("FN", "expected 'fn' after 'extern'", "write 'extern fn name(...) -> Ret'")
        name_tok = self._expect("IDENT", "expected function name after 'extern fn'")
        params, _, _ = self._parse_param_list(allow_self=False)
        ret_type: Optional[TypeNode] = None
        if self._current().kind == "ARROW":
            self._advance()
            ret_type = self._parse_type()
        self._expect_stmt_end()
        return ExternFnDecl(
            name=name_tok.value,
            params=params,
            return_type=ret_type,
            file=kw.file,
            line=kw.line,
            column=kw.column,
        )

    def _parse_import_decl(self) -> ImportDecl:
        kw = self._expect("IMPORT", "expected 'import'")
        path_tok = self._expect(
            "STRING",
            "expected string path after 'import'",
            'write \'import "strings"\' or \'import "./helpers.jn"\'',
        )
        alias: Optional[str] = None
        if self._current().kind == "AS":
            self._advance()
            alias_tok = self._expect("IDENT", "expected alias name after 'as'", 'write \'import "strings" as s\'')
            alias = alias_tok.value
        self._expect_stmt_end()
        return ImportDecl(path=path_tok.value, alias=alias, file=kw.file, line=kw.line, column=kw.column)

    def _parse_type_params(self) -> List[str]:
        if self._current().kind != "LT":
            return []
        self._advance()
        params: List[str] = []
        while True:
            tok = self._expect("IDENT", "expected generic type parameter name", "write '<T>' or '<K, V>'")
            params.append(tok.value)
            if self._current().kind == "COMMA":
                self._advance()
                continue
            break
        self._expect("GT", "expected '>' after generic type parameters", "close '<...>' with '>'")
        return params

    def _parse_type_args(self) -> List[TypeNode]:
        self._expect("LT", "expected '<'")
        args: List[TypeNode] = []
        while True:
            args.append(self._parse_type())
            if self._current().kind == "COMMA":
                self._advance()
                continue
            break
        self._expect("GT", "expected '>' after type arguments", "close '<...>' with '>'")
        return args

    def _parse_type(self) -> TypeNode:
        self.type_depth += 1
        try:
            tok = self._current()
            if self.type_depth > MAX_TYPE_DEPTH:
                raise JanusError(
                    tok.file,
                    tok.line,
                    tok.column,
                    f"type nesting exceeds maximum depth ({MAX_TYPE_DEPTH})",
                    "simplify the nested type or introduce a struct/enum alias",
                )
            base: TypeNode
            if tok.kind == "WEAK":
                self._advance()
                target = self._parse_type()
                return WeakType(target=target, file=tok.file, line=tok.line, column=tok.column)
            if tok.kind == "FN":
                self._advance()
                self._expect("LPAREN", "expected '(' in function type", "write 'fn(i64) -> bool'")
                params: List[TypeNode] = []
                if self._current().kind != "RPAREN":
                    while True:
                        params.append(self._parse_type())
                        if self._current().kind == "COMMA":
                            self._advance()
                            if self._current().kind == "RPAREN":
                                break
                            continue
                        break
                self._expect("RPAREN", "expected ')' in function type")
                ret: Optional[TypeNode] = None
                if self._current().kind == "ARROW":
                    self._advance()
                    ret = self._parse_type()
                base = FnType(params=params, return_type=ret, file=tok.file, line=tok.line, column=tok.column)
            elif tok.kind == "LBRACKET":
                self._advance()
                elem = self._parse_type()
                self._expect("RBRACKET", "expected ']' to close list type", "write list types like '[i64]'")
                base = ListType(elem=elem, file=tok.file, line=tok.line, column=tok.column)
            elif tok.kind == "IDENT":
                self._advance()
                tname = tok.value
                if self._current().kind == "DOT":
                    self._advance()
                    sub_tok = self._expect("IDENT", "expected type name after '.'", "write 'module.Type'")
                    tname = f"{tname}.{sub_tok.value}"
                if self._current().kind == "LT":
                    targs = self._parse_type_args()
                    base = GenericType(name=tname, args=targs, file=tok.file, line=tok.line, column=tok.column)
                else:
                    base = SimpleType(name=tname, file=tok.file, line=tok.line, column=tok.column)
            else:
                raise JanusError(
                    tok.file,
                    tok.line,
                    tok.column,
                    f"expected type name, found '{tok.value or tok.kind}'",
                    "use 'i64', 'f64', 'char', 'bool', 'String', '[T]', 'T?', 'Result<T, E>', 'Map<K, V>', 'Set<T>', or a user type",
                )

            opt_depth = 0
            while self._current().kind == "QUESTION":
                opt_depth += 1
                q = self._advance()
                if self.type_depth + opt_depth > MAX_TYPE_DEPTH:
                    raise JanusError(
                        q.file,
                        q.line,
                        q.column,
                        f"type nesting exceeds maximum depth ({MAX_TYPE_DEPTH})",
                        "simplify the nested optional type",
                    )
                base = OptionalType(inner=base, file=q.file, line=q.line, column=q.column)
            return base
        finally:
            self.type_depth -= 1

    def _parse_struct_decl(self) -> StructDecl:
        kw = self._expect("STRUCT", "expected 'struct'")
        name_tok = self._expect("IDENT", "expected struct name after 'struct'", "give the struct a valid name")
        tparams = self._parse_type_params()
        self._expect("LBRACE", "expected '{' after struct name", "add '{' to start the struct body")
        self._skip_newlines()
        fields: List[FieldDecl] = []
        while self._current().kind != "RBRACE":
            if self._current().kind == "EOF":
                raise JanusError(
                    self._current().file,
                    self._current().line,
                    self._current().column,
                    f"unclosed struct '{name_tok.value}': expected '}}'",
                    "add a matching '}'",
                )
            is_weak = False
            field_start = self._current()
            if self._current().kind == "WEAK":
                is_weak = True
                self._advance()
            fname_tok = self._expect("IDENT", "expected field name in struct", "write 'field: Type'")
            self._expect("COLON", "expected ':' after field name", "write 'field: Type'")
            ftype = self._parse_type()
            self._expect_stmt_end()
            fields.append(
                FieldDecl(
                    name=fname_tok.value,
                    type_node=ftype,
                    is_weak=is_weak,
                    file=field_start.file,
                    line=field_start.line,
                    column=field_start.column,
                )
            )
            self._skip_newlines()
        self._advance()
        return StructDecl(name=name_tok.value, fields=fields, type_params=tparams, file=kw.file, line=kw.line, column=kw.column)

    def _parse_enum_decl(self) -> EnumDecl:
        kw = self._expect("ENUM", "expected 'enum'")
        name_tok = self._expect("IDENT", "expected enum name after 'enum'", "give the enum a valid name")
        tparams = self._parse_type_params()
        self._expect("LBRACE", "expected '{' after enum name")
        self._skip_newlines()
        variants: List[VariantDecl] = []
        while self._current().kind != "RBRACE":
            if self._current().kind == "EOF":
                raise JanusError(self._current().file, self._current().line, self._current().column, f"unclosed enum '{name_tok.value}'")
            vname = self._expect("IDENT", "expected variant name in enum")
            vfields: List[TypeNode] = []
            if self._current().kind == "LPAREN":
                self._advance()
                self._skip_newlines()
                if self._current().kind != "RPAREN":
                    while True:
                        vfields.append(self._parse_type())
                        self._skip_newlines()
                        if self._current().kind == "COMMA":
                            self._advance()
                            self._skip_newlines()
                            if self._current().kind == "RPAREN":
                                break
                            continue
                        break
                self._expect("RPAREN", "expected ')' after variant fields")
            if self._current().kind == "COMMA":
                self._advance()
                self._skip_newlines()
            else:
                self._expect_stmt_end()
            variants.append(VariantDecl(vname.value, vfields, vname.file, vname.line, vname.column))
            self._skip_newlines()
        self._advance()
        return EnumDecl(name=name_tok.value, variants=variants, type_params=tparams, file=kw.file, line=kw.line, column=kw.column)

    def _parse_interface_decl(self) -> InterfaceDecl:
        kw = self._expect("INTERFACE", "expected 'interface'")
        name_tok = self._expect("IDENT", "expected interface name")
        self._expect("LBRACE", "expected '{' after interface name")
        self._skip_newlines()
        methods: List[MethodSigDecl] = []
        while self._current().kind != "RBRACE":
            fn_tok = self._expect("FN", "expected 'fn' in interface")
            mname = self._expect("IDENT", "expected method name")
            params, has_self, self_mut = self._parse_param_list(allow_self=True)
            ret: Optional[TypeNode] = None
            if self._current().kind == "ARROW":
                self._advance()
                ret = self._parse_type()
            self._expect_stmt_end()
            methods.append(MethodSigDecl(mname.value, params, ret, has_self, self_mut, fn_tok.file, fn_tok.line, fn_tok.column))
            self._skip_newlines()
        self._advance()
        return InterfaceDecl(name_tok.value, methods, kw.file, kw.line, kw.column)

    def _parse_impl_block(self) -> ImplBlock:
        kw = self._expect("IMPL", "expected 'impl'")
        first = self._expect("IDENT", "expected type or interface name after 'impl'")
        iface_name: Optional[str] = None
        target_name = first.value
        if self._current().kind == "FOR":
            self._advance()
            iface_name = first.value
            target_tok = self._expect("IDENT", "expected type name after 'for'")
            target_name = target_tok.value
        self._expect("LBRACE", "expected '{' after impl header")
        self._skip_newlines()
        methods: List[FnDecl] = []
        while self._current().kind != "RBRACE":
            methods.append(self._parse_fn_decl(allow_self=True))
            self._skip_newlines()
        self._advance()
        return ImplBlock(iface_name, target_name, methods, kw.file, kw.line, kw.column)

    def _parse_param_list(self, allow_self: bool = False) -> Tuple[List[Param], bool, bool]:
        self._expect("LPAREN", "expected '(' for parameter list")
        params: List[Param] = []
        has_self = False
        self_mut = False
        self.delim_depth += 1
        try:
            self._skip_newlines()
            if self._current().kind != "RPAREN":
                first = True
                while True:
                    if first and allow_self:
                        if self._current().kind == "MUT" and self._peek().kind == "SELF":
                            self._advance()
                            self._advance()
                            has_self = True
                            self_mut = True
                            first = False
                            self._skip_newlines()
                            if self._current().kind == "COMMA":
                                self._advance()
                                self._skip_newlines()
                                if self._current().kind == "RPAREN":
                                    break
                                continue
                            break
                        if self._current().kind == "SELF":
                            self._advance()
                            has_self = True
                            first = False
                            self._skip_newlines()
                            if self._current().kind == "COMMA":
                                self._advance()
                                self._skip_newlines()
                                if self._current().kind == "RPAREN":
                                    break
                                continue
                            break
                    first = False
                    pname = self._expect("IDENT", "expected parameter name", "write 'name: Type'")
                    self._expect("COLON", "expected ':' after parameter name", "write 'name: Type'")
                    ptype = self._parse_type()
                    params.append(Param(pname.value, ptype, pname.file, pname.line, pname.column))
                    self._skip_newlines()
                    if self._current().kind == "COMMA":
                        self._advance()
                        self._skip_newlines()
                        if self._current().kind == "RPAREN":
                            break
                        continue
                    break
            self._expect("RPAREN", "expected ')' after parameter list", "add a matching ')'")
        finally:
            self.delim_depth -= 1
        return params, has_self, self_mut

    def _parse_fn_decl(self, allow_self: bool = False) -> FnDecl:
        fn_tok = self._expect("FN", "expected 'fn'")
        name_tok = self._expect("IDENT", "expected function name after 'fn'", "give the function a valid name")
        tparams = self._parse_type_params()
        params, has_self, self_mut = self._parse_param_list(allow_self=allow_self)
        return_type: Optional[TypeNode] = None
        if self._current().kind == "ARROW":
            self._advance()
            return_type = self._parse_type()
        body = self._parse_block()
        return FnDecl(
            name=name_tok.value,
            params=params,
            return_type=return_type,
            body=body,
            type_params=tparams,
            has_self=has_self,
            self_mutable=self_mut,
            file=fn_tok.file,
            line=fn_tok.line,
            column=fn_tok.column,
        )

    def _parse_block(self) -> Block:
        lbrace = self._expect("LBRACE", "expected '{' to start block", "add '{' before the block body")
        self.block_depth += 1
        saved_if_depth = self.if_branch_depth
        self.if_branch_depth = 0
        try:
            if self.block_depth > MAX_BLOCK_DEPTH:
                raise JanusError(
                    lbrace.file,
                    lbrace.line,
                    lbrace.column,
                    f"block nesting exceeds maximum depth ({MAX_BLOCK_DEPTH})",
                    "extract inner blocks into helper functions",
                )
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
            self._advance()
            return Block(statements=stmts, file=lbrace.file, line=lbrace.line, column=lbrace.column)
        finally:
            self.if_branch_depth = saved_if_depth
            self.block_depth -= 1

    def _parse_statement(self) -> Stmt:
        tok = self._current()
        if tok.kind == "LET":
            return self._parse_let()
        if tok.kind == "IF":
            return self._parse_if()
        if tok.kind == "WHILE":
            return self._parse_while()
        if tok.kind == "FOR":
            return self._parse_for()
        if tok.kind == "BREAK":
            self._advance()
            self._expect_stmt_end()
            return BreakStmt(tok.file, tok.line, tok.column)
        if tok.kind == "CONTINUE":
            self._advance()
            self._expect_stmt_end()
            return ContinueStmt(tok.file, tok.line, tok.column)
        if tok.kind == "RETURN":
            return self._parse_return()
        if tok.kind == "UNSAFE":
            utok = self._advance()
            return UnsafeBlock(body=self._parse_block(), file=utok.file, line=utok.line, column=utok.column)
        if tok.kind == "ELSE":
            raise JanusError(
                tok.file,
                tok.line,
                tok.column,
                "'else' must follow '}' on the same line",
                "write '} else {' on the same line",
            )

        expr = self._parse_expr(allow_struct_lit=True)
        if self._current().kind == "EQ":
            if not isinstance(expr, (VarRef, FieldAccess, IndexAccess)):
                eq_tok = self._current()
                raise JanusError(
                    eq_tok.file,
                    eq_tok.line,
                    eq_tok.column,
                    "invalid assignment target",
                    "assign to a variable, struct field, or list index",
                )
            self._advance()
            value = self._parse_expr(allow_struct_lit=True)
            self._expect_stmt_end()
            return AssignStmt(target=expr, value=value, file=tok.file, line=tok.line, column=tok.column)
        self._expect_stmt_end()
        return ExprStmt(expr=expr, file=tok.file, line=tok.line, column=tok.column)

    def _parse_let(self) -> LetStmt:
        let_tok = self._advance()
        mutable = False
        if self._current().kind == "MUT":
            mutable = True
            self._advance()
        name_tok = self._expect("IDENT", "expected variable name after 'let'", "provide a valid identifier name")
        type_ann: Optional[TypeNode] = None
        if self._current().kind == "COLON":
            self._advance()
            type_ann = self._parse_type()
        self._expect("EQ", "expected '=' in let binding", "initialize the variable with '= <value>'")
        value = self._parse_expr(allow_struct_lit=True)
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

    def _parse_return(self) -> ReturnStmt:
        ret_tok = self._advance()
        if self._current().kind in ("NEWLINE", "RBRACE") or (
            self._current().kind == "ELSE" and self.if_branch_depth > 0
        ):
            self._expect_stmt_end()
            return ReturnStmt(value=None, file=ret_tok.file, line=ret_tok.line, column=ret_tok.column)
        val = self._parse_expr(allow_struct_lit=True)
        self._expect_stmt_end()
        return ReturnStmt(value=val, file=ret_tok.file, line=ret_tok.line, column=ret_tok.column)

    def _parse_if_branch(self, allow_else_end: bool, branch_label: str) -> Tuple[Block, bool]:
        if self._current().kind == "LBRACE":
            return self._parse_block(), True
        # Allow multi-line single-statement bodies after 'if cond' / 'else'.
        self._skip_newlines()
        tok = self._current()
        if tok.kind == "LBRACE":
            return self._parse_block(), True
        if tok.kind in ("RBRACE", "EOF"):
            raise JanusError(
                tok.file,
                tok.line,
                tok.column,
                f"expected statement or '{{' for '{branch_label}' branch",
                "add a single statement or a '{ ... }' block",
            )
        if tok.kind == "ELSE":
            raise JanusError(
                tok.file,
                tok.line,
                tok.column,
                f"expected statement for '{branch_label}' branch, found 'else'",
                "add a statement or '{ ... }' block before 'else'",
            )
        self.block_depth += 1
        if allow_else_end:
            self.if_branch_depth += 1
        try:
            if self.block_depth > MAX_BLOCK_DEPTH:
                raise JanusError(
                    tok.file,
                    tok.line,
                    tok.column,
                    f"block nesting exceeds maximum depth ({MAX_BLOCK_DEPTH})",
                    "extract inner blocks into helper functions",
                )
            stmt = self._parse_statement()
            return Block(statements=[stmt], file=stmt.file, line=stmt.line, column=stmt.column), False
        finally:
            if allow_else_end:
                self.if_branch_depth -= 1
            self.block_depth -= 1

    def _parse_if(self) -> IfStmt:
        if_tok = self._advance()
        cond = self._parse_expr(allow_struct_lit=False)
        block, _ = self._parse_if_branch(allow_else_end=True, branch_label="if")
        branches: List[Tuple[Expr, Block]] = [(cond, block)]
        else_block: Optional[Block] = None

        while self._current().kind == "ELSE":
            self._advance()
            if self._current().kind == "IF":
                self._advance()
                elif_cond = self._parse_expr(allow_struct_lit=False)
                elif_block, _ = self._parse_if_branch(allow_else_end=True, branch_label="else if")
                branches.append((elif_cond, elif_block))
            else:
                else_block, _ = self._parse_if_branch(allow_else_end=self.if_branch_depth > 0, branch_label="else")
                break

        return IfStmt(branches=branches, else_block=else_block, file=if_tok.file, line=if_tok.line, column=if_tok.column)

    def _parse_while(self) -> WhileStmt:
        while_tok = self._advance()
        cond = self._parse_expr(allow_struct_lit=False)
        body = self._parse_block()
        return WhileStmt(condition=cond, body=body, file=while_tok.file, line=while_tok.line, column=while_tok.column)

    def _parse_for(self) -> ForStmt:
        for_tok = self._advance()
        var_tok = self._expect("IDENT", "expected loop variable name after 'for'", "write 'for i in 0..10 {'")
        self._expect("IN", "expected 'in' after loop variable", "write 'for i in start..end {' or 'for x in list {'")
        start_or_iter = self._parse_expr(allow_struct_lit=False)
        end_expr: Optional[Expr] = None
        if self._current().kind == "DOTDOT":
            self._advance()
            end_expr = self._parse_expr(allow_struct_lit=False)
        body = self._parse_block()
        return ForStmt(
            var_name=var_tok.value,
            start_or_iter=start_or_iter,
            end_expr=end_expr,
            body=body,
            file=for_tok.file,
            line=for_tok.line,
            column=for_tok.column,
        )

    def _parse_match(self) -> MatchExpr:
        kw = self._expect("MATCH", "expected 'match'")
        subject = self._parse_expr(allow_struct_lit=False)
        self._expect("LBRACE", "expected '{' after match subject")
        self._skip_newlines()
        arms: List[MatchArm] = []
        while self._current().kind != "RBRACE":
            if self._current().kind == "EOF":
                raise JanusError(self._current().file, self._current().line, self._current().column, "unclosed match expression")
            arm_tok = self._current()
            kind = ""
            enum_name: Optional[str] = None
            variant: Optional[str] = None
            bindings: List[str] = []

            if arm_tok.kind == "IDENT" and arm_tok.value == "_":
                self._advance()
                kind = "wildcard"
            elif arm_tok.kind == "NONE":
                self._advance()
                kind = "none"
            elif arm_tok.kind in ("SOME", "OK", "ERR"):
                kind = arm_tok.kind.lower()
                self._advance()
                self._expect("LPAREN", f"expected '(' after '{kind}'")
                btok = self._expect("IDENT", f"expected binding name in '{kind}(...)'")
                bindings.append(btok.value)
                self._expect("RPAREN", f"expected ')' after '{kind}({btok.value}'")
            elif arm_tok.kind == "IDENT" and self._peek().kind == "DOT":
                first = self._advance().value
                self._advance()  # consume '.'
                second = self._expect("IDENT", "expected variant or enum name after '.'").value
                if self._current().kind == "DOT":
                    self._advance()  # consume second '.'
                    enum_name = f"{first}.{second}"
                    variant = self._expect("IDENT", "expected variant name after '.'").value
                else:
                    enum_name = first
                    variant = second
                kind = "enum"
                if self._current().kind == "LPAREN":
                    self._advance()
                    if self._current().kind != "RPAREN":
                        while True:
                            btok = self._expect("IDENT", "expected binding name in variant pattern")
                            bindings.append(btok.value)
                            if self._current().kind == "COMMA":
                                self._advance()
                                continue
                            break
                    self._expect("RPAREN", "expected ')' after variant bindings")
            else:
                raise JanusError(
                    arm_tok.file,
                    arm_tok.line,
                    arm_tok.column,
                    f"invalid match pattern '{arm_tok.value or arm_tok.kind}'",
                    "use 'Enum.Variant(...)', 'some(v)', 'none', 'ok(v)', 'err(e)', or '_'",
                )

            self._expect("FATARROW", "expected '=>' after match pattern", "write 'pattern => expr'")
            if self._current().kind == "LBRACE":
                body: Union[Expr, Block] = self._parse_block()
            else:
                body = self._parse_expr(allow_struct_lit=True)
            arms.append(MatchArm(kind, enum_name, variant, bindings, body, arm_tok.file, arm_tok.line, arm_tok.column))

            if self._current().kind == "COMMA":
                self._advance()
            self._skip_newlines()
        self._advance()
        return MatchExpr(subject=subject, arms=arms, file=kw.file, line=kw.line, column=kw.column)

    def _parse_closure(self) -> ClosureExpr:
        pipe = self._expect("PIPE", "expected '|'")
        params: List[Param] = []
        if self._current().kind != "PIPE":
            while True:
                pname = self._expect("IDENT", "expected closure parameter name")
                self._expect("COLON", "expected ':' after closure parameter name", "write '|x: i64| x * 2'")
                ptype = self._parse_type()
                params.append(Param(pname.value, ptype, pname.file, pname.line, pname.column))
                if self._current().kind == "COMMA":
                    self._advance()
                    continue
                break
        self._expect("PIPE", "expected '|' to close closure parameters")
        ret: Optional[TypeNode] = None
        if self._current().kind == "ARROW":
            self._advance()
            ret = self._parse_type()
        if self._current().kind == "LBRACE":
            body: Union[Expr, Block] = self._parse_block()
        else:
            body = self._parse_expr(allow_struct_lit=True)
        return ClosureExpr(params=params, return_type=ret, body=body, file=pipe.file, line=pipe.line, column=pipe.column)

    def _parse_expr(self, allow_struct_lit: Optional[bool] = None) -> Expr:
        self.expr_depth += 1
        if self.expr_depth > MAX_EXPR_DEPTH:
            tok = self._current()
            raise JanusError(
                tok.file,
                tok.line,
                tok.column,
                f"expression nesting exceeds maximum depth ({MAX_EXPR_DEPTH})",
                "flatten the expression or break it into intermediate 'let' bindings",
            )
        prev = self.allow_struct_lit
        if allow_struct_lit is not None:
            self.allow_struct_lit = allow_struct_lit
        try:
            return self._parse_or()
        finally:
            self.allow_struct_lit = prev
            self.expr_depth -= 1

    def _parse_or(self) -> Expr:
        expr = self._parse_and()
        while self._current().kind == "OR":
            op_tok = self._advance()
            right = self._parse_and()
            expr = BinaryOp("or", expr, right, op_tok.file, op_tok.line, op_tok.column)
        return expr

    def _parse_and(self) -> Expr:
        expr = self._parse_not()
        while self._current().kind == "AND":
            op_tok = self._advance()
            right = self._parse_not()
            expr = BinaryOp("and", expr, right, op_tok.file, op_tok.line, op_tok.column)
        return expr

    def _parse_not(self) -> Expr:
        if self._current().kind == "NOT":
            op_tok = self._advance()
            operand = self._parse_not()
            return UnaryOp("not", operand, op_tok.file, op_tok.line, op_tok.column)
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
            if self._current().kind == "INT" and self._current().value == str(INT64_MIN_MAG):
                self._advance()
                return IntLit(-INT64_MIN_MAG, tok.file, tok.line, tok.column)
            operand = self._parse_unary()
            return UnaryOp("-", operand, tok.file, tok.line, tok.column)
        if tok.kind == "PLUS":
            raise JanusError(tok.file, tok.line, tok.column, "unary '+' is not supported", "remove the leading '+'")
        return self._parse_postfix()

    def _parse_postfix(self) -> Expr:
        expr = self._parse_primary()
        while True:
            tok = self._current()
            if tok.kind == "DOT":
                self._advance()
                field_tok = self._expect("IDENT", "expected field or method name after '.'", "write 'obj.field' or 'obj.method()'")
                if isinstance(expr, VarRef) and self._looks_like_generic_args(("LPAREN",)):
                    targs = self._parse_type_args()
                    args = self._parse_arg_list()
                    expr = GenericCall(
                        name=f"{expr.name}.{field_tok.value}",
                        type_args=targs,
                        args=args,
                        file=field_tok.file,
                        line=field_tok.line,
                        column=field_tok.column,
                    )
                elif isinstance(expr, VarRef) and self.allow_struct_lit and self._looks_like_generic_args(("LBRACE",)):
                    targs = self._parse_type_args()
                    qual = Token("IDENT", f"{expr.name}.{field_tok.value}", field_tok.file, field_tok.line, field_tok.column)
                    expr = self._parse_struct_lit(qual, type_args=targs)
                elif isinstance(expr, VarRef) and self.allow_struct_lit and self._current().kind == "LBRACE":
                    qual = Token("IDENT", f"{expr.name}.{field_tok.value}", field_tok.file, field_tok.line, field_tok.column)
                    expr = self._parse_struct_lit(qual)
                elif self._current().kind == "LPAREN":
                    args = self._parse_arg_list()
                    expr = MethodCall(expr, field_tok.value, args, field_tok.file, field_tok.line, field_tok.column)
                else:
                    expr = FieldAccess(expr, field_tok.value, field_tok.file, field_tok.line, field_tok.column)
            elif tok.kind == "LBRACKET":
                self._advance()
                self.delim_depth += 1
                try:
                    self._skip_newlines()
                    index = self._parse_expr(allow_struct_lit=True)
                    self._skip_newlines()
                    self._expect("RBRACKET", "expected ']' to close index expression", "add a matching ']'")
                finally:
                    self.delim_depth -= 1
                expr = IndexAccess(expr, index, tok.file, tok.line, tok.column)
            elif tok.kind == "QUESTION":
                self._advance()
                expr = TryOp(expr, tok.file, tok.line, tok.column)
            else:
                break
        return expr

    def _looks_like_generic_args(self, follow_kinds: Tuple[str, ...]) -> bool:
        """Distinguish 'f<T>(...)' / 'Box<T> {...}' from comparison 'x < y'."""
        if self._current().kind != "LT":
            return False
        depth = 0
        i = self.pos
        while i < len(self.tokens):
            k = self.tokens[i].kind
            if k == "LT":
                depth += 1
            elif k == "GT":
                depth -= 1
                if depth == 0:
                    return i + 1 < len(self.tokens) and self.tokens[i + 1].kind in follow_kinds
            elif k in ("NEWLINE", "EOF", "EQEQ", "NEQ", "LTE", "GTE", "PLUS", "MINUS", "STAR", "SLASH", "PERCENT", "RBRACE", "RPAREN"):
                return False
            i += 1
        return False

    def _looks_like_generic_call(self) -> bool:
        return self._looks_like_generic_args(("LPAREN",))

    def _parse_arg_list(self) -> List[Expr]:
        self._expect("LPAREN", "expected '(' to start call arguments")
        args: List[Expr] = []
        self.delim_depth += 1
        try:
            self._skip_newlines()
            if self._current().kind != "RPAREN":
                while True:
                    args.append(self._parse_expr(allow_struct_lit=True))
                    self._skip_newlines()
                    if self._current().kind == "COMMA":
                        self._advance()
                        self._skip_newlines()
                        if self._current().kind == "RPAREN":
                            break
                        continue
                    break
            self._expect("RPAREN", "expected ')' after call arguments", "add a matching ')'")
        finally:
            self.delim_depth -= 1
        return args

    def _parse_primary(self) -> Expr:
        if self.delim_depth > 0:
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
        if tok.kind == "FLOAT":
            self._advance()
            return FloatLit(float(tok.value), tok.file, tok.line, tok.column)
        if tok.kind == "CHAR":
            self._advance()
            return CharLit(ord(tok.value), tok.file, tok.line, tok.column)
        if tok.kind == "TRUE":
            self._advance()
            return BoolLit(True, tok.file, tok.line, tok.column)
        if tok.kind == "FALSE":
            self._advance()
            return BoolLit(False, tok.file, tok.line, tok.column)
        if tok.kind == "NONE":
            self._advance()
            return NoneLit(tok.file, tok.line, tok.column)
        if tok.kind == "STRING":
            self._advance()
            return StringLit(tok.value, tok.file, tok.line, tok.column)
        if tok.kind == "FSTR_BEGIN":
            return self._parse_interp_string()
        if tok.kind == "LBRACKET":
            return self._parse_list_lit()
        if tok.kind == "MATCH":
            return self._parse_match()
        if tok.kind == "PIPE":
            return self._parse_closure()
        if tok.kind in ("OK", "ERR", "SOME"):
            self._advance()
            if self._current().kind != "LPAREN":
                raise JanusError(tok.file, tok.line, tok.column, f"expected '(' after '{tok.value}'")
            args = self._parse_arg_list()
            return Call(name=tok.value, args=args, file=tok.file, line=tok.line, column=tok.column)
        if tok.kind == "SELF":
            self._advance()
            return VarRef("self", tok.file, tok.line, tok.column)
        if tok.kind == "IDENT":
            self._advance()
            if self._looks_like_generic_call():
                targs = self._parse_type_args()
                args = self._parse_arg_list()
                return GenericCall(name=tok.value, type_args=targs, args=args, file=tok.file, line=tok.line, column=tok.column)
            if self.allow_struct_lit and self._looks_like_generic_args(("LBRACE",)):
                targs = self._parse_type_args()
                return self._parse_struct_lit(tok, type_args=targs)
            if self._current().kind == "LPAREN":
                args = self._parse_arg_list()
                return Call(name=tok.value, args=args, file=tok.file, line=tok.line, column=tok.column)
            if self.allow_struct_lit and self._current().kind == "LBRACE":
                return self._parse_struct_lit(tok)
            return VarRef(tok.value, tok.file, tok.line, tok.column)
        if tok.kind == "LPAREN":
            self._advance()
            self.delim_depth += 1
            try:
                self._skip_newlines()
                expr = self._parse_expr(allow_struct_lit=True)
                self._skip_newlines()
                self._expect("RPAREN", "expected ')' to close grouped expression", "add a matching ')'")
            finally:
                self.delim_depth -= 1
            return expr
        raise JanusError(
            tok.file,
            tok.line,
            tok.column,
            f"expected expression, found '{tok.value or tok.kind}'",
            "provide a literal, variable name, function call, or parenthesized expression",
        )

    def _parse_interp_string(self) -> InterpString:
        begin = self._advance()
        parts: List[Union[str, Expr]] = []
        while self._current().kind != "FSTR_END":
            tok = self._current()
            if tok.kind == "FSTR_TEXT":
                parts.append(tok.value)
                self._advance()
            elif tok.kind == "FSTR_EXPR_START":
                self._advance()
                expr = self._parse_expr(allow_struct_lit=True)
                self._expect("FSTR_EXPR_END", "expected '}' to close interpolated expression", "close '{...}' with '}'")
                parts.append(expr)
            else:
                raise JanusError(tok.file, tok.line, tok.column, "malformed interpolated string", "check '{expr}' syntax inside the string")
        self._advance()
        return InterpString(parts=parts, file=begin.file, line=begin.line, column=begin.column)

    def _parse_list_lit(self) -> ListLit:
        lbracket = self._advance()
        elements: List[Expr] = []
        self.delim_depth += 1
        try:
            self._skip_newlines()
            if self._current().kind != "RBRACKET":
                while True:
                    elements.append(self._parse_expr(allow_struct_lit=True))
                    self._skip_newlines()
                    if self._current().kind == "COMMA":
                        self._advance()
                        self._skip_newlines()
                        if self._current().kind == "RBRACKET":
                            break
                        continue
                    break
            self._expect("RBRACKET", "expected ']' to close list literal", "add a matching ']'")
        finally:
            self.delim_depth -= 1
        return ListLit(elements=elements, file=lbracket.file, line=lbracket.line, column=lbracket.column)

    def _parse_struct_lit(self, name_tok: Token, type_args: Optional[List[TypeNode]] = None) -> StructLit:
        self._expect("LBRACE", f"expected '{{' to start '{name_tok.value}' struct literal")
        fields: List[Tuple[str, Expr]] = []
        self.delim_depth += 1
        try:
            self._skip_newlines()
            if self._current().kind != "RBRACE":
                while True:
                    fname_tok = self._expect("IDENT", "expected field name in struct literal", "write 'field: value'")
                    self._expect("COLON", "expected ':' after field name in struct literal", "write 'field: value'")
                    fval = self._parse_expr(allow_struct_lit=True)
                    fields.append((fname_tok.value, fval))
                    self._skip_newlines()
                    if self._current().kind == "COMMA":
                        self._advance()
                        self._skip_newlines()
                        if self._current().kind == "RBRACE":
                            break
                        continue
                    break
            self._expect("RBRACE", "expected '}' to close struct literal", "add a matching '}'")
        finally:
            self.delim_depth -= 1
        return StructLit(
            name=name_tok.value,
            fields=fields,
            file=name_tok.file,
            line=name_tok.line,
            column=name_tok.column,
            type_args=list(type_args) if type_args else [],
        )
