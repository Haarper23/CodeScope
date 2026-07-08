"""Tree-sitter based symbol extractor implementation.

Implements SourceSymbolExtractorPort by parsing raw bytes using Tree-sitter, running
language rules, and producing reports. Tree-sitter AST nodes/trees never escape.
"""

from __future__ import annotations

import posixpath

from tree_sitter import Parser

from codescope.application.parsing import ParseSource
from codescope.domain.parsing import (
    SourceParseError,
    UnsupportedParseLanguageError,
)
from codescope.domain.symbols import (
    SymbolExtractionError,
    SymbolExtractionReport,
    UnsupportedSymbolLanguageError,
)
from codescope.infrastructure.parsing.language_registry import (
    TreeSitterLanguageRegistry,
)
from codescope.infrastructure.parsing.tree_sitter_parser import (
    TreeSitterSourceParser,
)
from codescope.infrastructure.symbols.language_rules import extract_symbols_from_tree

MAX_SYMBOLS: int = 5000


class TreeSitterSymbolExtractor:
    """Concrete symbol extractor utilizing Tree-sitter for AST analysis."""

    def __init__(
        self,
        registry: TreeSitterLanguageRegistry | None = None,
    ) -> None:
        self._registry = registry or TreeSitterLanguageRegistry()
        self._parser = TreeSitterSourceParser(self._registry)

    def extract(self, source: ParseSource) -> SymbolExtractionReport:
        """Parse source bytes, execute extraction traversals, and return reports.

        Raises:
            SymbolExtractionError: If parser cannot process input.
            UnsupportedSymbolLanguageError: If language is unsupported or mismatched.
        """
        # Parse to validate constraints and obtain diagnostics report
        try:
            parse_report = self._parser.parse(source)
        except UnsupportedParseLanguageError as e:
            raise UnsupportedSymbolLanguageError(str(e)) from None
        except SourceParseError as e:
            raise SymbolExtractionError(str(e)) from None

        # Resolve tree-sitter language
        _, ext = posixpath.splitext(source.relative_path)
        try:
            ts_language = self._registry.get_language(source.language, ext)
        except UnsupportedParseLanguageError as e:
            raise UnsupportedSymbolLanguageError(str(e)) from None

        # Build tree representation for symbol extraction
        parser_ts = Parser(ts_language)
        try:
            tree = parser_ts.parse(source.content)
        except Exception:
            raise SymbolExtractionError("Parser could not parse source") from None

        # Traverse and map symbols
        records, truncated = extract_symbols_from_tree(
            tree.root_node,
            source.content,
            source.relative_path,
            source.language,
            max_symbols=MAX_SYMBOLS,
        )

        return SymbolExtractionReport(
            parse_report=parse_report,
            symbols=tuple(records),
            truncated=truncated,
        )
