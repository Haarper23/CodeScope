"""Tests for domain parsing models and invariants."""

from dataclasses import FrozenInstanceError

import pytest

from codescope.domain.parsing import (
    ParseDiagnostic,
    ParseDiagnosticKind,
    ParseReport,
    SourceParseError,
    SourcePoint,
    SourceSpan,
    UnsupportedParseLanguageError,
)
from codescope.domain.scanning import SourceLanguage

VALID_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


# ---------------------------------------------------------------------------
# ParseDiagnosticKind
# ---------------------------------------------------------------------------


class TestParseDiagnosticKind:
    def test_enum_values(self) -> None:
        assert ParseDiagnosticKind.SYNTAX_ERROR == "syntax_error"
        assert ParseDiagnosticKind.MISSING_NODE == "missing_node"

    def test_enum_is_str(self) -> None:
        assert isinstance(ParseDiagnosticKind.SYNTAX_ERROR, str)


# ---------------------------------------------------------------------------
# SourcePoint
# ---------------------------------------------------------------------------


class TestSourcePoint:
    def test_valid_point(self) -> None:
        pt = SourcePoint(row=0, column=0)
        assert pt.row == 0
        assert pt.column == 0

    def test_valid_nonzero_point(self) -> None:
        pt = SourcePoint(row=42, column=17)
        assert pt.row == 42
        assert pt.column == 17

    def test_negative_row_rejected(self) -> None:
        with pytest.raises(ValueError, match="Row cannot be negative"):
            SourcePoint(row=-1, column=0)

    def test_negative_column_rejected(self) -> None:
        with pytest.raises(ValueError, match="Column cannot be negative"):
            SourcePoint(row=0, column=-1)

    def test_immutable(self) -> None:
        pt = SourcePoint(row=1, column=2)
        with pytest.raises(FrozenInstanceError):
            pt.row = 5  # type: ignore[misc]


# ---------------------------------------------------------------------------
# SourceSpan
# ---------------------------------------------------------------------------


class TestSourceSpan:
    def test_valid_span(self) -> None:
        sp = SourceSpan(
            start_byte=0,
            end_byte=10,
            start_point=SourcePoint(0, 0),
            end_point=SourcePoint(0, 10),
        )
        assert sp.start_byte == 0
        assert sp.end_byte == 10

    def test_zero_length_span(self) -> None:
        sp = SourceSpan(
            start_byte=5,
            end_byte=5,
            start_point=SourcePoint(0, 5),
            end_point=SourcePoint(0, 5),
        )
        assert sp.start_byte == sp.end_byte

    def test_negative_start_byte_rejected(self) -> None:
        with pytest.raises(ValueError, match="Start byte cannot be negative"):
            SourceSpan(
                start_byte=-1,
                end_byte=10,
                start_point=SourcePoint(0, 0),
                end_point=SourcePoint(0, 10),
            )

    def test_negative_end_byte_rejected(self) -> None:
        with pytest.raises(ValueError, match="End byte cannot be negative"):
            SourceSpan(
                start_byte=0,
                end_byte=-1,
                start_point=SourcePoint(0, 0),
                end_point=SourcePoint(0, 0),
            )

    def test_end_byte_before_start_rejected(self) -> None:
        with pytest.raises(ValueError, match="End byte cannot be before start byte"):
            SourceSpan(
                start_byte=10,
                end_byte=5,
                start_point=SourcePoint(0, 0),
                end_point=SourcePoint(0, 10),
            )

    def test_end_point_before_start_rejected(self) -> None:
        with pytest.raises(ValueError, match="End point cannot be before start point"):
            SourceSpan(
                start_byte=0,
                end_byte=10,
                start_point=SourcePoint(1, 5),
                end_point=SourcePoint(0, 10),
            )

    def test_immutable(self) -> None:
        sp = SourceSpan(
            start_byte=0,
            end_byte=10,
            start_point=SourcePoint(0, 0),
            end_point=SourcePoint(0, 10),
        )
        with pytest.raises(FrozenInstanceError):
            sp.start_byte = 99  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ParseDiagnostic
# ---------------------------------------------------------------------------


class TestParseDiagnostic:
    def test_valid_diagnostic(self) -> None:
        diag = ParseDiagnostic(
            kind=ParseDiagnosticKind.SYNTAX_ERROR,
            node_type="ERROR",
            span=SourceSpan(
                start_byte=0,
                end_byte=5,
                start_point=SourcePoint(0, 0),
                end_point=SourcePoint(0, 5),
            ),
        )
        assert diag.kind == ParseDiagnosticKind.SYNTAX_ERROR
        assert diag.node_type == "ERROR"

    def test_empty_node_type_rejected(self) -> None:
        with pytest.raises(ValueError, match="Node type cannot be empty"):
            ParseDiagnostic(
                kind=ParseDiagnosticKind.SYNTAX_ERROR,
                node_type="",
                span=SourceSpan(
                    start_byte=0,
                    end_byte=5,
                    start_point=SourcePoint(0, 0),
                    end_point=SourcePoint(0, 5),
                ),
            )

    def test_immutable(self) -> None:
        diag = ParseDiagnostic(
            kind=ParseDiagnosticKind.SYNTAX_ERROR,
            node_type="ERROR",
            span=SourceSpan(
                start_byte=0,
                end_byte=5,
                start_point=SourcePoint(0, 0),
                end_point=SourcePoint(0, 5),
            ),
        )
        with pytest.raises(FrozenInstanceError):
            diag.node_type = "other"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# ParseReport
# ---------------------------------------------------------------------------


def _make_span(start_byte: int = 0, end_byte: int = 5) -> SourceSpan:
    return SourceSpan(
        start_byte=start_byte,
        end_byte=end_byte,
        start_point=SourcePoint(0, start_byte),
        end_point=SourcePoint(0, end_byte),
    )


class TestParseReport:
    def test_valid_report_no_diagnostics(self) -> None:
        report = ParseReport(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            byte_length=100,
            root_node_type="module",
            diagnostics=(),
        )
        assert report.relative_path == "src/main.py"
        assert report.language == SourceLanguage.PYTHON
        assert report.has_errors is False
        assert report.diagnostic_count == 0
        assert report.syntax_error_count == 0
        assert report.missing_node_count == 0

    def test_valid_report_with_diagnostics(self) -> None:
        d1 = ParseDiagnostic(
            kind=ParseDiagnosticKind.SYNTAX_ERROR,
            node_type="ERROR",
            span=_make_span(0, 5),
        )
        d2 = ParseDiagnostic(
            kind=ParseDiagnosticKind.MISSING_NODE,
            node_type="identifier",
            span=_make_span(10, 15),
        )
        report = ParseReport(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            byte_length=100,
            root_node_type="module",
            diagnostics=(d1, d2),
        )
        assert report.has_errors is True
        assert report.diagnostic_count == 2
        assert report.syntax_error_count == 1
        assert report.missing_node_count == 1

    def test_derived_counts_from_tuple(self) -> None:
        """Counts are derived from the tuple, not constructor parameters."""
        d1 = ParseDiagnostic(
            kind=ParseDiagnosticKind.SYNTAX_ERROR,
            node_type="ERROR",
            span=_make_span(0, 5),
        )
        d2 = ParseDiagnostic(
            kind=ParseDiagnosticKind.SYNTAX_ERROR,
            node_type="ERROR",
            span=_make_span(6, 10),
        )
        d3 = ParseDiagnostic(
            kind=ParseDiagnosticKind.MISSING_NODE,
            node_type="expression",
            span=_make_span(11, 15),
        )
        report = ParseReport(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            byte_length=100,
            root_node_type="module",
            diagnostics=(d1, d2, d3),
        )
        assert report.syntax_error_count == 2
        assert report.missing_node_count == 1
        assert report.diagnostic_count == 3

    def test_invalid_sha256_short(self) -> None:
        with pytest.raises(ValueError, match="exactly 64 lowercase hex"):
            ParseReport(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256="abc123",
                byte_length=100,
                root_node_type="module",
                diagnostics=(),
            )

    def test_invalid_sha256_uppercase(self) -> None:
        with pytest.raises(ValueError, match="exactly 64 lowercase hex"):
            ParseReport(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256.upper(),
                byte_length=100,
                root_node_type="module",
                diagnostics=(),
            )

    def test_negative_byte_length_rejected(self) -> None:
        with pytest.raises(ValueError, match="Byte length cannot be negative"):
            ParseReport(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                byte_length=-1,
                root_node_type="module",
                diagnostics=(),
            )

    def test_empty_root_node_type_rejected(self) -> None:
        with pytest.raises(ValueError, match="Root node type cannot be empty"):
            ParseReport(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                byte_length=100,
                root_node_type="",
                diagnostics=(),
            )

    def test_absolute_path_rejected(self) -> None:
        with pytest.raises(ValueError, match="cannot be absolute"):
            ParseReport(
                relative_path="/src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                byte_length=100,
                root_node_type="module",
                diagnostics=(),
            )

    def test_windows_path_rejected(self) -> None:
        with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
            ParseReport(
                relative_path="C:/src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                byte_length=100,
                root_node_type="module",
                diagnostics=(),
            )

    def test_parent_traversal_rejected(self) -> None:
        with pytest.raises(ValueError, match="cannot contain"):
            ParseReport(
                relative_path="src/../main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                byte_length=100,
                root_node_type="module",
                diagnostics=(),
            )

    def test_mutable_diagnostics_input_converted(self) -> None:
        """A mutable list passed as diagnostics should be converted to tuple."""
        d1 = ParseDiagnostic(
            kind=ParseDiagnosticKind.SYNTAX_ERROR,
            node_type="ERROR",
            span=_make_span(0, 5),
        )
        diagnostics_list = [d1]
        report = ParseReport(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            byte_length=100,
            root_node_type="module",
            diagnostics=diagnostics_list,  # type: ignore[arg-type]
        )
        assert isinstance(report.diagnostics, tuple)

    def test_unsorted_diagnostics_rejected(self) -> None:
        d1 = ParseDiagnostic(
            kind=ParseDiagnosticKind.SYNTAX_ERROR,
            node_type="ERROR",
            span=_make_span(10, 15),
        )
        d2 = ParseDiagnostic(
            kind=ParseDiagnosticKind.MISSING_NODE,
            node_type="identifier",
            span=_make_span(0, 5),
        )
        with pytest.raises(ValueError, match="must be sorted"):
            ParseReport(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                byte_length=100,
                root_node_type="module",
                diagnostics=(d1, d2),
            )

    def test_immutable(self) -> None:
        report = ParseReport(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            byte_length=100,
            root_node_type="module",
            diagnostics=(),
        )
        with pytest.raises(FrozenInstanceError):
            report.relative_path = "other"  # type: ignore[misc]

    def test_sorting_by_kind_when_spans_equal(self) -> None:
        """When byte ranges are equal, diagnostics sort by kind then node_type."""
        d1 = ParseDiagnostic(
            kind=ParseDiagnosticKind.MISSING_NODE,
            node_type="expression",
            span=_make_span(0, 5),
        )
        d2 = ParseDiagnostic(
            kind=ParseDiagnosticKind.SYNTAX_ERROR,
            node_type="ERROR",
            span=_make_span(0, 5),
        )
        # missing_node < syntax_error lexicographically
        report = ParseReport(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            byte_length=100,
            root_node_type="module",
            diagnostics=(d1, d2),
        )
        assert report.diagnostics[0].kind == ParseDiagnosticKind.MISSING_NODE
        assert report.diagnostics[1].kind == ParseDiagnosticKind.SYNTAX_ERROR


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class TestExceptions:
    def test_source_parse_error(self) -> None:
        err = SourceParseError("test message")
        assert str(err) == "test message"
        assert isinstance(err, Exception)

    def test_unsupported_parse_language_error(self) -> None:
        err = UnsupportedParseLanguageError("test message")
        assert str(err) == "test message"
        assert isinstance(err, Exception)


class TestValidationEnforcement:
    def test_source_point_bool_rejected(self) -> None:
        with pytest.raises(TypeError, match="integer"):
            SourcePoint(row=True, column=1)  # type: ignore
        with pytest.raises(TypeError, match="integer"):
            SourcePoint(row=1, column=False)  # type: ignore

    def test_source_span_bool_rejected(self) -> None:
        pt = SourcePoint(0, 0)
        with pytest.raises(TypeError, match="integer"):
            SourceSpan(start_byte=True, end_byte=10, start_point=pt, end_point=pt)  # type: ignore
        with pytest.raises(TypeError, match="integer"):
            SourceSpan(start_byte=0, end_byte=False, start_point=pt, end_point=pt)  # type: ignore

    def test_source_span_wrong_points_rejected(self) -> None:
        pt = SourcePoint(0, 0)
        with pytest.raises(TypeError, match="SourcePoint"):
            SourceSpan(start_byte=0, end_byte=10, start_point="invalid", end_point=pt)  # type: ignore
        with pytest.raises(TypeError, match="SourcePoint"):
            SourceSpan(start_byte=0, end_byte=10, start_point=pt, end_point="invalid")  # type: ignore

    def test_parse_diagnostic_invalid_types_rejected(self) -> None:
        span = SourceSpan(0, 10, SourcePoint(0, 0), SourcePoint(0, 10))
        with pytest.raises(TypeError, match="ParseDiagnosticKind"):
            ParseDiagnostic(kind="syntax_error", node_type="ERROR", span=span)  # type: ignore
        with pytest.raises(TypeError, match="string"):
            ParseDiagnostic(
                kind=ParseDiagnosticKind.SYNTAX_ERROR,
                node_type=123,  # type: ignore
                span=span,
            )
        with pytest.raises(TypeError, match="SourceSpan"):
            ParseDiagnostic(
                kind=ParseDiagnosticKind.SYNTAX_ERROR,
                node_type="ERROR",
                span="invalid",  # type: ignore
            )

    def test_parse_report_invalid_types_rejected(self) -> None:
        with pytest.raises(TypeError, match="SourceLanguage"):
            ParseReport(
                relative_path="src/main.py",
                language="PYTHON",  # type: ignore
                content_sha256=VALID_SHA256,
                byte_length=100,
                root_node_type="module",
                diagnostics=(),
            )
        with pytest.raises(TypeError, match="integer"):
            ParseReport(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                byte_length=True,  # type: ignore
                root_node_type="module",
                diagnostics=(),
            )
        with pytest.raises(TypeError, match="ParseDiagnostic"):
            ParseReport(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                byte_length=100,
                root_node_type="module",
                diagnostics=(123,),  # type: ignore
            )
        with pytest.raises(TypeError, match="string"):
            ParseReport(
                relative_path=123,  # type: ignore
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                byte_length=100,
                root_node_type="module",
                diagnostics=(),
            )
        with pytest.raises(TypeError, match="string"):
            ParseReport(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=123,  # type: ignore
                byte_length=100,
                root_node_type="module",
                diagnostics=(),
            )
        with pytest.raises(TypeError, match="string"):
            ParseReport(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                byte_length=100,
                root_node_type=123,  # type: ignore
                diagnostics=(),
            )
