from pathlib import Path

import pytest

from codescope.application.indexing import (
    FileChangedDuringIndexError,
    FileReadError,
    IndexRepositoryUseCase,
    ReadSourceResult,
)
from codescope.domain.indexing import FileIndexStatus
from codescope.domain.parsing import (
    ParseReport,
    SourceParseError,
    SourcePoint,
    SourceSpan,
    UnsupportedParseLanguageError,
)
from codescope.domain.scanning import (
    ScannedFile,
    ScanReport,
    ScanSkipReason,
    SkippedEntry,
    SourceLanguage,
)
from codescope.domain.symbols import (
    SymbolExtractionError,
    SymbolExtractionReport,
    SymbolKind,
    SymbolRecord,
    UnsupportedSymbolLanguageError,
)


@pytest.fixture
def dummy_span() -> SourceSpan:
    pt = SourcePoint(row=0, column=0)
    return SourceSpan(start_byte=0, end_byte=10, start_point=pt, end_point=pt)


class FakeRepositoryScanner:
    def __init__(self, files=(), skipped=()):
        self.files = files
        self.skipped = skipped

    def scan(self, root_path: Path) -> ScanReport:
        return ScanReport(files=self.files, skipped=self.skipped)


class FakeSourceContentReader:
    def __init__(self, outcomes=None):
        self.outcomes = outcomes or {}

    def read_source(self, root: Path, descriptor: ScannedFile) -> ReadSourceResult:
        outcome = self.outcomes.get(descriptor.relative_path)
        if isinstance(outcome, Exception):
            raise outcome
        if outcome is None:
            return ReadSourceResult(
                relative_path=descriptor.relative_path,
                language=descriptor.language,
                content=b"dummy content",
                content_sha256=descriptor.content_sha256,
                byte_length=descriptor.size_bytes,
            )
        return outcome


class FakeSourceParser:
    def __init__(self, parse_report=None, exception=None):
        self.parse_report = parse_report
        self.exception = exception

    def parse(self, source) -> ParseReport:
        if self.exception:
            raise self.exception
        if self.parse_report:
            return self.parse_report
        return ParseReport(
            relative_path=source.relative_path,
            language=source.language,
            content_sha256=source.content_sha256,
            byte_length=len(source.content),
            root_node_type="module",
            diagnostics=(),
        )


class FakeSourceSymbolExtractor:
    def __init__(self, symbol_report=None, exception=None):
        self.symbol_report = symbol_report
        self.exception = exception

    def extract(self, source) -> SymbolExtractionReport:
        if self.exception:
            raise self.exception
        if self.symbol_report:
            return self.symbol_report
        parse_report = ParseReport(
            relative_path=source.relative_path,
            language=source.language,
            content_sha256=source.content_sha256,
            byte_length=len(source.content),
            root_node_type="module",
            diagnostics=(),
        )
        return SymbolExtractionReport(
            parse_report=parse_report,
            symbols=(),
            truncated=False,
        )


def test_use_case_delegates_successfully(dummy_span):
    scanned_file = ScannedFile(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=13,
        content_sha256="a" * 64,
    )
    scanner = FakeRepositoryScanner(files=(scanned_file,))
    reader = FakeSourceContentReader()
    parser = FakeSourceParser()

    parse_report = ParseReport(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        content_sha256="a" * 64,
        byte_length=13,
        root_node_type="module",
        diagnostics=(),
    )
    symbol = SymbolRecord(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        kind=SymbolKind.FUNCTION,
        name="hello",
        qualified_name="hello",
        span=dummy_span,
        name_span=dummy_span,
    )
    symbol_report = SymbolExtractionReport(
        parse_report=parse_report,
        symbols=(symbol,),
        truncated=False,
    )
    extractor = FakeSourceSymbolExtractor(symbol_report=symbol_report)

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 1
    assert report.indexed_files == 1
    assert report.files[0].status == FileIndexStatus.INDEXED
    assert report.files[0].symbol_count == 1
    assert report.root_name == "my-project"


def test_use_case_handles_changed_during_index():
    scanned_file = ScannedFile(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=13,
        content_sha256="a" * 64,
    )
    scanner = FakeRepositoryScanner(files=(scanned_file,))
    reader = FakeSourceContentReader(
        outcomes={"src/main.py": FileChangedDuringIndexError("Hash mismatch")}
    )
    parser = FakeSourceParser()
    extractor = FakeSourceSymbolExtractor()

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 1
    assert report.changed_files == 1
    assert report.files[0].status == FileIndexStatus.CHANGED_DURING_INDEX
    assert report.files[0].symbol_report is None


def test_use_case_handles_read_failed():
    scanned_file = ScannedFile(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=13,
        content_sha256="a" * 64,
    )
    scanner = FakeRepositoryScanner(files=(scanned_file,))
    reader = FakeSourceContentReader(
        outcomes={"src/main.py": FileReadError("OS error")}
    )
    parser = FakeSourceParser()
    extractor = FakeSourceSymbolExtractor()

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 1
    assert report.failed_files == 1
    assert report.files[0].status == FileIndexStatus.READ_FAILED
    assert report.files[0].error_code == "read_failed"


def test_use_case_handles_parse_failed():
    scanned_file = ScannedFile(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=13,
        content_sha256="a" * 64,
    )
    scanner = FakeRepositoryScanner(files=(scanned_file,))
    reader = FakeSourceContentReader()
    parser = FakeSourceParser(exception=SourceParseError("Tree-sitter parse error"))
    extractor = FakeSourceSymbolExtractor()

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 1
    assert report.files[0].status == FileIndexStatus.PARSE_FAILED
    assert report.files[0].error_code == "parse_failed"


def test_use_case_handles_unsupported_parse_language():
    scanned_file = ScannedFile(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=13,
        content_sha256="a" * 64,
    )
    scanner = FakeRepositoryScanner(files=(scanned_file,))
    reader = FakeSourceContentReader()
    parser = FakeSourceParser(exception=UnsupportedParseLanguageError("No grammar"))
    extractor = FakeSourceSymbolExtractor()

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 1
    assert report.files[0].status == FileIndexStatus.UNSUPPORTED_LANGUAGE
    assert report.files[0].language is None


def test_use_case_handles_symbol_extractor_failed():
    scanned_file = ScannedFile(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=13,
        content_sha256="a" * 64,
    )
    scanner = FakeRepositoryScanner(files=(scanned_file,))
    reader = FakeSourceContentReader()
    parser = FakeSourceParser()
    extractor = FakeSourceSymbolExtractor(
        exception=SymbolExtractionError("Traverse crash")
    )

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 1
    assert report.files[0].status == FileIndexStatus.SYMBOL_EXTRACTION_FAILED
    assert report.files[0].error_code == "symbol_extraction_failed"


def test_use_case_handles_unsupported_symbol_language():
    scanned_file = ScannedFile(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=13,
        content_sha256="a" * 64,
    )
    scanner = FakeRepositoryScanner(files=(scanned_file,))
    reader = FakeSourceContentReader()
    parser = FakeSourceParser()
    extractor = FakeSourceSymbolExtractor(
        exception=UnsupportedSymbolLanguageError("Mismatch")
    )

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 1
    assert report.files[0].status == FileIndexStatus.UNSUPPORTED_LANGUAGE
    assert report.files[0].language is None


def test_use_case_processes_skipped_entries():
    skipped = SkippedEntry(
        relative_path="docs/index.md",
        reason=ScanSkipReason.UNSUPPORTED_EXTENSION,
    )
    scanner = FakeRepositoryScanner(skipped=(skipped,))
    reader = FakeSourceContentReader()
    parser = FakeSourceParser()
    extractor = FakeSourceSymbolExtractor()

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 1
    assert report.skipped_files == 1
    assert report.files[0].status == FileIndexStatus.UNSUPPORTED_LANGUAGE


def test_read_source_result_validations():
    # relative_path check
    with pytest.raises(TypeError, match="relative_path must be a string"):
        ReadSourceResult(
            relative_path=123,
            language=SourceLanguage.PYTHON,
            content=b"content",
            content_sha256="a" * 64,
            byte_length=7,
        )

    # language check
    with pytest.raises(TypeError, match="language must be a SourceLanguage instance"):
        ReadSourceResult(
            relative_path="main.py",
            language="PYTHON",
            content=b"content",
            content_sha256="a" * 64,
            byte_length=7,
        )

    # content type check
    with pytest.raises(TypeError, match="content must be bytes"):
        ReadSourceResult(
            relative_path="main.py",
            language=SourceLanguage.PYTHON,
            content="string content",
            content_sha256="a" * 64,
            byte_length=7,
        )

    # sha256 check
    with pytest.raises(
        ValueError, match="SHA-256 hash must be exactly 64 lowercase hex characters"
    ):
        ReadSourceResult(
            relative_path="main.py",
            language=SourceLanguage.PYTHON,
            content=b"content",
            content_sha256="not-a-hash",
            byte_length=7,
        )

    # byte_length type check (bool rejected)
    with pytest.raises(TypeError, match="byte_length must be an integer"):
        ReadSourceResult(
            relative_path="main.py",
            language=SourceLanguage.PYTHON,
            content=b"content",
            content_sha256="a" * 64,
            byte_length=True,
        )

    # byte_length negative check
    with pytest.raises(ValueError, match="byte_length cannot be negative"):
        ReadSourceResult(
            relative_path="main.py",
            language=SourceLanguage.PYTHON,
            content=b"content",
            content_sha256="a" * 64,
            byte_length=-7,
        )

    # repr check
    res = ReadSourceResult(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        content=b"secret text",
        content_sha256="a" * 64,
        byte_length=11,
    )
    assert "secret text" not in repr(res)


def test_use_case_handles_truncated_extractor():
    scanned_file = ScannedFile(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=13,
        content_sha256="a" * 64,
    )
    scanner = FakeRepositoryScanner(files=(scanned_file,))
    reader = FakeSourceContentReader()
    parser = FakeSourceParser()

    parse_report = ParseReport(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        content_sha256="a" * 64,
        byte_length=13,
        root_node_type="module",
        diagnostics=(),
    )
    symbol_report = SymbolExtractionReport(
        parse_report=parse_report,
        symbols=(),
        truncated=True,  # truncated!
    )
    extractor = FakeSourceSymbolExtractor(symbol_report=symbol_report)

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))
    assert report.truncated is True


def test_use_case_skips_root_relative_path():
    skipped_root = SkippedEntry(
        relative_path="<root>",
        reason=ScanSkipReason.INVALID_ROOT,
    )
    scanner = FakeRepositoryScanner(skipped=(skipped_root,))
    reader = FakeSourceContentReader()
    parser = FakeSourceParser()
    extractor = FakeSourceSymbolExtractor()

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))
    assert report.total_files == 0


def test_use_case_skipped_reasons_mapping():
    skipped_unreadable = SkippedEntry(
        relative_path="unreadable.py",
        reason=ScanSkipReason.UNREADABLE,
    )
    skipped_changed = SkippedEntry(
        relative_path="changed.py",
        reason=ScanSkipReason.CHANGED_DURING_SCAN,
    )
    scanner = FakeRepositoryScanner(skipped=(skipped_changed, skipped_unreadable))
    reader = FakeSourceContentReader()
    parser = FakeSourceParser()
    extractor = FakeSourceSymbolExtractor()

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 2
    # Sort order: changed.py, unreadable.py
    assert report.files[0].relative_path == "changed.py"
    assert report.files[0].status == FileIndexStatus.SKIPPED
    assert report.files[0].error_code == "changed_during_scan"

    assert report.files[1].relative_path == "unreadable.py"
    assert report.files[1].status == FileIndexStatus.SKIPPED
    assert report.files[1].error_code == "unreadable"


def test_use_case_reconciliation_hash_mismatch():
    scanned_file = ScannedFile(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=13,
        content_sha256="a" * 64,
    )
    scanner = FakeRepositoryScanner(files=(scanned_file,))
    mismatched_result = ReadSourceResult(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        content=b"dummy content",
        content_sha256="b" * 64,  # mismatched hash!
        byte_length=13,
    )
    reader = FakeSourceContentReader(outcomes={"src/main.py": mismatched_result})
    parser = FakeSourceParser()
    extractor = FakeSourceSymbolExtractor()

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 1
    assert report.files[0].status == FileIndexStatus.CHANGED_DURING_INDEX
    assert report.files[0].error_code == "changed_during_index"


def test_use_case_reconciliation_size_mismatch():
    scanned_file = ScannedFile(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=13,
        content_sha256="a" * 64,
    )
    scanner = FakeRepositoryScanner(files=(scanned_file,))
    mismatched_result = ReadSourceResult(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        content=b"dummy content",
        content_sha256="a" * 64,
        byte_length=999,  # mismatched size!
    )
    reader = FakeSourceContentReader(outcomes={"src/main.py": mismatched_result})
    parser = FakeSourceParser()
    extractor = FakeSourceSymbolExtractor()

    use_case = IndexRepositoryUseCase(scanner, reader, parser, extractor)
    report = use_case.execute(Path("D:/my-project"))

    assert report.total_files == 1
    assert report.files[0].status == FileIndexStatus.CHANGED_DURING_INDEX
    assert report.files[0].error_code == "changed_during_index"
