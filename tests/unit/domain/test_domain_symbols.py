"""Unit tests for domain symbols models and constraints."""

from dataclasses import FrozenInstanceError
from types import MappingProxyType

import pytest

from codescope.domain.parsing import ParseReport, SourcePoint, SourceSpan
from codescope.domain.scanning import SourceLanguage
from codescope.domain.symbols import (
    SymbolExtractionReport,
    SymbolKind,
    SymbolRecord,
    SymbolVisibility,
)

VALID_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def _make_span(start_byte: int, end_byte: int) -> SourceSpan:
    return SourceSpan(
        start_byte=start_byte,
        end_byte=end_byte,
        start_point=SourcePoint(0, start_byte),
        end_point=SourcePoint(0, end_byte),
    )


def _make_report() -> ParseReport:
    return ParseReport(
        relative_path="src/main.py",
        language=SourceLanguage.PYTHON,
        content_sha256=VALID_SHA256,
        byte_length=100,
        root_node_type="module",
        diagnostics=(),
    )


class TestSymbolRecord:
    def test_valid_record(self) -> None:
        rec = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="Foo",
            qualified_name="Foo",
            span=_make_span(0, 50),
            name_span=_make_span(6, 9),
            parent_qualified_name=None,
            metadata={"lines": 10},
            visibility=SymbolVisibility.PUBLIC,
        )
        assert rec.name == "Foo"
        assert rec.visibility == SymbolVisibility.PUBLIC
        assert isinstance(rec.metadata, MappingProxyType)

    def test_invalid_path_rejected(self) -> None:
        with pytest.raises(ValueError, match="POSIX slashes"):
            SymbolRecord(
                relative_path="src\\main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
            )

    def test_invalid_language_type_rejected(self) -> None:
        with pytest.raises(TypeError, match="SourceLanguage"):
            SymbolRecord(
                relative_path="src/main.py",
                language="PYTHON",  # type: ignore
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
            )

    def test_invalid_kind_type_rejected(self) -> None:
        with pytest.raises(TypeError, match="SymbolKind"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind="class",  # type: ignore
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
            )

    def test_empty_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="Name cannot be empty"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
            )

    def test_too_long_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="Name length exceeds limit"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="a" * 257,
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
            )

    def test_empty_qualified_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="Qualified name cannot be empty"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
            )

    def test_too_long_qualified_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="Qualified name length exceeds limit"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="a" * 1025,
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
            )

    def test_invalid_span_type_rejected(self) -> None:
        with pytest.raises(TypeError, match="SourceSpan"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span="span",  # type: ignore
                name_span=_make_span(0, 10),
            )

    def test_invalid_name_span_type_rejected(self) -> None:
        with pytest.raises(TypeError, match="SourceSpan"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span="span",  # type: ignore
            )

    def test_name_span_outside_span_rejected(self) -> None:
        with pytest.raises(ValueError, match="lie within the symbol span bounds"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(5, 10),
                name_span=_make_span(0, 8),
            )

    def test_name_span_points_outside_span_points_rejected(self) -> None:
        span = SourceSpan(0, 10, SourcePoint(0, 0), SourcePoint(0, 10))
        name_span = SourceSpan(2, 8, SourcePoint(1, 2), SourcePoint(1, 8))
        with pytest.raises(ValueError, match="points must lie within"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=span,
                name_span=name_span,
            )

    def test_empty_parent_qualified_name_rejected(self) -> None:
        with pytest.raises(ValueError, match="cannot be empty"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
                parent_qualified_name="",
            )

    def test_invalid_parent_qualified_name_type_rejected(self) -> None:
        with pytest.raises(TypeError, match="string or None"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
                parent_qualified_name=123,  # type: ignore
            )

    def test_invalid_metadata_type_rejected(self) -> None:
        with pytest.raises(TypeError, match="Metadata must be a mapping"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
                metadata=123,  # type: ignore
            )

    def test_invalid_metadata_keys_rejected(self) -> None:
        with pytest.raises(TypeError, match="Metadata keys must be strings"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
                metadata={1: "val"},  # type: ignore
            )

    def test_invalid_metadata_values_rejected(self) -> None:
        with pytest.raises(TypeError, match="Metadata values must be small scalar"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
                metadata={"val": [1, 2]},  # type: ignore
            )

    def test_immutable(self) -> None:
        rec = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="Foo",
            qualified_name="Foo",
            span=_make_span(0, 10),
            name_span=_make_span(0, 10),
        )
        with pytest.raises(FrozenInstanceError):
            rec.name = "Bar"  # type: ignore[misc]


class TestSymbolExtractionReport:
    def test_valid_report(self) -> None:
        pr = _make_report()
        sym = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="Foo",
            qualified_name="Foo",
            span=_make_span(0, 10),
            name_span=_make_span(0, 10),
        )
        rep = SymbolExtractionReport(
            parse_report=pr,
            symbols=(sym,),
            truncated=False,
        )
        assert rep.symbol_count == 1
        assert rep.has_symbols is True
        assert rep.has_parse_errors is False
        assert rep.truncated is False
        assert isinstance(rep.symbols, tuple)

    def test_invalid_parse_report_rejected(self) -> None:
        with pytest.raises(TypeError, match="Parse report must be a ParseReport"):
            SymbolExtractionReport(
                parse_report="report",  # type: ignore
                symbols=(),
                truncated=False,
            )

    def test_invalid_truncated_type_rejected(self) -> None:
        with pytest.raises(TypeError, match="Truncated must be a boolean"):
            SymbolExtractionReport(
                parse_report=_make_report(),
                symbols=(),
                truncated=0,  # type: ignore
            )

    def test_invalid_symbol_item_rejected(self) -> None:
        with pytest.raises(TypeError, match="SymbolRecord"):
            SymbolExtractionReport(
                parse_report=_make_report(),
                symbols=("symbol",),  # type: ignore
                truncated=False,
            )

    def test_sorting_invariant(self) -> None:
        pr = _make_report()
        s1 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="A",
            qualified_name="A",
            span=_make_span(10, 20),
            name_span=_make_span(10, 20),
        )
        s2 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="B",
            qualified_name="B",
            span=_make_span(0, 5),
            name_span=_make_span(0, 5),
        )
        rep = SymbolExtractionReport(
            parse_report=pr,
            symbols=(s1, s2),
            truncated=False,
        )
        # s2 starts at 0, s1 starts at 10. So s2 must sort before s1
        assert rep.symbols[0] == s2
        assert rep.symbols[1] == s1

    def test_symbols_list_converted_to_tuple(self) -> None:
        pr = _make_report()
        s1 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="A",
            qualified_name="A",
            span=_make_span(10, 20),
            name_span=_make_span(10, 20),
        )
        rep = SymbolExtractionReport(
            parse_report=pr,
            symbols=[s1],  # type: ignore
            truncated=False,
        )
        assert isinstance(rep.symbols, tuple)

    def test_exact_duplicates_deduplicated(self) -> None:
        pr = _make_report()
        s1 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="A",
            qualified_name="A",
            span=_make_span(0, 10),
            name_span=_make_span(0, 10),
            metadata={"x": 1},
        )
        s2 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="A",
            qualified_name="A",
            span=_make_span(0, 10),
            name_span=_make_span(0, 10),
            metadata={"x": 1},
        )
        rep = SymbolExtractionReport(
            parse_report=pr,
            symbols=(s1, s2),
            truncated=False,
        )
        assert rep.symbol_count == 1
        assert rep.symbols == (s1,)

    def test_different_points_retained(self) -> None:
        pr = _make_report()
        span1 = SourceSpan(
            start_byte=0,
            end_byte=10,
            start_point=SourcePoint(row=0, column=0),
            end_point=SourcePoint(row=0, column=10),
        )
        span2 = SourceSpan(
            start_byte=0,
            end_byte=10,
            start_point=SourcePoint(row=1, column=0),
            end_point=SourcePoint(row=1, column=10),
        )
        s1 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="A",
            qualified_name="A",
            span=span1,
            name_span=span1,
        )
        s2 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="A",
            qualified_name="A",
            span=span2,
            name_span=span2,
        )
        rep = SymbolExtractionReport(
            parse_report=pr,
            symbols=(s1, s2),
            truncated=False,
        )
        assert rep.symbol_count == 2
        assert s1 in rep.symbols
        assert s2 in rep.symbols

    def test_overload_retained(self) -> None:
        pr = _make_report()
        s1 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.METHOD,
            name="foo",
            qualified_name="foo",
            span=_make_span(0, 10),
            name_span=_make_span(0, 10),
        )
        s2 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.METHOD,
            name="foo",
            qualified_name="foo",
            span=_make_span(15, 25),
            name_span=_make_span(15, 20),
        )
        rep = SymbolExtractionReport(
            parse_report=pr,
            symbols=(s1, s2),
            truncated=False,
        )
        assert rep.symbol_count == 2
        assert s1 in rep.symbols
        assert s2 in rep.symbols

    def test_different_metadata_retained(self) -> None:
        pr = _make_report()
        s1 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="A",
            qualified_name="A",
            span=_make_span(0, 10),
            name_span=_make_span(0, 10),
            metadata={"x": 1},
        )
        s2 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="A",
            qualified_name="A",
            span=_make_span(0, 10),
            name_span=_make_span(0, 10),
            metadata={"x": 2},
        )
        rep = SymbolExtractionReport(
            parse_report=pr,
            symbols=(s1, s2),
            truncated=False,
        )
        assert rep.symbol_count == 2

    def test_sorting_retained_after_dedup(self) -> None:
        pr = _make_report()
        s1 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="Z",
            qualified_name="Z",
            span=_make_span(20, 30),
            name_span=_make_span(20, 30),
        )
        s2 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="A",
            qualified_name="A",
            span=_make_span(0, 10),
            name_span=_make_span(0, 10),
        )
        s3 = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="A",
            qualified_name="A",
            span=_make_span(0, 10),
            name_span=_make_span(0, 10),
        )
        rep = SymbolExtractionReport(
            parse_report=pr,
            symbols=(s1, s2, s3),
            truncated=False,
        )
        assert rep.symbols == (s2, s1)

    def test_metadata_mapping_proxy_retained(self) -> None:
        proxy = MappingProxyType({"lines": 10})
        rec = SymbolRecord(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            kind=SymbolKind.CLASS,
            name="Foo",
            qualified_name="Foo",
            span=_make_span(0, 10),
            name_span=_make_span(0, 10),
            metadata=proxy,
        )
        assert rec.metadata is proxy

    def test_invalid_types_rejected(self) -> None:
        with pytest.raises(TypeError, match="Relative path must be a string"):
            SymbolRecord(
                relative_path=123,  # type: ignore
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
            )

        with pytest.raises(TypeError, match="Visibility must be a SymbolVisibility"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
                visibility="public",  # type: ignore
            )

        with pytest.raises(TypeError, match="Name must be a string"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name=123,  # type: ignore
                qualified_name="Foo",
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
            )

        with pytest.raises(TypeError, match="Qualified name must be a string"):
            SymbolRecord(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                kind=SymbolKind.CLASS,
                name="Foo",
                qualified_name=123,  # type: ignore
                span=_make_span(0, 10),
                name_span=_make_span(0, 10),
            )
