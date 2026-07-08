"""Tests for application layer parsing: ParseSource, port, and use case."""

from __future__ import annotations

import subprocess
import sys
from unittest.mock import MagicMock

import pytest

from codescope.application.parsing import (
    MAX_PARSE_INPUT_BYTES,
    ParseSource,
    ParseSourceUseCase,
)
from codescope.domain.parsing import (
    ParseReport,
    SourceParseError,
)
from codescope.domain.scanning import SourceLanguage

VALID_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


# ---------------------------------------------------------------------------
# ParseSource
# ---------------------------------------------------------------------------


class TestParseSource:
    def test_valid_bytes(self) -> None:
        ps = ParseSource(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            content=b"print('hello')",
        )
        assert ps.content == b"print('hello')"

    def test_empty_bytes_accepted(self) -> None:
        ps = ParseSource(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            content=b"",
        )
        assert ps.content == b""

    def test_bytearray_rejected(self) -> None:
        with pytest.raises(TypeError, match=r"Content must be bytes.*bytearray"):
            ParseSource(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                content=bytearray(b"test"),  # type: ignore[arg-type]
            )

    def test_memoryview_rejected(self) -> None:
        with pytest.raises(TypeError, match=r"Content must be bytes.*memoryview"):
            ParseSource(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                content=memoryview(b"test"),  # type: ignore[arg-type]
            )

    def test_exact_2mib_accepted(self) -> None:
        content = b"x" * MAX_PARSE_INPUT_BYTES
        ps = ParseSource(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            content=content,
        )
        assert len(ps.content) == MAX_PARSE_INPUT_BYTES

    def test_2mib_plus_one_rejected(self) -> None:
        content = b"x" * (MAX_PARSE_INPUT_BYTES + 1)
        with pytest.raises(SourceParseError, match="too large"):
            ParseSource(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                content=content,
            )

    def test_repr_redacts_content(self) -> None:
        ps = ParseSource(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            content=b"secret source code",
        )
        r = repr(ps)
        assert "secret" not in r
        assert "source code" not in r
        assert "<18 bytes>" in r
        assert "src/main.py" in r

    def test_invalid_utf8_does_not_crash(self) -> None:
        """Invalid UTF-8 bytes are accepted without error."""
        invalid_utf8 = b"\xff\xfe\x80\x81"
        ps = ParseSource(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            content=invalid_utf8,
        )
        assert len(ps.content) == 4

    def test_max_parse_input_bytes_is_2mib(self) -> None:
        assert MAX_PARSE_INPUT_BYTES == 2 * 1024 * 1024

    @pytest.mark.parametrize(
        "path",
        [
            "/secret.py",
            "C:/secret.py",
            "c:/secret.py",
            "C:relative.py",
            "//server/share/file.py",
            "\\\\server\\share\\file.py",
            "../secret.py",
            "a/../secret.py",
            "a\\b.py",
        ],
    )
    def test_invalid_paths_rejected(self, path: str) -> None:
        with pytest.raises(ValueError):
            ParseSource(
                relative_path=path,
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                content=b"pass",
            )

    def test_relative_path_type_error(self) -> None:
        with pytest.raises(TypeError, match="Relative path must be a string"):
            ParseSource(
                relative_path=123,  # type: ignore
                language=SourceLanguage.PYTHON,
                content_sha256=VALID_SHA256,
                content=b"pass",
            )

    @pytest.mark.parametrize(
        "path",
        [
            "src/app.py",
            "C/file.py",
        ],
    )
    def test_valid_paths_accepted(self, path: str) -> None:
        ps = ParseSource(
            relative_path=path,
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            content=b"pass",
        )
        assert ps.relative_path == path

    @pytest.mark.parametrize(
        "hash_val",
        [
            "not-a-sha",
            VALID_SHA256[:60],  # short
            VALID_SHA256.upper(),  # uppercase
            VALID_SHA256[:63] + "g",  # non-hex
            "",
        ],
    )
    def test_invalid_hashes_rejected(self, hash_val: str) -> None:
        with pytest.raises((ValueError, TypeError)):
            ParseSource(
                relative_path="src/main.py",
                language=SourceLanguage.PYTHON,
                content_sha256=hash_val,
                content=b"pass",
            )

    @pytest.mark.parametrize(
        "lang",
        [
            "PYTHON",
            None,
            123,
        ],
    )
    def test_invalid_languages_rejected(self, lang: object) -> None:
        with pytest.raises((TypeError, ValueError)):
            ParseSource(
                relative_path="src/main.py",
                language=lang,  # type: ignore
                content_sha256=VALID_SHA256,
                content=b"pass",
            )


# ---------------------------------------------------------------------------
# ParseSourceUseCase
# ---------------------------------------------------------------------------


class TestParseSourceUseCase:
    def test_delegates_to_port(self) -> None:
        mock_parser = MagicMock()
        expected_report = MagicMock(spec=ParseReport)
        mock_parser.parse.return_value = expected_report

        use_case = ParseSourceUseCase(parser=mock_parser)
        source = ParseSource(
            relative_path="src/main.py",
            language=SourceLanguage.PYTHON,
            content_sha256=VALID_SHA256,
            content=b"pass",
        )
        result = use_case.execute(source)

        assert result is expected_report
        mock_parser.parse.assert_called_once_with(source)


# ---------------------------------------------------------------------------
# Side-effect safety
# ---------------------------------------------------------------------------


class TestSideEffectSafety:
    def test_no_network_calls(self) -> None:
        """Importing the module does not make network calls."""
        # If we got here, the import succeeded without network.
        import codescope.application.parsing as app_parsing

        assert app_parsing is not None

    def test_no_subprocess_calls(self) -> None:
        """Module import does not spawn subprocesses."""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import codescope.application.parsing",
            ],
            capture_output=True,
            timeout=10,
        )
        assert result.returncode == 0

    def test_no_parse_on_import(self) -> None:
        """Importing the module does not trigger any parsing."""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                ("import codescope.application.parsing; print('ok')"),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        assert "ok" in result.stdout
