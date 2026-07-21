import pytest

from codescope.domain.indexing import (
    FileIndexStatus,
    IndexedFileRecord,
    IndexPipelineReport,
)
from codescope.domain.parsing import (
    ParseDiagnostic,
    ParseDiagnosticKind,
    ParseReport,
    SourcePoint,
    SourceSpan,
)
from codescope.domain.scanning import SourceLanguage
from codescope.domain.symbols import SymbolExtractionReport, SymbolKind, SymbolRecord


@pytest.fixture
def dummy_span() -> SourceSpan:
    pt = SourcePoint(row=0, column=0)
    return SourceSpan(start_byte=0, end_byte=10, start_point=pt, end_point=pt)


@pytest.fixture
def dummy_parse_report(dummy_span) -> ParseReport:
    diag = ParseDiagnostic(
        kind=ParseDiagnosticKind.SYNTAX_ERROR,
        node_type="ERROR",
        span=dummy_span,
    )
    return ParseReport(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        content_sha256="a" * 64,
        byte_length=100,
        root_node_type="module",
        diagnostics=(diag,),
    )


@pytest.fixture
def dummy_symbol_report(dummy_parse_report, dummy_span) -> SymbolExtractionReport:
    symbol = SymbolRecord(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        kind=SymbolKind.FUNCTION,
        name="hello",
        qualified_name="hello",
        span=dummy_span,
        name_span=dummy_span,
    )
    return SymbolExtractionReport(
        parse_report=dummy_parse_report,
        symbols=(symbol,),
        truncated=False,
    )


def test_valid_indexed_file_record(dummy_parse_report, dummy_symbol_report):
    record = IndexedFileRecord(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        content_sha256="a" * 64,
        byte_length=100,
        status=FileIndexStatus.INDEXED,
        parse_report=dummy_parse_report,
        symbol_report=dummy_symbol_report,
    )
    assert record.relative_path == "src/main.py"
    assert record.language == SourceLanguage.PYTHON
    assert record.content_sha256 == "a" * 64
    assert record.byte_length == 100
    assert record.status == FileIndexStatus.INDEXED
    assert record.diagnostics_count == 1
    assert record.symbol_count == 1


def test_invalid_relative_path(dummy_parse_report, dummy_symbol_report):
    with pytest.raises(ValueError, match="Path must use POSIX slashes"):
        IndexedFileRecord(
            relative_path="src\\main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=100,
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report=dummy_symbol_report,
        )


def test_invalid_status_type(dummy_parse_report, dummy_symbol_report):
    with pytest.raises(TypeError, match="status must be a FileIndexStatus instance"):
        IndexedFileRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=100,
            status="indexed",  # plain string
            parse_report=dummy_parse_report,
            symbol_report=dummy_symbol_report,
        )


def test_invalid_language_type(dummy_parse_report, dummy_symbol_report):
    with pytest.raises(
        TypeError, match="language must be a SourceLanguage instance or None"
    ):
        IndexedFileRecord(
            relative_path="src/main.py",
            language="PYTHON",  # plain string
            content_sha256="a" * 64,
            byte_length=100,
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report=dummy_symbol_report,
        )


def test_language_none_constraint(dummy_parse_report, dummy_symbol_report):
    with pytest.raises(
        ValueError,
        match="language can only be None for skipped or unsupported_language status",
    ):
        IndexedFileRecord(
            relative_path="src/main.py",
            language=None,  # None is forbidden for status INDEXED
            content_sha256="a" * 64,
            byte_length=100,
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report=dummy_symbol_report,
        )


def test_invalid_hash(dummy_parse_report, dummy_symbol_report):
    with pytest.raises(
        ValueError, match="SHA-256 hash must be exactly 64 lowercase hex characters"
    ):
        IndexedFileRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="not-a-hash",
            byte_length=100,
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report=dummy_symbol_report,
        )


def test_byte_length_bool_rejected(dummy_parse_report, dummy_symbol_report):
    with pytest.raises(TypeError, match="byte_length must be an integer"):
        IndexedFileRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=True,  # bool is subclass of int in Python
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report=dummy_symbol_report,
        )


def test_byte_length_negative_rejected(dummy_parse_report, dummy_symbol_report):
    with pytest.raises(ValueError, match="byte_length cannot be negative"):
        IndexedFileRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=-100,
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report=dummy_symbol_report,
        )


def test_indexed_requires_parse_and_symbol_reports():
    with pytest.raises(
        ValueError, match="parse_report must be present for indexed status"
    ):
        IndexedFileRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=100,
            status=FileIndexStatus.INDEXED,
            parse_report=None,
            symbol_report=None,
        )


def test_changed_during_index_forbids_symbol_report(
    dummy_parse_report, dummy_symbol_report
):
    with pytest.raises(ValueError, match="symbol_report must be None for status"):
        IndexedFileRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=100,
            status=FileIndexStatus.CHANGED_DURING_INDEX,
            parse_report=None,
            symbol_report=dummy_symbol_report,
        )


def test_read_failed_accepts_valid_safe_error_code():
    record = IndexedFileRecord(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        content_sha256=None,
        byte_length=None,
        status=FileIndexStatus.READ_FAILED,
        parse_report=None,
        symbol_report=None,
        error_code="read_failed",
    )
    assert record.error_code == "read_failed"


def test_error_code_rejections():
    # Helper constructor for error_code testing
    def make_record(code: str) -> IndexedFileRecord:
        return IndexedFileRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=None,
            byte_length=None,
            status=FileIndexStatus.READ_FAILED,
            parse_report=None,
            symbol_report=None,
            error_code=code,
        )

    # Empty string
    with pytest.raises(ValueError, match="error_code cannot be empty"):
        make_record("")

    # Uppercase
    with pytest.raises(
        ValueError, match="error_code must be a valid lowercase identifier"
    ):
        make_record("READ_FAILED")

    # Whitespace
    with pytest.raises(
        ValueError, match="error_code must be a valid lowercase identifier"
    ):
        make_record("read failed")

    # Slash /
    with pytest.raises(
        ValueError, match="error_code must be a valid lowercase identifier"
    ):
        make_record("read/failed")

    # Backslash \
    with pytest.raises(
        ValueError, match="error_code must be a valid lowercase identifier"
    ):
        make_record("read\\failed")

    # Colon :
    with pytest.raises(
        ValueError, match="error_code must be a valid lowercase identifier"
    ):
        make_record("read:failed")

    # Windows absolute path
    with pytest.raises(
        ValueError, match="error_code must be a valid lowercase identifier"
    ):
        make_record("C:\\secret\\file.py")

    # Traceback text
    with pytest.raises(
        ValueError, match="error_code must be a valid lowercase identifier"
    ):
        make_record("Traceback (most recent call last):\n  File 'a.py', line 1")

    # Very long string (>64 chars)
    with pytest.raises(
        ValueError, match="error_code length exceeds maximum allowed limit"
    ):
        make_record("a" * 65)


def test_index_pipeline_report_validation(dummy_parse_report, dummy_symbol_report):
    r1 = IndexedFileRecord(
        relative_path="src/a.py",
        language=SourceLanguage.PYTHON,
        content_sha256="a" * 64,
        byte_length=100,
        status=FileIndexStatus.INDEXED,
        parse_report=dummy_parse_report,
        symbol_report=dummy_symbol_report,
    )
    r2 = IndexedFileRecord(
        relative_path="src/b.py",
        language=None,
        content_sha256=None,
        byte_length=None,
        status=FileIndexStatus.SKIPPED,
        error_code="ignored",
    )

    report = IndexPipelineReport(
        files=(r1, r2),
        truncated=False,
        root_name="test-repo",
    )
    assert report.total_files == 2
    assert report.indexed_files == 1
    assert report.skipped_files == 1
    assert report.failed_files == 0
    assert report.changed_files == 0
    assert report.total_symbols == 1
    assert not report.has_failures
    assert not report.has_changes
    assert report.has_symbols
    assert isinstance(report.files, tuple)


def test_index_pipeline_report_deterministic_sorting(
    dummy_parse_report, dummy_symbol_report
):
    # Sorting key is (relative_path, status.value)
    r_indexed = IndexedFileRecord(
        relative_path="src/a.py",
        language=SourceLanguage.PYTHON,
        content_sha256="a" * 64,
        byte_length=100,
        status=FileIndexStatus.INDEXED,
        parse_report=dummy_parse_report,
        symbol_report=dummy_symbol_report,
    )
    r_b = IndexedFileRecord(
        relative_path="src/b.py",
        language=None,
        content_sha256=None,
        byte_length=None,
        status=FileIndexStatus.SKIPPED,
    )
    r_c = IndexedFileRecord(
        relative_path="src/c.py",
        language=None,
        content_sha256=None,
        byte_length=None,
        status=FileIndexStatus.SKIPPED,
    )

    report = IndexPipelineReport(
        files=(r_c, r_b, r_indexed),
        truncated=False,
    )
    assert report.files[0].relative_path == "src/a.py"
    assert report.files[1].relative_path == "src/b.py"
    assert report.files[2].relative_path == "src/c.py"


def test_index_pipeline_report_duplicate_paths_rejected(
    dummy_parse_report, dummy_symbol_report
):
    r1 = IndexedFileRecord(
        relative_path="src/a.py",
        language=SourceLanguage.PYTHON,
        content_sha256="a" * 64,
        byte_length=100,
        status=FileIndexStatus.INDEXED,
        parse_report=dummy_parse_report,
        symbol_report=dummy_symbol_report,
    )
    r2 = IndexedFileRecord(
        relative_path="src/a.py",
        language=SourceLanguage.PYTHON,
        content_sha256=None,
        byte_length=None,
        status=FileIndexStatus.READ_FAILED,
    )
    with pytest.raises(ValueError, match="Duplicate file records detected for path"):
        IndexPipelineReport(files=(r1, r2), truncated=False)


def test_index_pipeline_report_exact_duplicates_deduplicated(
    dummy_parse_report, dummy_symbol_report
):
    r1 = IndexedFileRecord(
        relative_path="src/a.py",
        language=SourceLanguage.PYTHON,
        content_sha256="a" * 64,
        byte_length=100,
        status=FileIndexStatus.INDEXED,
        parse_report=dummy_parse_report,
        symbol_report=dummy_symbol_report,
    )
    report = IndexPipelineReport(files=(r1, r1), truncated=False)
    assert len(report.files) == 1


def test_absolute_root_path_rejected():
    with pytest.raises(
        ValueError,
        match="root_name must be a safe identifier, not an absolute or relative path",
    ):
        IndexPipelineReport(
            files=(), truncated=False, root_name="C:\\projects\\codescope"
        )


def test_indexed_file_record_type_validations(dummy_parse_report, dummy_symbol_report):
    # relative_path not string
    with pytest.raises(TypeError, match="relative_path must be a string"):
        IndexedFileRecord(
            relative_path=123,
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=100,
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report=dummy_symbol_report,
        )

    # content_sha256 None for FileIndexStatus.INDEXED
    with pytest.raises(
        ValueError, match="content_sha256 must be present for indexed status"
    ):
        IndexedFileRecord(
            relative_path="main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=None,
            byte_length=100,
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report=dummy_symbol_report,
        )

    # byte_length None for FileIndexStatus.INDEXED
    with pytest.raises(
        ValueError, match="byte_length must be present for indexed status"
    ):
        IndexedFileRecord(
            relative_path="main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=None,
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report=dummy_symbol_report,
        )

    # parse_report not ParseReport
    with pytest.raises(TypeError, match="parse_report must be a ParseReport instance"):
        IndexedFileRecord(
            relative_path="main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=100,
            status=FileIndexStatus.INDEXED,
            parse_report="not-a-report",
            symbol_report=dummy_symbol_report,
        )

    # symbol_report not SymbolExtractionReport
    with pytest.raises(
        TypeError, match="symbol_report must be a SymbolExtractionReport instance"
    ):
        IndexedFileRecord(
            relative_path="main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=100,
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report="not-a-report",
        )

    # symbol_report None for FileIndexStatus.INDEXED
    with pytest.raises(
        ValueError, match="symbol_report must be present for indexed status"
    ):
        IndexedFileRecord(
            relative_path="main.py",
            language=SourceLanguage.PYTHON,
            content_sha256="a" * 64,
            byte_length=100,
            status=FileIndexStatus.INDEXED,
            parse_report=dummy_parse_report,
            symbol_report=None,
        )

    # parse_report not None for SKIPPED
    with pytest.raises(ValueError, match="parse_report must be None for status"):
        IndexedFileRecord(
            relative_path="main.py",
            language=None,
            content_sha256=None,
            byte_length=None,
            status=FileIndexStatus.SKIPPED,
            parse_report=dummy_parse_report,
            symbol_report=None,
        )

    # error_code not str/None
    with pytest.raises(TypeError, match="error_code must be a string or None"):
        IndexedFileRecord(
            relative_path="main.py",
            language=None,
            content_sha256=None,
            byte_length=None,
            status=FileIndexStatus.SKIPPED,
            parse_report=None,
            symbol_report=None,
            error_code=123,
        )

    # error_code empty string
    with pytest.raises(ValueError, match="error_code cannot be empty"):
        IndexedFileRecord(
            relative_path="main.py",
            language=None,
            content_sha256=None,
            byte_length=None,
            status=FileIndexStatus.SKIPPED,
            parse_report=None,
            symbol_report=None,
            error_code="",
        )


def test_index_pipeline_report_type_validations(
    dummy_parse_report, dummy_symbol_report
):
    # truncated not bool
    with pytest.raises(TypeError, match="truncated must be a boolean"):
        IndexPipelineReport(files=(), truncated="False")

    # root_name not str/None
    with pytest.raises(TypeError, match="root_name must be a string or None"):
        IndexPipelineReport(files=(), truncated=False, root_name=123)

    # files not tuple (converts list to tuple)
    r1 = IndexedFileRecord(
        relative_path="src/a.py",
        language=SourceLanguage.PYTHON,
        content_sha256="a" * 64,
        byte_length=100,
        status=FileIndexStatus.INDEXED,
        parse_report=dummy_parse_report,
        symbol_report=dummy_symbol_report,
    )
    report = IndexPipelineReport(files=[r1], truncated=False)
    assert isinstance(report.files, tuple)

    # files item not IndexedFileRecord
    with pytest.raises(
        TypeError, match="All items in files must be IndexedFileRecord instances"
    ):
        IndexPipelineReport(files=(r1, "not-a-record"), truncated=False)
