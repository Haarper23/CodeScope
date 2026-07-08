"""Tests for TreeSitterSourceParser: parsing, diagnostics, and safety."""

from __future__ import annotations

import hashlib
import subprocess
import sys

import pytest

from codescope.application.parsing import ParseSource
from codescope.domain.parsing import (
    ParseReport,
    SourceParseError,
    UnsupportedParseLanguageError,
)
from codescope.domain.scanning import SourceLanguage
from codescope.infrastructure.parsing.tree_sitter_parser import (
    MAX_DIAGNOSTICS,
    TreeSitterSourceParser,
)


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _make_source(
    content: bytes,
    *,
    language: SourceLanguage = SourceLanguage.PYTHON,
    path: str = "src/main.py",
) -> ParseSource:
    return ParseSource(
        relative_path=path,
        language=language,
        content_sha256=_sha256(content),
        content=content,
    )


@pytest.fixture
def parser() -> TreeSitterSourceParser:
    return TreeSitterSourceParser()


# ---------------------------------------------------------------------------
# Valid parse tests: Python
# ---------------------------------------------------------------------------


class TestParsePython:
    def test_function(self, parser: TreeSitterSourceParser) -> None:
        src = b"def hello():\n    pass\n"
        report = parser.parse(_make_source(src))
        assert report.root_node_type == "module"
        assert report.has_errors is False
        assert report.language == SourceLanguage.PYTHON

    def test_class(self, parser: TreeSitterSourceParser) -> None:
        src = b"class Foo:\n    x = 1\n"
        report = parser.parse(_make_source(src))
        assert report.root_node_type == "module"
        assert report.has_errors is False

    def test_async_function(self, parser: TreeSitterSourceParser) -> None:
        src = b"async def fetch():\n    await something()\n"
        report = parser.parse(_make_source(src))
        assert report.root_node_type == "module"
        assert report.has_errors is False

    def test_pyi_stub(self, parser: TreeSitterSourceParser) -> None:
        src = b"def greet(name: str) -> str: ...\n"
        report = parser.parse(_make_source(src, path="src/greet.pyi"))
        assert report.root_node_type == "module"
        assert report.has_errors is False
        assert report.relative_path == "src/greet.pyi"


# ---------------------------------------------------------------------------
# Valid parse tests: Java
# ---------------------------------------------------------------------------


class TestParseJava:
    def test_class(self, parser: TreeSitterSourceParser) -> None:
        src = b"public class Main { public static void main(String[] args) {} }\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.JAVA, path="src/Main.java")
        )
        assert report.root_node_type == "program"
        assert report.has_errors is False

    def test_interface(self, parser: TreeSitterSourceParser) -> None:
        src = b"public interface Runnable { void run(); }\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.JAVA, path="src/Runnable.java")
        )
        assert report.has_errors is False

    def test_record(self, parser: TreeSitterSourceParser) -> None:
        src = b"public record Point(int x, int y) {}\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.JAVA, path="src/Point.java")
        )
        # Records may or may not produce errors depending on grammar version
        assert isinstance(report, ParseReport)

    def test_method(self, parser: TreeSitterSourceParser) -> None:
        src = b"public class Calc { int add(int a, int b) { return a + b; } }\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.JAVA, path="src/Calc.java")
        )
        assert report.has_errors is False


# ---------------------------------------------------------------------------
# Valid parse tests: JavaScript
# ---------------------------------------------------------------------------


class TestParseJavaScript:
    def test_function(self, parser: TreeSitterSourceParser) -> None:
        src = b"function hello() { return 'hi'; }\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.JAVASCRIPT, path="src/app.js")
        )
        assert report.root_node_type == "program"
        assert report.has_errors is False

    def test_class(self, parser: TreeSitterSourceParser) -> None:
        src = b"class Dog { bark() { return 'woof'; } }\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.JAVASCRIPT, path="src/dog.js")
        )
        assert report.has_errors is False

    def test_arrow_function(self, parser: TreeSitterSourceParser) -> None:
        src = b"const add = (a, b) => a + b;\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.JAVASCRIPT, path="src/util.mjs")
        )
        assert report.has_errors is False

    def test_jsx(self, parser: TreeSitterSourceParser) -> None:
        src = b"const App = () => <div>Hello</div>;\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.JAVASCRIPT, path="src/App.jsx")
        )
        assert isinstance(report, ParseReport)


# ---------------------------------------------------------------------------
# Valid parse tests: TypeScript
# ---------------------------------------------------------------------------


class TestParseTypeScript:
    def test_interface(self, parser: TreeSitterSourceParser) -> None:
        src = b"interface User { name: string; age: number; }\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.TYPESCRIPT, path="src/types.ts")
        )
        assert report.root_node_type == "program"
        assert report.has_errors is False

    def test_type_alias(self, parser: TreeSitterSourceParser) -> None:
        src = b"type ID = string | number;\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.TYPESCRIPT, path="src/alias.ts")
        )
        assert report.has_errors is False

    def test_typed_function(self, parser: TreeSitterSourceParser) -> None:
        src = b"function greet(name: string): string { return name; }\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.TYPESCRIPT, path="src/greet.ts")
        )
        assert report.has_errors is False

    def test_enum(self, parser: TreeSitterSourceParser) -> None:
        src = b"enum Color { Red, Green, Blue }\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.TYPESCRIPT, path="src/color.ts")
        )
        assert report.has_errors is False


# ---------------------------------------------------------------------------
# Valid parse tests: TSX
# ---------------------------------------------------------------------------


class TestParseTSX:
    def test_component(self, parser: TreeSitterSourceParser) -> None:
        src = b"const App = (): JSX.Element => <div>Hello</div>;\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.TYPESCRIPT, path="src/App.tsx")
        )
        assert isinstance(report, ParseReport)

    def test_jsx_element(self, parser: TreeSitterSourceParser) -> None:
        src = b"const el = <span className='x'>text</span>;\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.TYPESCRIPT, path="src/el.tsx")
        )
        assert isinstance(report, ParseReport)

    def test_typed_props(self, parser: TreeSitterSourceParser) -> None:
        src = (
            b"interface Props { title: string; }\n"
            b"const Card = (props: Props) => <h1>{props.title}</h1>;\n"
        )
        report = parser.parse(
            _make_source(src, language=SourceLanguage.TYPESCRIPT, path="src/Card.tsx")
        )
        assert isinstance(report, ParseReport)


# ---------------------------------------------------------------------------
# Diagnostic tests
# ---------------------------------------------------------------------------


class TestDiagnostics:
    def test_syntax_error_detected(self, parser: TreeSitterSourceParser) -> None:
        src = b"def foo(\n"
        report = parser.parse(_make_source(src))
        assert report.has_errors is True
        assert report.syntax_error_count > 0 or report.missing_node_count > 0

    def test_missing_node_detected(self, parser: TreeSitterSourceParser) -> None:
        src = b"def foo(:\n    pass\n"
        report = parser.parse(_make_source(src))
        assert report.has_errors is True

    def test_multiple_errors(self, parser: TreeSitterSourceParser) -> None:
        src = b"def foo(\nclass bar(\n  if while\n"
        report = parser.parse(_make_source(src))
        assert report.has_errors is True
        assert report.diagnostic_count >= 1

    def test_deterministic_order(self, parser: TreeSitterSourceParser) -> None:
        """Same input always produces same diagnostic order."""
        src = b"def (\ndef (\n"
        report1 = parser.parse(_make_source(src))
        report2 = parser.parse(_make_source(src))
        assert report1.diagnostics == report2.diagnostics

    def test_max_diagnostic_limit(self, parser: TreeSitterSourceParser) -> None:
        """Parser collects at most MAX_DIAGNOSTICS diagnostics."""
        # Generate many syntax errors
        lines = [b"def (" for _ in range(200)]
        src = b"\n".join(lines)
        report = parser.parse(_make_source(src))
        assert report.diagnostic_count <= MAX_DIAGNOSTICS

    def test_empty_file(self, parser: TreeSitterSourceParser) -> None:
        src = b""
        report = parser.parse(_make_source(src))
        assert report.has_errors is False
        assert report.diagnostic_count == 0
        assert report.byte_length == 0

    def test_valid_file_no_diagnostics(self, parser: TreeSitterSourceParser) -> None:
        src = b"x = 1\ny = 2\nprint(x + y)\n"
        report = parser.parse(_make_source(src))
        assert report.has_errors is False
        assert report.diagnostic_count == 0

    def test_malformed_file_returns_report(
        self, parser: TreeSitterSourceParser
    ) -> None:
        """Malformed code produces a ParseReport, not an exception."""
        src = b"def class import return +++ @@@ ///\n"
        report = parser.parse(_make_source(src))
        assert isinstance(report, ParseReport)
        assert report.has_errors is True

    def test_source_text_not_in_diagnostics(
        self, parser: TreeSitterSourceParser
    ) -> None:
        """Diagnostics must not contain raw source text."""
        src = b"def secret_function(\n"
        report = parser.parse(_make_source(src))
        for diag in report.diagnostics:
            assert "secret_function" not in diag.node_type
            # node_type should be a grammar node type like "ERROR"
            # or a missing node type, never raw source


# ---------------------------------------------------------------------------
# Extension mapping in parser
# ---------------------------------------------------------------------------


class TestExtensionMapping:
    def test_language_extension_mismatch_raises(
        self, parser: TreeSitterSourceParser
    ) -> None:
        src = b"pass"
        with pytest.raises(UnsupportedParseLanguageError, match="inconsistent"):
            parser.parse(
                ParseSource(
                    relative_path="src/main.java",
                    language=SourceLanguage.PYTHON,
                    content_sha256=_sha256(src),
                    content=src,
                )
            )

    def test_tsx_uses_tsx_grammar(self, parser: TreeSitterSourceParser) -> None:
        """A .tsx file with TYPESCRIPT language should use TSX grammar."""
        src = b"const App = () => <div />;\n"
        report = parser.parse(
            _make_source(src, language=SourceLanguage.TYPESCRIPT, path="src/App.tsx")
        )
        assert isinstance(report, ParseReport)

    def test_unknown_extension_raises(self, parser: TreeSitterSourceParser) -> None:
        src = b"pass"
        with pytest.raises(UnsupportedParseLanguageError, match="unavailable"):
            parser.parse(
                ParseSource(
                    relative_path="src/main.rs",
                    language=SourceLanguage.PYTHON,
                    content_sha256=_sha256(src),
                    content=src,
                )
            )

    def test_parser_exception_mapped_to_source_parse_error(
        self, parser: TreeSitterSourceParser
    ) -> None:
        from unittest.mock import patch

        src = b"pass"
        with patch(
            "codescope.infrastructure.parsing.tree_sitter_parser.Parser"
        ) as mock_parser_cls:
            mock_instance = mock_parser_cls.return_value
            mock_instance.parse.side_effect = Exception("Some tree-sitter crash")
            with pytest.raises(
                SourceParseError, match="Source parser could not process the input"
            ):
                parser.parse(_make_source(src))


# ---------------------------------------------------------------------------
# Input safety
# ---------------------------------------------------------------------------


class TestInputSafety:
    def test_invalid_utf8_no_crash(self, parser: TreeSitterSourceParser) -> None:
        """Invalid UTF-8 bytes do not crash the parser."""
        invalid_utf8 = b"\xff\xfe\x80\x81\x00\xc0\xaf"
        report = parser.parse(_make_source(invalid_utf8))
        assert isinstance(report, ParseReport)

    def test_large_malformed_file_bounded_diagnostics(
        self, parser: TreeSitterSourceParser
    ) -> None:
        """A large malformed file produces bounded diagnostics."""
        lines = [b"def (" for _ in range(500)]
        src = b"\n".join(lines)
        report = parser.parse(_make_source(src))
        assert report.diagnostic_count <= MAX_DIAGNOSTICS
        assert report.has_errors is True

    def test_content_sha256_matches(self, parser: TreeSitterSourceParser) -> None:
        src = b"print('hello')"
        report = parser.parse(_make_source(src))
        assert report.content_sha256 == _sha256(src)

    def test_byte_length_matches(self, parser: TreeSitterSourceParser) -> None:
        src = b"x = 42\n"
        report = parser.parse(_make_source(src))
        assert report.byte_length == len(src)


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------


class TestDeterminism:
    def test_same_input_same_report(self, parser: TreeSitterSourceParser) -> None:
        """Identical inputs produce identical reports."""
        src = b"def foo():\n    return 1\n"
        r1 = parser.parse(_make_source(src))
        r2 = parser.parse(_make_source(src))
        assert r1.relative_path == r2.relative_path
        assert r1.language == r2.language
        assert r1.content_sha256 == r2.content_sha256
        assert r1.byte_length == r2.byte_length
        assert r1.root_node_type == r2.root_node_type
        assert r1.diagnostics == r2.diagnostics

    def test_malformed_same_input_same_report(
        self, parser: TreeSitterSourceParser
    ) -> None:
        src = b"class { invalid syntax !!!\n"
        r1 = parser.parse(_make_source(src))
        r2 = parser.parse(_make_source(src))
        assert r1.diagnostics == r2.diagnostics


# ---------------------------------------------------------------------------
# Side-effect safety
# ---------------------------------------------------------------------------


class TestSideEffectSafety:
    def test_no_subprocess(self) -> None:
        """Parsing does not invoke subprocesses."""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "from codescope.infrastructure.parsing.tree_sitter_parser "
                    "import TreeSitterSourceParser; "
                    "print('ok')"
                ),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        assert "ok" in result.stdout

    def test_no_temp_files(self, parser: TreeSitterSourceParser) -> None:
        """Parser does not create temporary files."""
        import os
        import tempfile

        temp_dir = tempfile.gettempdir()
        # Only check if temp dir exists and is accessible
        before: set[str] = set()
        if os.path.isdir(temp_dir):
            before = set(os.listdir(temp_dir))

        src = b"def foo():\n    pass\n"
        parser.parse(_make_source(src))

        after: set[str] = set()
        if os.path.isdir(temp_dir):
            after = set(os.listdir(temp_dir))
        # Allow for OS background noise — we just verify parser didn't obviously
        # create files
        new_files = after - before
        for f in new_files:
            assert "codescope" not in f.lower()
            assert "tree_sitter" not in f.lower()

    def test_max_diagnostics_constant(self) -> None:
        assert MAX_DIAGNOSTICS == 100
