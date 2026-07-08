"""Application layer for source code parsing.

Defines the port protocol, request model, and use case for parsing source files.
No concrete Tree-sitter or infrastructure imports are allowed in this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from codescope.domain.parsing import ParseReport, SourceParseError, validate_sha256_hex
from codescope.domain.scanning import SourceLanguage, validate_posix_relative_path

MAX_PARSE_INPUT_BYTES: int = 2 * 1024 * 1024  # 2 MiB


@dataclass(frozen=True)
class ParseSource:
    """Immutable request model for parsing a single source file.

    Attributes:
        relative_path: Root-relative POSIX path to the source file.
        language: The source language of the file.
        content_sha256: Lowercase hex SHA-256 of the content bytes.
        content: The raw source bytes to parse.
    """

    relative_path: str
    language: SourceLanguage
    content_sha256: str
    content: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.relative_path, str):  # type: ignore
            raise TypeError("Relative path must be a string")
        validate_posix_relative_path(self.relative_path)

        if not isinstance(self.language, SourceLanguage):  # type: ignore
            raise TypeError("Language must be a SourceLanguage instance")

        validate_sha256_hex(self.content_sha256)

        # Enforce strict bytes type — reject bytearray and memoryview
        if type(self.content) is not bytes:
            raise TypeError(f"Content must be bytes, got {type(self.content).__name__}")

        if len(self.content) > MAX_PARSE_INPUT_BYTES:
            raise SourceParseError("Source input is too large to parse")

    def __repr__(self) -> str:
        """Redacted repr that never exposes source content."""
        return (
            f"ParseSource(relative_path={self.relative_path!r}, "
            f"language={self.language!r}, "
            f"content_sha256={self.content_sha256!r}, "
            f"content=<{len(self.content)} bytes>)"
        )


class SourceParserPort(Protocol):
    """Protocol for parsing source bytes into a ParseReport.

    Implementations must not leak Tree-sitter types into the domain layer.
    """

    def parse(self, source: ParseSource) -> ParseReport:
        """Parse the given source and return an immutable report.

        Args:
            source: The parse request containing source bytes and metadata.

        Returns:
            A ParseReport with diagnostics.

        Raises:
            SourceParseError: If the parser cannot process the input.
            UnsupportedParseLanguageError: If the language is unsupported.
        """
        ...


class ParseSourceUseCase:
    """Use case to parse a single source file.

    Delegates entirely to the SourceParserPort abstraction.
    Contains no concrete grammar, Tree-sitter, or filesystem knowledge.
    """

    def __init__(self, parser: SourceParserPort) -> None:
        self._parser = parser

    def execute(self, source: ParseSource) -> ParseReport:
        """Execute the parse operation on a source file.

        Args:
            source: The parse request.

        Returns:
            A ParseReport.
        """
        return self._parser.parse(source)
