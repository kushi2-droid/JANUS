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


TypeNode = Union[SimpleType, ListType, WeakType]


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


Expr = Union[
    IntLit,
    FloatLit,
    CharLit,
    BoolLit,
    StringLit,
    InterpString,
    VarRef,
    UnaryOp,
    BinaryOp,
    Call,
    FieldAccess,
    IndexAccess,
    ListLit,
    StructLit,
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


@dataclass(frozen=True)
class Program:
    structs: List[StructDecl]
    functions: List[FnDecl]
    file: str
    line: int
    column: int
    metadata: dict = field(default_factory=dict)
