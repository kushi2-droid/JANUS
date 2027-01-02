"""AST node definitions for JANUS v0.2."""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Union


# --- Type expressions ---

@dataclass(frozen=True)
class SimpleType:
    name: str  # "i64", "bool", "String", or struct name
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ListType:
    elem: "TypeNode"
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class WeakType:
    target: "TypeNode"
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class OptionalType:
    inner: "TypeNode"
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class GenericType:
    name: str
    args: List["TypeNode"]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class FnType:
    params: List["TypeNode"]
    return_type: Optional["TypeNode"]
    file: str
    line: int
    column: int


TypeNode = Union[SimpleType, ListType, WeakType, OptionalType, GenericType, FnType]


# --- Expressions ---

@dataclass(frozen=True)
class IntLit:
    value: int
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class FloatLit:
    value: float
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class CharLit:
    value: int  # Unicode scalar value (uint32_t)
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class BoolLit:
    value: bool
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class StringLit:
    value: str
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class InterpString:
    parts: List[Union[str, "Expr"]]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class VarRef:
    name: str
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class UnaryOp:
    op: str  # "-" or "not"
    operand: "Expr"
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class BinaryOp:
    op: str
    left: "Expr"
    right: "Expr"
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class Call:
    name: str
    args: List["Expr"]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class FieldAccess:
    target: "Expr"
    field: str
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class IndexAccess:
    target: "Expr"
    index: "Expr"
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ListLit:
    elements: List["Expr"]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class StructLit:
    name: str
    fields: List[Tuple[str, "Expr"]]
    file: str
    line: int
    column: int
    type_args: List[TypeNode] = field(default_factory=list)


@dataclass(frozen=True)
class NoneLit:
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class MethodCall:
    target: "Expr"
    name: str
    args: List["Expr"]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class TryOp:
    operand: "Expr"
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class MatchArm:
    kind: str  # "enum", "some", "none", "ok", "err", "wildcard"
    enum_name: Optional[str]
    variant: Optional[str]
    bindings: List[str]
    body: Union["Expr", "Block"]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class MatchExpr:
    subject: "Expr"
    arms: List[MatchArm]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ClosureExpr:
    params: List["Param"]
    return_type: Optional[TypeNode]
    body: Union["Expr", "Block"]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class GenericCall:
    name: str
    type_args: List[TypeNode]
    args: List["Expr"]
    file: str
    line: int
    column: int


Expr = Union[
    IntLit,
    FloatLit,
    CharLit,
    BoolLit,
    StringLit,
    NoneLit,
    InterpString,
    VarRef,
    UnaryOp,
    BinaryOp,
    Call,
    GenericCall,
    MethodCall,
    TryOp,
    FieldAccess,
    IndexAccess,
    ListLit,
    StructLit,
    MatchExpr,
    ClosureExpr,
]


# --- Statements ---

@dataclass(frozen=True)
class Block:
    statements: List["Stmt"]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class LetStmt:
    name: str
    mutable: bool
    type_ann: Optional[TypeNode]
    value: Expr
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class AssignStmt:
    target: Expr  # VarRef, FieldAccess, or IndexAccess
    value: Expr
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class IfStmt:
    branches: List[Tuple[Expr, Block]]
    else_block: Optional[Block]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class WhileStmt:
    condition: Expr
    body: Block
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ForStmt:
    var_name: str
    start_or_iter: Expr
    end_expr: Optional[Expr]  # non-None for start..end, None for item in list
    body: Block
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class BreakStmt:
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ContinueStmt:
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ReturnStmt:
    value: Optional[Expr]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class UnsafeBlock:
    body: "Block"
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ExprStmt:
    expr: Expr
    file: str
    line: int
    column: int


Stmt = Union[
    LetStmt,
    AssignStmt,
    IfStmt,
    WhileStmt,
    ForStmt,
    BreakStmt,
    ContinueStmt,
    ReturnStmt,
    UnsafeBlock,
    ExprStmt,
]


# --- Top-level items ---

@dataclass(frozen=True)
class Param:
    name: str
    type_node: TypeNode
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class FnDecl:
    name: str
    params: List[Param]
    return_type: Optional[TypeNode]
    body: Block
    file: str
    line: int
    column: int
    type_params: List[str] = field(default_factory=list)
    self_mutable: bool = False
    has_self: bool = False


@dataclass(frozen=True)
class FieldDecl:
    name: str
    type_node: TypeNode
    is_weak: bool
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class StructDecl:
    name: str
    fields: List[FieldDecl]
    file: str
    line: int
    column: int
    type_params: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class VariantDecl:
    name: str
    fields: List[TypeNode]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class EnumDecl:
    name: str
    variants: List[VariantDecl]
    file: str
    line: int
    column: int
    type_params: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class MethodSigDecl:
    name: str
    params: List[Param]
    return_type: Optional[TypeNode]
    has_self: bool
    self_mutable: bool
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class InterfaceDecl:
    name: str
    methods: List[MethodSigDecl]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ImplBlock:
    interface_name: Optional[str]
    target_name: str
    methods: List[FnDecl]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ImportDecl:
    path: str
    alias: Optional[str]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ExternFnDecl:
    name: str
    params: List[Param]
    return_type: Optional[TypeNode]
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class Program:
    structs: List[StructDecl]
    functions: List[FnDecl]
    file: str
    line: int
    column: int
    enums: List[EnumDecl] = field(default_factory=list)
    interfaces: List[InterfaceDecl] = field(default_factory=list)
    impls: List[ImplBlock] = field(default_factory=list)
    imports: List[ImportDecl] = field(default_factory=list)
    extern_fns: List[ExternFnDecl] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
