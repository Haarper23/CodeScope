"""Tree-sitter based source parser implementation.

Implements SourceParserPort by parsing raw bytes with Tree-sitter and
producing immutable ParseReport domain objects. Tree-sitter Node and Tree
objects never escape this module.
"""

from __future__ import annotations

import posixpath

from tree_sitter import Parser

from codescope.application.parsing import ParseSource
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
from codescope.infrastructure.parsing.language_registry import (
    TreeSitterLanguageRegistry,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAX_DIAGNOSTICS: int = 100
"""Maximum number of diagnostics collected per parse. Beyond this limit the
parser stops collecting but does not raise an error."""

# Extension → SourceLanguage consistency mapping (lowercase)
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


class TreeSitterSourceParser:
    """Concrete parser that uses Tree-sitter to parse source bytes.

    Implements the SourceParserPort protocol. A new Tree-sitter Parser
    is created for each parse call — no shared mutable parser state.
    """

    def __init__(self, registry: TreeSitterLanguageRegistry | None = None) -> None:
        self._registry = registry or TreeSitterLanguageRegistry()

    def parse(self, source: ParseSource) -> ParseReport:
        """Parse source bytes and return an immutable ParseReport.

        Args:
            source: The parse request containing bytes and metadata.

        Returns:
            A ParseReport with bounded diagnostics.

        Raises:
            SourceParseError: If Tree-sitter cannot produce a syntax tree.
            UnsupportedParseLanguageError: If language/extension is invalid.
        """
        # Extract extension from relative_path and validate consistency
        ext = self._extract_extension(source.relative_path)
        self._validate_consistency(source.language, ext)

        # Resolve grammar
        ts_language = self._registry.get_language(source.language, ext)

        # Create a fresh parser per call (no shared mutable state)
        parser = Parser(ts_language)

        # Parse raw bytes — no UTF-8 decode or string conversion
        try:
            tree = parser.parse(source.content)
        except Exception:
            raise SourceParseError(
                "Source parser could not process the input"
            ) from None

        root = tree.root_node

        # Collect diagnostics iteratively
        diagnostics = self._collect_diagnostics(root)

        return ParseReport(
            relative_path=source.relative_path,
            language=source.language,
            content_sha256=source.content_sha256,
            byte_length=len(source.content),
            root_node_type=root.type,
            diagnostics=diagnostics,
        )

    def _extract_extension(self, relative_path: str) -> str:
        """Extract the file extension from a POSIX relative path."""
        _, ext = posixpath.splitext(relative_path)
        return ext

    def _validate_consistency(self, language: SourceLanguage, ext: str) -> None:
        """Validate that declared language matches the file extension."""
        ext_lower = ext.lower()
        expected = _EXTENSION_TO_LANGUAGE.get(ext_lower)
        if expected is None:
            raise UnsupportedParseLanguageError(
                "Requested language grammar is unavailable"
            )
        if expected != language:
            raise UnsupportedParseLanguageError(
                "Source language and extension are inconsistent"
            )

    def _collect_diagnostics(
        self,
        root_node: object,
    ) -> tuple[ParseDiagnostic, ...]:
        """Iteratively traverse the syntax tree collecting diagnostics.

        Uses an explicit stack instead of recursion to avoid stack overflow
        on deeply nested or malformed inputs. Stops collecting after
        MAX_DIAGNOSTICS diagnostics.

        Anonymous punctuation nodes are skipped.
        """
        # Short-circuit: if root has no errors, skip traversal
        if not getattr(root_node, "has_error", False):
            return ()

        diagnostics: list[ParseDiagnostic] = []
        # Use explicit stack for iterative DFS
        stack: list[object] = [root_node]

        while stack and len(diagnostics) < MAX_DIAGNOSTICS:
            node = stack.pop()

            node_type: str = getattr(node, "type", "")
            is_named: bool = getattr(node, "is_named", False)
            is_missing: bool = getattr(node, "is_missing", False)

            # Check for missing node (always named)
            if is_missing and node_type:
                diagnostics.append(
                    self._make_diagnostic(
                        ParseDiagnosticKind.MISSING_NODE, node_type, node
                    )
                )
            # Check for ERROR node
            elif node_type == "ERROR" and is_named:
                diagnostics.append(
                    self._make_diagnostic(
                        ParseDiagnosticKind.SYNTAX_ERROR, node_type, node
                    )
                )

            # Push children in reverse order for left-to-right DFS
            children: list[object] = getattr(node, "children", [])
            # Only traverse children if the subtree has errors
            if getattr(node, "has_error", False) or is_missing:
                for i in range(len(children) - 1, -1, -1):
                    stack.append(children[i])

        # Sort deterministically by (start_byte, end_byte, kind, node_type)
        diagnostics.sort(
            key=lambda d: (
                d.span.start_byte,
                d.span.end_byte,
                d.kind.value,
                d.node_type,
            )
        )

        # Deduplicate diagnostics (spec: do not produce duplicate diagnostics)
        seen: set[tuple[int, int, str, str]] = set()
        unique: list[ParseDiagnostic] = []
        for d in diagnostics:
            key = (d.span.start_byte, d.span.end_byte, d.kind.value, d.node_type)
            if key not in seen:
                seen.add(key)
                unique.append(d)

        return tuple(unique)

    def _make_diagnostic(
        self,
        kind: ParseDiagnosticKind,
        node_type: str,
        node: object,
    ) -> ParseDiagnostic:
        """Create a ParseDiagnostic from a Tree-sitter node.

        Maps Tree-sitter point/byte data to domain SourceSpan/SourcePoint.
        No raw source text is extracted.
        """
        start_byte: int = getattr(node, "start_byte", 0)
        end_byte: int = getattr(node, "end_byte", 0)
        start_point_raw: tuple[int, int] = getattr(node, "start_point", (0, 0))
        end_point_raw: tuple[int, int] = getattr(node, "end_point", (0, 0))

        return ParseDiagnostic(
            kind=kind,
            node_type=node_type,
            span=SourceSpan(
                start_byte=start_byte,
                end_byte=end_byte,
                start_point=SourcePoint(
                    row=start_point_raw[0],
                    column=start_point_raw[1],
                ),
                end_point=SourcePoint(
                    row=end_point_raw[0],
                    column=end_point_raw[1],
                ),
            ),
        )
