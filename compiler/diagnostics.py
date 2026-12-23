"""Structured diagnostics for the JANUS compiler.

Every error reports file, 1-based line, 1-based column, problem, and an
optional fix suggestion. Invalid user code must raise JanusError rather
than leaking a Python traceback.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Span:
    file: str
    line: int
    column: int


class JanusError(Exception):
    """Compiler error with source location and optional fix suggestion."""

    def __init__(
        self,
        file: str,
        line: int,
        column: int,
        message: str,
        fix: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.file = file
        self.line = line
        self.column = column
        self.message = message
        self.fix = fix

    def format(self) -> str:
        header = f"{self.file}:{self.line}:{self.column}: error: {self.message}"
        if self.fix:
            return f"{header}\n  fix: {self.fix}"
        return header


def format_cli_error(message: str, fix: Optional[str] = None) -> str:
    """Format a CLI-level error that has no source line/column."""
    header = f"janus: error: {message}"
    if fix:
        return f"{header}\n  fix: {fix}"
    return header
