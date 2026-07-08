"""Tests for TreeSitterLanguageRegistry: grammar loading and extension mapping."""

from __future__ import annotations

import subprocess
import sys

import pytest
from tree_sitter import Language

from codescope.domain.parsing import UnsupportedParseLanguageError
from codescope.domain.scanning import SourceLanguage
from codescope.infrastructure.parsing.language_registry import (
    TreeSitterLanguageRegistry,
)


@pytest.fixture
def registry() -> TreeSitterLanguageRegistry:
    return TreeSitterLanguageRegistry()


# ---------------------------------------------------------------------------
# Grammar smoke tests — each grammar loads without error
# ---------------------------------------------------------------------------


class TestGrammarSmoke:
    def test_python_grammar_loads(self, registry: TreeSitterLanguageRegistry) -> None:
        lang = registry.get_language(SourceLanguage.PYTHON, ".py")
        assert isinstance(lang, Language)

    def test_java_grammar_loads(self, registry: TreeSitterLanguageRegistry) -> None:
        lang = registry.get_language(SourceLanguage.JAVA, ".java")
        assert isinstance(lang, Language)

    def test_javascript_grammar_loads(
        self, registry: TreeSitterLanguageRegistry
    ) -> None:
        lang = registry.get_language(SourceLanguage.JAVASCRIPT, ".js")
        assert isinstance(lang, Language)

    def test_typescript_grammar_loads(
        self, registry: TreeSitterLanguageRegistry
    ) -> None:
        lang = registry.get_language(SourceLanguage.TYPESCRIPT, ".ts")
        assert isinstance(lang, Language)

    def test_tsx_grammar_loads(self, registry: TreeSitterLanguageRegistry) -> None:
        lang = registry.get_language(SourceLanguage.TYPESCRIPT, ".tsx")
        assert isinstance(lang, Language)


# ---------------------------------------------------------------------------
# Extension mapping
# ---------------------------------------------------------------------------


class TestExtensionMapping:
    @pytest.mark.parametrize(
        ("ext", "language"),
        [
            (".py", SourceLanguage.PYTHON),
            (".pyi", SourceLanguage.PYTHON),
            (".java", SourceLanguage.JAVA),
            (".js", SourceLanguage.JAVASCRIPT),
            (".jsx", SourceLanguage.JAVASCRIPT),
            (".mjs", SourceLanguage.JAVASCRIPT),
            (".cjs", SourceLanguage.JAVASCRIPT),
            (".ts", SourceLanguage.TYPESCRIPT),
            (".tsx", SourceLanguage.TYPESCRIPT),
        ],
    )
    def test_supported_extensions(
        self,
        registry: TreeSitterLanguageRegistry,
        ext: str,
        language: SourceLanguage,
    ) -> None:
        lang = registry.get_language(language, ext)
        assert isinstance(lang, Language)

    def test_ts_and_tsx_use_different_grammars(
        self, registry: TreeSitterLanguageRegistry
    ) -> None:
        """TypeScript and TSX must resolve to different Language objects."""
        ts_lang = registry.get_language(SourceLanguage.TYPESCRIPT, ".ts")
        tsx_lang = registry.get_language(SourceLanguage.TYPESCRIPT, ".tsx")
        # They are different Language objects (different grammar)
        assert ts_lang is not tsx_lang

    @pytest.mark.parametrize(
        ("ext", "language"),
        [
            (".PY", SourceLanguage.PYTHON),
            (".Py", SourceLanguage.PYTHON),
            (".PYI", SourceLanguage.PYTHON),
            (".JAVA", SourceLanguage.JAVA),
            (".Java", SourceLanguage.JAVA),
            (".JS", SourceLanguage.JAVASCRIPT),
            (".JSX", SourceLanguage.JAVASCRIPT),
            (".MJS", SourceLanguage.JAVASCRIPT),
            (".CJS", SourceLanguage.JAVASCRIPT),
            (".TS", SourceLanguage.TYPESCRIPT),
            (".TSX", SourceLanguage.TYPESCRIPT),
        ],
    )
    def test_case_insensitive_extensions(
        self,
        registry: TreeSitterLanguageRegistry,
        ext: str,
        language: SourceLanguage,
    ) -> None:
        lang = registry.get_language(language, ext)
        assert isinstance(lang, Language)


# ---------------------------------------------------------------------------
# Language/extension mismatch
# ---------------------------------------------------------------------------


class TestLanguageExtensionMismatch:
    @pytest.mark.parametrize(
        ("ext", "wrong_language"),
        [
            (".py", SourceLanguage.JAVA),
            (".java", SourceLanguage.PYTHON),
            (".tsx", SourceLanguage.JAVASCRIPT),
            (".js", SourceLanguage.TYPESCRIPT),
            (".ts", SourceLanguage.PYTHON),
        ],
    )
    def test_mismatch_raises_error(
        self,
        registry: TreeSitterLanguageRegistry,
        ext: str,
        wrong_language: SourceLanguage,
    ) -> None:
        with pytest.raises(UnsupportedParseLanguageError, match="inconsistent"):
            registry.get_language(wrong_language, ext)

    def test_unknown_extension_raises_error(
        self, registry: TreeSitterLanguageRegistry
    ) -> None:
        with pytest.raises(UnsupportedParseLanguageError, match="unavailable"):
            registry.get_language(SourceLanguage.PYTHON, ".rs")

    def test_unsupported_language_raises_error(
        self, registry: TreeSitterLanguageRegistry
    ) -> None:
        from typing import cast

        with pytest.raises(UnsupportedParseLanguageError, match="unavailable"):
            registry._create_language(cast(SourceLanguage, "UNKNOWN"), ".py")  # type: ignore[reportPrivateUsage]


# ---------------------------------------------------------------------------
# Caching
# ---------------------------------------------------------------------------


class TestCaching:
    def test_same_language_returns_cached_object(
        self, registry: TreeSitterLanguageRegistry
    ) -> None:
        lang1 = registry.get_language(SourceLanguage.PYTHON, ".py")
        lang2 = registry.get_language(SourceLanguage.PYTHON, ".pyi")
        assert lang1 is lang2

    def test_js_and_jsx_share_grammar(
        self, registry: TreeSitterLanguageRegistry
    ) -> None:
        js_lang = registry.get_language(SourceLanguage.JAVASCRIPT, ".js")
        jsx_lang = registry.get_language(SourceLanguage.JAVASCRIPT, ".jsx")
        assert js_lang is jsx_lang


# ---------------------------------------------------------------------------
# Import safety
# ---------------------------------------------------------------------------


class TestImportSafety:
    def test_no_parse_on_import(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import codescope.infrastructure.parsing.language_registry; "
                    "print('ok')"
                ),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        assert "ok" in result.stdout
