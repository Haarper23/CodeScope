"""Concrete implementation of the indexing pipeline wiring.

Assembles and exposes the full internal pipeline infrastructure, tying together
the RepositoryScanner, SourceContentReader, TreeSitterSourceParser, and
TreeSitterSymbolExtractor.
"""

from pathlib import Path

from codescope.application.indexing import IndexRepositoryUseCase
from codescope.domain.indexing import IndexPipelineReport
from codescope.infrastructure.indexing.source_reader import SourceContentReader
from codescope.infrastructure.parsing.language_registry import (
    TreeSitterLanguageRegistry,
)
from codescope.infrastructure.parsing.tree_sitter_parser import TreeSitterSourceParser
from codescope.infrastructure.scanning.repository_scanner import RepositoryScanner
from codescope.infrastructure.symbols.tree_sitter_symbol_extractor import (
    TreeSitterSymbolExtractor,
)


class IndexingPipeline:
    """Convenience class to run the repository indexing use case.

    Binds concrete infrastructure adapters to ports automatically.
    """

    def __init__(self, registry: TreeSitterLanguageRegistry | None = None) -> None:
        self._registry = registry or TreeSitterLanguageRegistry()
        self._scanner = RepositoryScanner()
        self._reader = SourceContentReader()
        self._parser = TreeSitterSourceParser(self._registry)
        self._extractor = TreeSitterSymbolExtractor(self._registry)
        self._use_case = IndexRepositoryUseCase(
            scanner=self._scanner,
            reader=self._reader,
            parser=self._parser,
            extractor=self._extractor,
        )

    def run(self, root_path: Path) -> IndexPipelineReport:
        """Runs indexing on the repository path and returns the report.

        Args:
            root_path: Path to the repository root directory.

        Returns:
            An IndexPipelineReport.
        """
        return self._use_case.execute(root_path)
