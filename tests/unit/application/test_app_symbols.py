"""Unit tests for application layer symbol extraction."""

from unittest.mock import MagicMock

from codescope.application.parsing import ParseSource
from codescope.application.symbols import ExtractSymbolsUseCase
from codescope.domain.scanning import SourceLanguage
from codescope.domain.symbols import SymbolExtractionReport

VALID_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


class TestExtractSymbolsUseCase:
    def test_use_case_delegates_to_port(self) -> None:
        mock_port = MagicMock()
        mock_report = MagicMock(spec=SymbolExtractionReport)
        mock_port.extract.return_value = mock_report

        use_case = ExtractSymbolsUseCase(extractor=mock_port)
        source = ParseSource(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            content=b"pass",
        )

        result = use_case.execute(source)

        assert result is mock_report
        mock_port.extract.assert_called_once_with(source)
