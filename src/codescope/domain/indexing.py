"""Domain models for code repository indexing.

Provides immutable value objects for indexed file records and pipeline reports.
No Tree-sitter imports or absolute path structures are allowed in this module.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

from codescope.domain.parsing import ParseReport, validate_sha256_hex
from codescope.domain.scanning import SourceLanguage, validate_posix_relative_path
from codescope.domain.symbols import SymbolExtractionReport

MAX_ERROR_CODE_LENGTH = 64
ERROR_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class FileIndexStatus(StrEnum):
    """Execution status for a scanned source file indexing process."""

    INDEXED = "indexed"
    SKIPPED = "skipped"
    PARSE_FAILED = "parse_failed"
    SYMBOL_EXTRACTION_FAILED = "symbol_extraction_failed"
    CHANGED_DURING_INDEX = "changed_during_index"
    UNSUPPORTED_LANGUAGE = "unsupported_language"
    READ_FAILED = "read_failed"


@dataclass(frozen=True)
class IndexedFileRecord:
    """Immutable record of the index outcome for a single file.

    Guarantees no raw source bytes, syntax trees, or absolute paths are exposed.
    """

    relative_path: str
    language: SourceLanguage | None
    content_sha256: str | None
    byte_length: int | None
    status: FileIndexStatus
    parse_report: ParseReport | None = None
    symbol_report: SymbolExtractionReport | None = None
    error_code: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.relative_path, str):
            raise TypeError("relative_path must be a string")
        validate_posix_relative_path(self.relative_path)

        if not isinstance(self.status, FileIndexStatus):
            raise TypeError("status must be a FileIndexStatus instance")

        if self.language is not None and not isinstance(self.language, SourceLanguage):
            raise TypeError("language must be a SourceLanguage instance or None")

        if self.language is None and self.status not in (
            FileIndexStatus.SKIPPED,
            FileIndexStatus.UNSUPPORTED_LANGUAGE,
        ):
            raise ValueError(
                "language can only be None for skipped or unsupported_language status"
            )

        if self.content_sha256 is not None:
            validate_sha256_hex(self.content_sha256)
        elif self.status == FileIndexStatus.INDEXED:
            raise ValueError("content_sha256 must be present for indexed status")

        if self.byte_length is not None:
            if type(self.byte_length) is bool or not isinstance(self.byte_length, int):
                raise TypeError("byte_length must be an integer")
            if self.byte_length < 0:
                raise ValueError("byte_length cannot be negative")
        elif self.status == FileIndexStatus.INDEXED:
            raise ValueError("byte_length must be present for indexed status")

        if self.parse_report is not None and not isinstance(
            self.parse_report, ParseReport
        ):
            raise TypeError("parse_report must be a ParseReport instance")
        if self.symbol_report is not None and not isinstance(
            self.symbol_report, SymbolExtractionReport
        ):
            raise TypeError("symbol_report must be a SymbolExtractionReport instance")

        if self.status == FileIndexStatus.INDEXED:
            if self.parse_report is None:
                raise ValueError("parse_report must be present for indexed status")
            if self.symbol_report is None:
                raise ValueError("symbol_report must be present for indexed status")
        else:
            if self.symbol_report is not None:
                raise ValueError(f"symbol_report must be None for status {self.status}")
            if self.status in (
                FileIndexStatus.SKIPPED,
                FileIndexStatus.READ_FAILED,
                FileIndexStatus.CHANGED_DURING_INDEX,
            ):
                if self.parse_report is not None:
                    raise ValueError(
                        f"parse_report must be None for status {self.status}"
                    )

        if self.error_code is not None:
            if not isinstance(self.error_code, str):
                raise TypeError("error_code must be a string or None")
            if not self.error_code:
                raise ValueError("error_code cannot be empty")
            if len(self.error_code) > MAX_ERROR_CODE_LENGTH:
                raise ValueError(
                    "error_code length exceeds maximum allowed limit of "
                    f"{MAX_ERROR_CODE_LENGTH}"
                )
            if not ERROR_CODE_PATTERN.match(self.error_code):
                raise ValueError(
                    "error_code must be a valid lowercase identifier matching "
                    "r'^[a-z][a-z0-9_]{0,63}$'"
                )

    @property
    def diagnostics_count(self) -> int:
        """Derived property counting parser diagnostics."""
        return (
            self.parse_report.diagnostic_count if self.parse_report is not None else 0
        )

    @property
    def symbol_count(self) -> int:
        """Derived property counting extracted symbols."""
        return self.symbol_report.symbol_count if self.symbol_report is not None else 0


@dataclass(frozen=True)
class IndexPipelineReport:
    """Immutable container summarizing indexing outcomes across a repository."""

    files: tuple[IndexedFileRecord, ...]
    truncated: bool
    root_name: str | None = None

    def __post_init__(self) -> None:
        if type(self.truncated) is not bool:
            raise TypeError("truncated must be a boolean")

        if self.root_name is not None:
            if not isinstance(self.root_name, str):
                raise TypeError("root_name must be a string or None")
            import os

            if (
                os.path.isabs(self.root_name)
                or "\\" in self.root_name
                or "/" in self.root_name
            ):
                raise ValueError(
                    "root_name must be a safe identifier, "
                    "not an absolute or relative path"
                )

        if type(self.files) is not tuple:
            object.__setattr__(self, "files", tuple(self.files))

        for f in self.files:
            if not isinstance(f, IndexedFileRecord):
                raise TypeError(
                    "All items in files must be IndexedFileRecord instances"
                )

        # Deduplicate exact duplicate records using equivalence check
        unique_files = []
        for f in self.files:
            if f not in unique_files:
                unique_files.append(f)

        # Check for path duplicate with different states/contents
        seen_paths = set()
        for f in unique_files:
            if f.relative_path in seen_paths:
                raise ValueError(
                    f"Duplicate file records detected for path: {f.relative_path}"
                )
            seen_paths.add(f.relative_path)

        # Deterministic sorting: 1. relative_path, 2. status.value
        sorted_files = tuple(
            sorted(unique_files, key=lambda x: (x.relative_path, x.status.value))
        )
        object.__setattr__(self, "files", sorted_files)

    @property
    def total_files(self) -> int:
        """Total number of file records in the report."""
        return len(self.files)

    @property
    def indexed_files(self) -> int:
        """Count of files successfully indexed."""
        return sum(1 for f in self.files if f.status == FileIndexStatus.INDEXED)

    @property
    def skipped_files(self) -> int:
        """Count of files skipped or skipped due to unsupported language."""
        return sum(
            1
            for f in self.files
            if f.status
            in (FileIndexStatus.SKIPPED, FileIndexStatus.UNSUPPORTED_LANGUAGE)
        )

    @property
    def failed_files(self) -> int:
        """Count of files that failed during parsing, symbol extraction, or reading."""
        return sum(
            1
            for f in self.files
            if f.status
            in (
                FileIndexStatus.PARSE_FAILED,
                FileIndexStatus.SYMBOL_EXTRACTION_FAILED,
                FileIndexStatus.READ_FAILED,
            )
        )

    @property
    def changed_files(self) -> int:
        """Count of files that changed during indexing traversal."""
        return sum(
            1 for f in self.files if f.status == FileIndexStatus.CHANGED_DURING_INDEX
        )

    @property
    def total_symbols(self) -> int:
        """Derived total number of symbols across all indexed files."""
        return sum(f.symbol_count for f in self.files)

    @property
    def has_failures(self) -> bool:
        """True if any file failed to read, parse, or extract symbols."""
        return self.failed_files > 0

    @property
    def has_changes(self) -> bool:
        """True if any file was modified during index execution."""
        return self.changed_files > 0

    @property
    def has_symbols(self) -> bool:
        """True if any symbols were extracted in the report."""
        return self.total_symbols > 0
