"""Tree-sitter language registry for grammar resolution.

Maps (SourceLanguage, file extension) pairs to the correct Tree-sitter
Language object using precompiled grammar wheels. No C compiler or dynamic
library loading is involved.
"""

from __future__ import annotations

import tree_sitter_java as _ts_java
import tree_sitter_javascript as _ts_javascript
import tree_sitter_python as _ts_python
import tree_sitter_typescript as _ts_typescript
from tree_sitter import Language

from codescope.domain.parsing import UnsupportedParseLanguageError
from codescope.domain.scanning import SourceLanguage

# ---------------------------------------------------------------------------
# Extension → SourceLanguage mapping (case-insensitive)
# ---------------------------------------------------------------------------

_EXTENSION_TO_LANGUAGE: dict[str, SourceLanguage] = {
    ".py": SourceLanguage.PYTHON,
    ".pyi": SourceLanguage.PYTHON,
    ".java": SourceLanguage.JAVA,
    ".js": SourceLanguage.JAVASCRIPT,
    ".jsx": SourceLanguage.JAVASCRIPT,
    ".mjs": SourceLanguage.JAVASCRIPT,
    ".cjs": SourceLanguage.JAVASCRIPT,
    ".ts": SourceLanguage.TYPESCRIPT,
    ".tsx": SourceLanguage.TYPESCRIPT,
}

# ---------------------------------------------------------------------------
# Extensions that use TSX grammar instead of TypeScript grammar
# ---------------------------------------------------------------------------

_TSX_EXTENSIONS: frozenset[str] = frozenset({".tsx"})


class TreeSitterLanguageRegistry:
    """Resolves Tree-sitter Language objects for supported source languages.

    Language objects are cached after first creation (they are immutable).
    This class is not a global mutable singleton — each caller creates or
    receives its own registry instance.
    """

    def __init__(self) -> None:
        self._cache: dict[str, Language] = {}

    def get_language(
        self,
        language: SourceLanguage,
        extension: str,
    ) -> Language:
        """Return the Tree-sitter Language for the given language/extension.

        Args:
            language: The declared source language.
            extension: The file extension (e.g. ".py", ".tsx").
                       Matched case-insensitively.

        Returns:
            A Tree-sitter Language object.

        Raises:
            UnsupportedParseLanguageError: If the language is unsupported or
                the extension is inconsistent with the declared language.
        """
        ext_lower = extension.lower()

        # Validate that extension is known
        expected_language = _EXTENSION_TO_LANGUAGE.get(ext_lower)
        if expected_language is None:
            raise UnsupportedParseLanguageError(
                "Requested language grammar is unavailable"
            )

        # Validate consistency between declared language and extension
        if expected_language != language:
            raise UnsupportedParseLanguageError(
                "Source language and extension are inconsistent"
            )

        # Determine the cache key based on which grammar we need
        cache_key = self._grammar_key(language, ext_lower)

        if cache_key in self._cache:
            return self._cache[cache_key]

        ts_language = self._create_language(language, ext_lower)
        self._cache[cache_key] = ts_language
        return ts_language

    def _grammar_key(self, language: SourceLanguage, ext_lower: str) -> str:
        """Return a stable cache key for the grammar variant."""
        if language == SourceLanguage.TYPESCRIPT and ext_lower in _TSX_EXTENSIONS:
            return "tsx"
        return language.value

    def _create_language(self, language: SourceLanguage, ext_lower: str) -> Language:
        """Create a new Tree-sitter Language from the precompiled grammar."""
        if language == SourceLanguage.PYTHON:
            return Language(_ts_python.language())

        if language == SourceLanguage.JAVA:
            return Language(_ts_java.language())

        if language == SourceLanguage.JAVASCRIPT:
            return Language(_ts_javascript.language())

        if language == SourceLanguage.TYPESCRIPT:
            if ext_lower in _TSX_EXTENSIONS:
                return Language(_ts_typescript.language_tsx())
            return Language(_ts_typescript.language_typescript())

        raise UnsupportedParseLanguageError("Requested language grammar is unavailable")
