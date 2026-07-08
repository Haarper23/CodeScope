"""Domain models for symbol extraction.

Provides immutable value objects representing extracted symbols and report containers.
No Tree-sitter imports are allowed in this file.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from codescope.domain.parsing import ParseReport, SourceSpan
from codescope.domain.scanning import SourceLanguage, validate_posix_relative_path

MAX_SYMBOL_NAME_LENGTH: int = 256
MAX_SYMBOL_QUALIFIED_NAME_LENGTH: int = 1024


class SymbolKind(StrEnum):
    """Supported symbol classifications."""

    MODULE = "module"
    CLASS = "class"
    INTERFACE = "interface"
    RECORD = "record"
    ENUM = "enum"
    FUNCTION = "function"
    ASYNC_FUNCTION = "async_function"
    METHOD = "method"
    CONSTRUCTOR = "constructor"
    ARROW_FUNCTION = "arrow_function"
    TYPE_ALIAS = "type_alias"
    COMPONENT = "component"


class SymbolVisibility(StrEnum):
    """Visibility specifiers for methods or fields."""

    UNKNOWN = "unknown"
    PUBLIC = "public"
    PRIVATE = "private"
    PROTECTED = "protected"


@dataclass(frozen=True)
class SymbolRecord:
    """Immutable record of an extracted symbol declaration."""

    relative_path: str
    language: SourceLanguage
    kind: SymbolKind
    name: str
    qualified_name: str
    span: SourceSpan
    name_span: SourceSpan
    parent_qualified_name: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict[str, Any])
    visibility: SymbolVisibility = SymbolVisibility.UNKNOWN

    def __post_init__(self) -> None:
        if not isinstance(self.relative_path, str):  # type: ignore
            raise TypeError("Relative path must be a string")
        validate_posix_relative_path(self.relative_path)

        if not isinstance(self.language, SourceLanguage):  # type: ignore
            raise TypeError("Language must be a SourceLanguage instance")

        if not isinstance(self.kind, SymbolKind):  # type: ignore
            raise TypeError("Kind must be a SymbolKind instance")

        if not isinstance(self.visibility, SymbolVisibility):  # type: ignore
            raise TypeError("Visibility must be a SymbolVisibility instance")

        if not isinstance(self.name, str):  # type: ignore
            raise TypeError("Name must be a string")
        if not self.name:
            raise ValueError("Name cannot be empty")
        if len(self.name) > MAX_SYMBOL_NAME_LENGTH:
            raise ValueError(f"Name length exceeds limit of {MAX_SYMBOL_NAME_LENGTH}")

        if not isinstance(self.qualified_name, str):  # type: ignore
            raise TypeError("Qualified name must be a string")
        if not self.qualified_name:
            raise ValueError("Qualified name cannot be empty")
        if len(self.qualified_name) > MAX_SYMBOL_QUALIFIED_NAME_LENGTH:
            raise ValueError(
                "Qualified name length exceeds limit of "
                f"{MAX_SYMBOL_QUALIFIED_NAME_LENGTH}"
            )

        if not isinstance(self.span, SourceSpan):  # type: ignore
            raise TypeError("Span must be a SourceSpan instance")
        if not isinstance(self.name_span, SourceSpan):  # type: ignore
            raise TypeError("Name span must be a SourceSpan instance")

        # Invariant: name_span must be inside span
        if (
            self.name_span.start_byte < self.span.start_byte
            or self.name_span.end_byte > self.span.end_byte
        ):
            raise ValueError("Name span must lie within the symbol span bounds")

        # Point validation: name_span point bounds inside span point bounds
        span_start = (self.span.start_point.row, self.span.start_point.column)
        span_end = (self.span.end_point.row, self.span.end_point.column)
        name_start = (self.name_span.start_point.row, self.name_span.start_point.column)
        name_end = (self.name_span.end_point.row, self.name_span.end_point.column)

        if name_start < span_start or name_end > span_end:
            raise ValueError("Name span points must lie within the symbol span points")

        if self.parent_qualified_name is not None:
            if not isinstance(self.parent_qualified_name, str):  # type: ignore
                raise TypeError("Parent qualified name must be a string or None")
            if not self.parent_qualified_name:
                raise ValueError("Parent qualified name cannot be empty")

        if not isinstance(self.metadata, (dict, MappingProxyType)):  # type: ignore
            raise TypeError("Metadata must be a mapping")

        # Validate that metadata contains only small scalar safe values
        for k, v in self.metadata.items():
            if type(k) is not str:
                raise TypeError("Metadata keys must be strings")
            if v is not None and not isinstance(v, (str, int, float, bool)):
                raise TypeError(
                    "Metadata values must be small scalar types "
                    "(str, int, float, bool, None)"
                )

        # Enforce metadata immutability via MappingProxyType
        if type(self.metadata) is not MappingProxyType:
            object.__setattr__(
                self,
                "metadata",
                MappingProxyType(dict(self.metadata)),
            )


def _span_key(span: SourceSpan) -> tuple[int, int, int, int, int, int]:
    """Helper to convert a SourceSpan into a hashable tuple representation."""
    return (
        span.start_byte,
        span.end_byte,
        span.start_point.row,
        span.start_point.column,
        span.end_point.row,
        span.end_point.column,
    )


@dataclass(frozen=True)
class SymbolExtractionReport:
    """Immutable report containing the results of symbol extraction."""

    parse_report: ParseReport
    symbols: tuple[SymbolRecord, ...]
    truncated: bool

    def __post_init__(self) -> None:
        if not isinstance(self.parse_report, ParseReport):  # type: ignore
            raise TypeError("Parse report must be a ParseReport instance")

        if type(self.truncated) is not bool:
            raise TypeError("Truncated must be a boolean")

        # Convert symbols to tuple and validate records
        if type(self.symbols) is not tuple:
            object.__setattr__(self, "symbols", tuple(self.symbols))

        for sym in self.symbols:
            if not isinstance(sym, SymbolRecord):  # type: ignore
                raise TypeError("All symbols must be SymbolRecord instances")

        # Deduplicate exact duplicate SymbolRecords deterministically
        # (preserving first seen order before sort)
        seen: set[tuple[Any, ...]] = set()
        unique_symbols: list[SymbolRecord] = []
        for sym in self.symbols:
            key = (
                sym.relative_path,
                sym.language,
                sym.kind,
                sym.name,
                sym.qualified_name,
                _span_key(sym.span),
                _span_key(sym.name_span),
                sym.parent_qualified_name,
                sym.visibility,
                tuple(sorted(sym.metadata.items())),
            )
            if key not in seen:
                seen.add(key)
                unique_symbols.append(sym)

        # Deterministic sorting
        sorted_symbols = tuple(
            sorted(
                unique_symbols,
                key=lambda s: (
                    s.relative_path,
                    s.span.start_byte,
                    s.span.end_byte,
                    s.kind.value,
                    s.qualified_name,
                ),
            )
        )
        object.__setattr__(self, "symbols", sorted_symbols)

    @property
    def symbol_count(self) -> int:
        """Total number of extracted symbols."""
        return len(self.symbols)

    @property
    def has_symbols(self) -> bool:
        """Whether any symbols were extracted."""
        return len(self.symbols) > 0

    @property
    def has_parse_errors(self) -> bool:
        """Whether the source had parse errors."""
        return self.parse_report.has_errors


class SymbolExtractionError(Exception):
    """Raised when symbol extraction fails.

    Does not leak raw source content or absolute paths.
    """


class UnsupportedSymbolLanguageError(Exception):
    """Raised when the language is not supported for symbol extraction.

    Does not leak raw source content or absolute paths.
    """
