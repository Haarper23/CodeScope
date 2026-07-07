from pathlib import Path
from typing import Protocol

from codescope.domain.scanning import ScanReport


class RepositoryScannerPort(Protocol):
    """Protocol for scanning a repository and producing a ScanReport.

    Application layer components interact with this abstraction without depending on
    the concrete infrastructure implementation.
    """

    def scan(self, root_path: Path) -> ScanReport:
        """Scan the repository at the given path.

        Args:
            root_path: The canonical path to the repository root.

        Returns:
            A ScanReport containing successfully scanned files and skipped entries.

        Raises:
            InvalidRepositoryRootError: If the root_path is invalid.
            RepositoryScanError: If scanning fails.
        """
        ...


class ScanRepositoryUseCase:
    """Use case to handle repository scanning."""

    def __init__(self, scanner: RepositoryScannerPort) -> None:
        self._scanner = scanner

    def execute(self, root_path: Path) -> ScanReport:
        """Execute the scan operation on a repository.

        Args:
            root_path: The path of the repository to scan.

        Returns:
            A ScanReport.
        """
        return self._scanner.scan(root_path)
