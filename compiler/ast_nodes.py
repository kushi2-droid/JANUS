"""AST node definitions for JANUS v0.1."""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Union


@dataclass(frozen=True)
class IntLit:
    value: int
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
class VarRef:
    name: str
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class UnaryOp:
    op: str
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


Expr = Union[IntLit, BoolLit, StringLit, VarRef, UnaryOp, BinaryOp, Call]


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
    type_ann: Optional[str]
    value: Expr
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class AssignStmt:
    name: str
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
class ExprStmt:
    expr: Expr
    file: str
    line: int
    column: int


Stmt = Union[LetStmt, AssignStmt, IfStmt, WhileStmt, ExprStmt]


@dataclass(frozen=True)
class Program:
    body: Block
    file: str
    line: int
    column: int
    metadata: dict = field(default_factory=dict)
