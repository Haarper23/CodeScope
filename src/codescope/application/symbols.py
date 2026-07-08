"""Application layer for symbol extraction.

Defines the port protocol and the use case for extracting symbols from ParseSource.
"""

from __future__ import annotations

from typing import Protocol

from codescope.application.parsing import ParseSource
from codescope.domain.symbols import SymbolExtractionReport


class SourceSymbolExtractorPort(Protocol):
    """Protocol for extracting symbols from ParseSource into a SymbolExtractionReport.

    Implementations must not leak Tree-sitter types into the domain/application layers.
    """

    def extract(self, source: ParseSource) -> SymbolExtractionReport:
        """Parse the given source, collect its symbols, and return an extraction report.

        Args:
            source: The parse request containing source bytes and metadata.

        Returns:
            A SymbolExtractionReport containing symbols.

        Raises:
            SymbolExtractionError: If the extractor cannot process the input.
            UnsupportedSymbolLanguageError: If the language is unsupported.
        """
        ...


class ExtractSymbolsUseCase:
    """Use case to extract symbols from a single source file.

    Delegates entirely to the SourceSymbolExtractorPort abstraction.
    Does not validate ParseSource again, nor leak source bytes or exceptions.
    """

    def __init__(self, extractor: SourceSymbolExtractorPort) -> None:
        self._extractor = extractor

    def execute(self, source: ParseSource) -> SymbolExtractionReport:
        """Execute the symbol extraction on the given source file.

        Args:
            source: The source request.

        Returns:
            A SymbolExtractionReport.
        """
        return self._extractor.extract(source)
