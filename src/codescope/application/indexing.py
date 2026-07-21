"""Application layer interfaces and orchestrators for repository indexing.

Defines the content reader port, result structures, and the IndexRepositoryUseCase.
Contains no concrete Tree-sitter, language registries, or direct filesystem reads.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from codescope.application.parsing import ParseSource, SourceParserPort
from codescope.application.scanning import RepositoryScannerPort
from codescope.application.symbols import SourceSymbolExtractorPort
from codescope.domain.indexing import (
    FileIndexStatus,
    IndexedFileRecord,
    IndexPipelineReport,
)
from codescope.domain.parsing import (
    SourceParseError,
    UnsupportedParseLanguageError,
    validate_sha256_hex,
)
from codescope.domain.scanning import (
    ScannedFile,
    ScanSkipReason,
    SourceLanguage,
    validate_posix_relative_path,
)
from codescope.domain.symbols import (
    SymbolExtractionError,
    UnsupportedSymbolLanguageError,
)


class IndexingApplicationError(Exception):
    """Base exception for application-level repository indexing operations."""

    pass


class FileChangedDuringIndexError(IndexingApplicationError):
    """Raised when file stats or contents changed between scan and read phases.

    Protects against TOCTOU race conditions.
    """

    pass


class FileReadError(IndexingApplicationError):
    """Raised when a file cannot be read due to limits or OS errors."""

    pass


@dataclass(frozen=True)
class ReadSourceResult:
    """Immutable data model representing the successfully read bytes of a source file.

    Guarantees no raw content bytes escape via the repr.
    """

    relative_path: str
    language: SourceLanguage
    content: bytes
    content_sha256: str
    byte_length: int

    def __post_init__(self) -> None:
        if not isinstance(self.relative_path, str):
            raise TypeError("relative_path must be a string")
        validate_posix_relative_path(self.relative_path)

        if not isinstance(self.language, SourceLanguage):
            raise TypeError("language must be a SourceLanguage instance")

        if type(self.content) is not bytes:
            raise TypeError("content must be bytes")

        validate_sha256_hex(self.content_sha256)

        if type(self.byte_length) is bool or not isinstance(self.byte_length, int):
            raise TypeError("byte_length must be an integer")
        if self.byte_length < 0:
            raise ValueError("byte_length cannot be negative")

    def __repr__(self) -> str:
        """Redacts raw source content bytes from representation output."""
        return (
            f"ReadSourceResult(relative_path={self.relative_path!r}, "
            f"language={self.language!r}, "
            f"content_sha256={self.content_sha256!r}, "
            f"byte_length={self.byte_length})"
        )


class SourceContentReaderPort(Protocol):
    """Protocol for reading checked source bytes during indexing."""

    def read_source(self, root: Path, descriptor: ScannedFile) -> ReadSourceResult:
        """Securely reads source file content bytes matching the scanned descriptor.

        Args:
            root: Absolute path to the repository root directory.
            descriptor: The file's ScannedFile descriptor from the scanner.

        Returns:
            A ReadSourceResult containing validated bytes and properties.

        Raises:
            FileChangedDuringIndexError: If size/hash changed or verification failed.
            FileReadError: For IO and system level failures.
        """
        ...


class IndexRepositoryUseCase:
    """Use case coordinating the full internal code indexing pipeline.

    Scanner -> Reader -> Parser -> Symbol Extractor -> Report compilation.
    """

    def __init__(
        self,
        scanner: RepositoryScannerPort,
        reader: SourceContentReaderPort,
        parser: SourceParserPort,
        extractor: SourceSymbolExtractorPort,
    ) -> None:
        self._scanner = scanner
        self._reader = reader
        self._parser = parser
        self._extractor = extractor

    def execute(self, root_path: Path) -> IndexPipelineReport:
        """Executes the repository scan and content indexing sequence.

        Args:
            root_path: Path to the repository root.

        Returns:
            An IndexPipelineReport containing files index records.
        """
        scan_report = self._scanner.scan(root_path)

        records: list[IndexedFileRecord] = []
        truncated = False

        # Process successfully scanned files
        for file_desc in scan_report.files:
            read_result = None
            try:
                # Read and verify content against scan identity
                read_result = self._reader.read_source(root_path, file_desc)

                # Reconcile read result properties against scanner descriptors
                if (
                    read_result.content_sha256 != file_desc.content_sha256
                    or read_result.byte_length != file_desc.size_bytes
                ):
                    raise FileChangedDuringIndexError(
                        "File contents or size mismatch between scan and read phases."
                    )

                # Prepare request model for parser
                parse_source = ParseSource(
                    relative_path=file_desc.relative_path,
                    language=file_desc.language,
                    content_sha256=read_result.content_sha256,
                    content=read_result.content,
                )

                # Execute parsing
                parse_report = self._parser.parse(parse_source)

                # Execute symbol extraction
                try:
                    extraction_report = self._extractor.extract(parse_source)
                    if extraction_report.truncated:
                        truncated = True

                    record = IndexedFileRecord(
                        relative_path=file_desc.relative_path,
                        language=file_desc.language,
                        content_sha256=read_result.content_sha256,
                        byte_length=read_result.byte_length,
                        status=FileIndexStatus.INDEXED,
                        parse_report=extraction_report.parse_report,
                        symbol_report=extraction_report,
                        error_code=None,
                    )
                except SymbolExtractionError:
                    record = IndexedFileRecord(
                        relative_path=file_desc.relative_path,
                        language=file_desc.language,
                        content_sha256=read_result.content_sha256,
                        byte_length=read_result.byte_length,
                        status=FileIndexStatus.SYMBOL_EXTRACTION_FAILED,
                        parse_report=parse_report,
                        symbol_report=None,
                        error_code="symbol_extraction_failed",
                    )
                except UnsupportedSymbolLanguageError:
                    record = IndexedFileRecord(
                        relative_path=file_desc.relative_path,
                        language=None,
                        content_sha256=read_result.content_sha256,
                        byte_length=read_result.byte_length,
                        status=FileIndexStatus.UNSUPPORTED_LANGUAGE,
                        parse_report=parse_report,
                        symbol_report=None,
                        error_code="unsupported_language",
                    )

            except FileChangedDuringIndexError:
                record = IndexedFileRecord(
                    relative_path=file_desc.relative_path,
                    language=file_desc.language,
                    content_sha256=file_desc.content_sha256,
                    byte_length=file_desc.size_bytes,
                    status=FileIndexStatus.CHANGED_DURING_INDEX,
                    parse_report=None,
                    symbol_report=None,
                    error_code="changed_during_index",
                )
            except FileReadError:
                record = IndexedFileRecord(
                    relative_path=file_desc.relative_path,
                    language=file_desc.language,
                    content_sha256=None,
                    byte_length=None,
                    status=FileIndexStatus.READ_FAILED,
                    parse_report=None,
                    symbol_report=None,
                    error_code="read_failed",
                )
            except SourceParseError:
                record = IndexedFileRecord(
                    relative_path=file_desc.relative_path,
                    language=file_desc.language,
                    content_sha256=read_result.content_sha256 if read_result else None,
                    byte_length=read_result.byte_length if read_result else None,
                    status=FileIndexStatus.PARSE_FAILED,
                    parse_report=None,
                    symbol_report=None,
                    error_code="parse_failed",
                )
            except UnsupportedParseLanguageError:
                record = IndexedFileRecord(
                    relative_path=file_desc.relative_path,
                    language=None,
                    content_sha256=read_result.content_sha256 if read_result else None,
                    byte_length=read_result.byte_length if read_result else None,
                    status=FileIndexStatus.UNSUPPORTED_LANGUAGE,
                    parse_report=None,
                    symbol_report=None,
                    error_code="unsupported_language",
                )

            records.append(record)

        # Process skipped files from repository scan
        for skipped_entry in scan_report.skipped:
            # Skip placeholders like <root>
            if skipped_entry.relative_path == "<root>":
                continue

            status = FileIndexStatus.SKIPPED
            error_code = skipped_entry.reason.value

            if skipped_entry.reason == ScanSkipReason.UNSUPPORTED_EXTENSION:
                status = FileIndexStatus.UNSUPPORTED_LANGUAGE

            record = IndexedFileRecord(
                relative_path=skipped_entry.relative_path,
                language=None,
                content_sha256=None,
                byte_length=None,
                status=status,
                parse_report=None,
                symbol_report=None,
                error_code=error_code,
            )
            records.append(record)

        root_name = root_path.name or "root"

        return IndexPipelineReport(
            files=tuple(records),
            truncated=truncated,
            root_name=root_name,
        )
