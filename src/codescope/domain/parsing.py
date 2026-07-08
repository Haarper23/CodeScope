"""Domain models for source code parsing and diagnostics.

Provides immutable value objects for parse results, diagnostics, and spans.
Tree-sitter Node/Tree objects must never appear in this module.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

from codescope.domain.scanning import SourceLanguage, validate_posix_relative_path


class ParseDiagnosticKind(StrEnum):
    """Classification of parse diagnostics."""

    SYNTAX_ERROR = "syntax_error"
    MISSING_NODE = "missing_node"


def validate_sha256_hex(sha256: str) -> None:
    """Validate that the hash is exactly 64 lowercase hex characters."""
    if not isinstance(sha256, str):  # type: ignore
        raise TypeError("SHA-256 hash must be a string")
    if len(sha256) != 64 or not re.match(r"^[0-9a-f]{64}$", sha256):
        raise ValueError("SHA-256 hash must be exactly 64 lowercase hex characters")


@dataclass(frozen=True)
class SourcePoint:
    """Zero-based row/column position in source content.

    Row and column use Tree-sitter point semantics:
    - Both are zero-based.
    - Column is a byte offset, not a Unicode character index.
    """

    row: int
    column: int

    def __post_init__(self) -> None:
        if not isinstance(self.row, int) or isinstance(self.row, bool):  # type: ignore
            raise TypeError("Row must be an integer")
        if not isinstance(self.column, int) or isinstance(self.column, bool):  # type: ignore
            raise TypeError("Column must be an integer")
        if self.row < 0:
            raise ValueError("Row cannot be negative")
        if self.column < 0:
            raise ValueError("Column cannot be negative")


@dataclass(frozen=True)
class SourceSpan:
    """Byte range and point range identifying a region in source content."""

    start_byte: int
    end_byte: int
    start_point: SourcePoint
    end_point: SourcePoint

    def __post_init__(self) -> None:
        if not isinstance(self.start_byte, int) or isinstance(self.start_byte, bool):  # type: ignore
            raise TypeError("Start byte must be an integer")
        if not isinstance(self.end_byte, int) or isinstance(self.end_byte, bool):  # type: ignore
            raise TypeError("End byte must be an integer")
        if self.start_byte < 0:
            raise ValueError("Start byte cannot be negative")
        if self.end_byte < 0:
            raise ValueError("End byte cannot be negative")
        if self.end_byte < self.start_byte:
            raise ValueError("End byte cannot be before start byte")

        if not isinstance(self.start_point, SourcePoint):  # type: ignore
            raise TypeError("Start point must be a SourcePoint instance")
        if not isinstance(self.end_point, SourcePoint):  # type: ignore
            raise TypeError("End point must be a SourcePoint instance")

        # End point must not be before start point
        if (self.end_point.row, self.end_point.column) < (
            self.start_point.row,
            self.start_point.column,
        ):
            raise ValueError("End point cannot be before start point")


@dataclass(frozen=True)
class ParseDiagnostic:
    """A single diagnostic from parsing source code.

    Does not contain raw source text, source excerpts, or absolute paths.
    """

    kind: ParseDiagnosticKind
    node_type: str
    span: SourceSpan

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ParseDiagnosticKind):  # type: ignore
            raise TypeError("Kind must be a ParseDiagnosticKind instance")
        if not isinstance(self.node_type, str):  # type: ignore
            raise TypeError("Node type must be a string")
        if not self.node_type:
            raise ValueError("Node type cannot be empty")
        if not isinstance(self.span, SourceSpan):  # type: ignore
            raise TypeError("Span must be a SourceSpan instance")


@dataclass(frozen=True)
class ParseReport:
    """Immutable report produced after parsing a source file.

    Does not store Tree-sitter Node/Tree objects or source bytes.
    Diagnostics are stored as an immutable tuple in deterministic order.
    """

    relative_path: str
    language: SourceLanguage
    content_sha256: str
    byte_length: int
    root_node_type: str
    diagnostics: tuple[ParseDiagnostic, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.relative_path, str):  # type: ignore
            raise TypeError("Relative path must be a string")
        validate_posix_relative_path(self.relative_path)

        if not isinstance(self.language, SourceLanguage):  # type: ignore
            raise TypeError("Language must be a SourceLanguage instance")

        validate_sha256_hex(self.content_sha256)

        if not isinstance(self.byte_length, int) or isinstance(self.byte_length, bool):  # type: ignore
            raise TypeError("Byte length must be an integer")
        if self.byte_length < 0:
            raise ValueError("Byte length cannot be negative")

        if not isinstance(self.root_node_type, str):  # type: ignore
            raise TypeError("Root node type must be a string")
        if not self.root_node_type:
            raise ValueError("Root node type cannot be empty")

        # Ensure diagnostics is an immutable tuple
        if type(self.diagnostics) is not tuple:
            object.__setattr__(
                self,
                "diagnostics",
                tuple(self.diagnostics),  # type: ignore[arg-type]
            )

        for diag in self.diagnostics:
            if not isinstance(diag, ParseDiagnostic):  # type: ignore
                raise TypeError("All diagnostics must be ParseDiagnostic instances")

        # Validate deterministic sort order
        for i in range(len(self.diagnostics) - 1):
            curr = self.diagnostics[i]
            nxt = self.diagnostics[i + 1]
            key_curr = (
                curr.span.start_byte,
                curr.span.end_byte,
                curr.kind.value,
                curr.node_type,
            )
            key_nxt = (
                nxt.span.start_byte,
                nxt.span.end_byte,
                nxt.kind.value,
                nxt.node_type,
            )
            if key_curr >= key_nxt:
                raise ValueError(
                    "Diagnostics must be sorted by "
                    "(start_byte, end_byte, kind, node_type)"
                )

    @property
    def has_errors(self) -> bool:
        """Whether any diagnostics were found."""
        return len(self.diagnostics) > 0

    @property
    def diagnostic_count(self) -> int:
        """Total number of diagnostics."""
        return len(self.diagnostics)

    @property
    def syntax_error_count(self) -> int:
        """Number of syntax error diagnostics."""
        return sum(
            1 for d in self.diagnostics if d.kind == ParseDiagnosticKind.SYNTAX_ERROR
        )

    @property
    def missing_node_count(self) -> int:
        """Number of missing node diagnostics."""
        return sum(
            1 for d in self.diagnostics if d.kind == ParseDiagnosticKind.MISSING_NODE
        )


class SourceParseError(Exception):
    """Raised when the parser cannot process the input.

    Does not leak raw source content or absolute paths.
    """


class UnsupportedParseLanguageError(Exception):
    """Raised when the requested language grammar is unavailable.

    Does not leak raw source content or absolute paths.
    """
