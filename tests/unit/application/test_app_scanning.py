from pathlib import Path

from codescope.application.scanning import (
    RepositoryScannerPort,
    ScanRepositoryUseCase,
)
from codescope.domain.scanning import ScanReport


class MockRepositoryScanner(RepositoryScannerPort):
    """Mock scanner implementation for testing application port coupling."""

    def __init__(self, expected_report: ScanReport) -> None:
        self.expected_report = expected_report
        self.called_with: Path | None = None

    def scan(self, root_path: Path) -> ScanReport:
        self.called_with = root_path
        return self.expected_report


def test_scan_repository_use_case_delegation() -> None:
    expected = ScanReport(
        files=(),
        skipped=(),
    )
    scanner = MockRepositoryScanner(expected)
    use_case = ScanRepositoryUseCase(scanner)
    path = Path("/mock/repo/root")

    result = use_case.execute(path)

    assert result == expected
    assert scanner.called_with == path
