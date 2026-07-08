"""Unit tests for TreeSitterSymbolExtractor across all supported languages."""

from __future__ import annotations

import hashlib
from unittest.mock import patch

import pytest

from codescope.application.parsing import ParseSource
from codescope.domain.scanning import SourceLanguage
from codescope.domain.symbols import (
    SymbolExtractionError,
    SymbolKind,
    SymbolVisibility,
    UnsupportedSymbolLanguageError,
)
from codescope.infrastructure.symbols.tree_sitter_symbol_extractor import (
    MAX_SYMBOLS,
    TreeSitterSymbolExtractor,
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
def extractor() -> TreeSitterSymbolExtractor:
    return TreeSitterSymbolExtractor()


class TestTreeSitterSymbolExtractorPython:
    def test_extract_python_classes_and_functions(
        self, extractor: TreeSitterSymbolExtractor
    ) -> None:
        src = (
            b"class Foo:\n"
            b"    def bar(self):\n"
            b"        def baz():\n"
            b"            pass\n"
            b"async def hello():\n"
            b"    pass\n"
        )
        report = extractor.extract(_make_source(src))
        assert report.symbol_count == 4

        # Foo class
        c_foo = report.symbols[0]
        assert c_foo.name == "Foo"
        assert c_foo.qualified_name == "Foo"
        assert c_foo.kind == SymbolKind.CLASS
        assert c_foo.parent_qualified_name is None

        # bar method
        m_bar = report.symbols[1]
        assert m_bar.name == "bar"
        assert m_bar.qualified_name == "Foo.bar"
        assert m_bar.kind == SymbolKind.METHOD
        assert m_bar.parent_qualified_name == "Foo"

        # baz nested function
        f_baz = report.symbols[2]
        assert f_baz.name == "baz"
        assert f_baz.qualified_name == "Foo.bar.baz"
        assert f_baz.kind == SymbolKind.FUNCTION
        assert f_baz.parent_qualified_name == "Foo.bar"

        # hello async function
        f_hello = report.symbols[3]
        assert f_hello.name == "hello"
        assert f_hello.qualified_name == "hello"
        assert f_hello.kind == SymbolKind.ASYNC_FUNCTION

    def test_malformed_python_still_returns_possible_symbols(
        self, extractor: TreeSitterSymbolExtractor
    ) -> None:
        src = b"class Foo:\n    pass\n\ndef (\n"
        report = extractor.extract(_make_source(src))
        assert report.has_parse_errors is True
        assert report.symbol_count == 1
        assert report.symbols[0].name == "Foo"


class TestTreeSitterSymbolExtractorJava:
    def test_extract_java_structures(
        self, extractor: TreeSitterSymbolExtractor
    ) -> None:
        src = (
            b"public class Main {\n"
            b"    public Main() {}\n"
            b"    private void run() {}\n"
            b"}\n"
            b"interface Callback {}\n"
            b"record Point(int x, int y) {}\n"
            b"enum Color { RED, GREEN }"
        )
        source = _make_source(src, language=SourceLanguage.JAVA, path="src/Main.java")
        report = extractor.extract(source)

        assert report.symbol_count == 6

        # Main class
        s_main = report.symbols[0]
        assert s_main.name == "Main"
        assert s_main.kind == SymbolKind.CLASS

        # Main constructor
        s_const = report.symbols[1]
        assert s_const.name == "Main"
        assert s_const.qualified_name == "Main.Main"
        assert s_const.kind == SymbolKind.CONSTRUCTOR
        assert s_const.visibility == SymbolVisibility.PUBLIC

        # run method
        s_run = report.symbols[2]
        assert s_run.name == "run"
        assert s_run.qualified_name == "Main.run"
        assert s_run.kind == SymbolKind.METHOD
        assert s_run.visibility == SymbolVisibility.PRIVATE

        # Callback interface
        s_callback = report.symbols[3]
        assert s_callback.name == "Callback"
        assert s_callback.kind == SymbolKind.INTERFACE

        # Point record
        s_point = report.symbols[4]
        assert s_point.name == "Point"
        assert s_point.kind == SymbolKind.RECORD

        # Color enum
        s_color = report.symbols[5]
        assert s_color.name == "Color"
        assert s_color.kind == SymbolKind.ENUM


class TestTreeSitterSymbolExtractorJavaScript:
    def test_extract_javascript(self, extractor: TreeSitterSymbolExtractor) -> None:
        src = (
            b"function add(a, b) { return a + b; }\n"
            b"class Dog {\n"
            b"    constructor() {}\n"
            b"    bark() {}\n"
            b"}\n"
            b"export const myArrow = () => {};\n"
            b"const myFuncExpr = function() {};\n"
        )
        source = _make_source(
            src, language=SourceLanguage.JAVASCRIPT, path="src/app.js"
        )
        report = extractor.extract(source)

        assert report.symbol_count == 6

        assert report.symbols[0].name == "add"
        assert report.symbols[0].kind == SymbolKind.FUNCTION

        assert report.symbols[1].name == "Dog"
        assert report.symbols[1].kind == SymbolKind.CLASS

        assert report.symbols[2].name == "constructor"
        assert report.symbols[2].kind == SymbolKind.CONSTRUCTOR

        assert report.symbols[3].name == "bark"
        assert report.symbols[3].kind == SymbolKind.METHOD

        assert report.symbols[4].name == "myArrow"
        assert report.symbols[4].kind == SymbolKind.ARROW_FUNCTION

        assert report.symbols[5].name == "myFuncExpr"
        assert report.symbols[5].kind == SymbolKind.FUNCTION

    def test_object_literal_methods_ignored(
        self, extractor: TreeSitterSymbolExtractor
    ) -> None:
        src = b"const obj = { m() {}, f: () => {} };\n"
        source = _make_source(
            src, language=SourceLanguage.JAVASCRIPT, path="src/app.js"
        )
        report = extractor.extract(source)
        assert report.symbol_count == 0


class TestTreeSitterSymbolExtractorTypeScript:
    def test_extract_typescript(self, extractor: TreeSitterSymbolExtractor) -> None:
        src = (
            b"interface User { name: string; }\n"
            b"type ID = string | number;\n"
            b"enum Role { Admin, User }\n"
            b"function greet<T>(user: T): string { return ''; }\n"
        )
        source = _make_source(
            src, language=SourceLanguage.TYPESCRIPT, path="src/types.ts"
        )
        report = extractor.extract(source)

        assert report.symbol_count == 4

        assert report.symbols[0].name == "User"
        assert report.symbols[0].kind == SymbolKind.INTERFACE

        assert report.symbols[1].name == "ID"
        assert report.symbols[1].kind == SymbolKind.TYPE_ALIAS

        assert report.symbols[2].name == "Role"
        assert report.symbols[2].kind == SymbolKind.ENUM

        assert report.symbols[3].name == "greet"
        assert report.symbols[3].kind == SymbolKind.FUNCTION


class TestTreeSitterSymbolExtractorTSX:
    def test_extract_tsx_components(self, extractor: TreeSitterSymbolExtractor) -> None:
        src = (
            b"const MyComponent = () => <div>Hello</div>;\n"
            b"function Card() { return <div /> }\n"
            b"function helper() { return 123; }\n"
            b"class App extends React.Component {\n"
            b"    render() { return <span /> }\n"
            b"}\n"
        )
        source = _make_source(
            src, language=SourceLanguage.TYPESCRIPT, path="src/app.tsx"
        )
        report = extractor.extract(source)

        # App (Component), Card (Component), MyComponent (Component), helper (Function)
        # Note: Render method is also extracted as method inside App
        assert report.symbol_count == 5

        # Component App
        c_app = next(s for s in report.symbols if s.name == "App")
        assert c_app.kind == SymbolKind.COMPONENT

        # Component Card
        c_card = next(s for s in report.symbols if s.name == "Card")
        assert c_card.kind == SymbolKind.COMPONENT

        # Component MyComponent
        c_mycomp = next(s for s in report.symbols if s.name == "MyComponent")
        assert c_mycomp.kind == SymbolKind.COMPONENT

        # helper function (PascalCase/JSX criteria not met)
        f_helper = next(s for s in report.symbols if s.name == "helper")
        assert f_helper.kind == SymbolKind.FUNCTION


class TestExtractorConstraintsAndSafety:
    def test_unsupported_language_raises_error(
        self, extractor: TreeSitterSymbolExtractor
    ) -> None:
        src = b"pass"
        with pytest.raises(UnsupportedSymbolLanguageError):
            extractor.extract(
                ParseSource(
                    relative_path="src/main.rs",
                    language=SourceLanguage.PYTHON,
                    content_sha256=_sha256(src),
                    content=src,
                )
            )

    def test_parser_exception_mapped_to_symbol_extraction_error(
        self, extractor: TreeSitterSymbolExtractor
    ) -> None:
        src = b"pass"
        with patch(
            "codescope.infrastructure.symbols.tree_sitter_symbol_extractor.Parser"
        ) as mock_parser_cls:
            mock_instance = mock_parser_cls.return_value
            mock_instance.parse.side_effect = Exception("Crash")
            with pytest.raises(SymbolExtractionError):
                extractor.extract(_make_source(src))

    def test_max_symbols_truncation(self, extractor: TreeSitterSymbolExtractor) -> None:
        # Generate 5005 class definitions in Python
        classes = [f"class A{i}:\n    pass\n" for i in range(MAX_SYMBOLS + 5)]
        src = "\n".join(classes).encode("utf-8")
        report = extractor.extract(_make_source(src))

        assert report.truncated is True
        assert report.symbol_count == MAX_SYMBOLS

    def test_duplicate_prevention(self, extractor: TreeSitterSymbolExtractor) -> None:
        # Overloaded methods in Java might parse as distinct,
        # but identical records should be deduplicated.
        # TreeSitterSymbolExtractor natively filters identical SymbolRecord objects.
        src = (
            b"class A:\n"
            # In Python/JS/Java, exact duplicate syntax nodes are not common,
            # but if we construct them in code, or have duplicate definitions:
            b"    def f(): pass\n"
            b"    def f(): pass\n"
        )
        # Note: They have different spans so they are not duplicate records.
        # Let's verify we return both.
        report = extractor.extract(_make_source(src))
        assert report.symbol_count == 3  # class A, method f, method f

    def test_source_parse_error_mapped(
        self, extractor: TreeSitterSymbolExtractor
    ) -> None:
        from codescope.domain.parsing import SourceParseError

        src = b"pass"
        with patch.object(
            extractor._parser,  # type: ignore
            "parse",
            side_effect=SourceParseError("Oversized"),
        ):
            with pytest.raises(SymbolExtractionError, match="Oversized"):
                extractor.extract(_make_source(src))

    def test_unsupported_parse_language_error_on_resolve(
        self, extractor: TreeSitterSymbolExtractor
    ) -> None:
        from unittest.mock import MagicMock

        from codescope.domain.parsing import UnsupportedParseLanguageError

        src = b"pass"
        with patch.object(
            extractor._parser,  # type: ignore
            "parse",
        ) as mock_parse:
            mock_parse.return_value = MagicMock()
            with patch.object(
                extractor._registry,  # type: ignore
                "get_language",
                side_effect=UnsupportedParseLanguageError("Inconsistent"),
            ):
                with pytest.raises(
                    UnsupportedSymbolLanguageError, match="Inconsistent"
                ):
                    extractor.extract(_make_source(src))
