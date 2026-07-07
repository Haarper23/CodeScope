# pyright: reportUnknownParameterType=false, reportUnknownArgumentType=false, reportGeneralTypeIssues=false, reportUnknownMemberType=false, reportUnknownVariableType=false, reportAttributeAccessIssue=false
import builtins
from pathlib import Path

import pytest

from codescope.domain.scanning import RepositoryScanError
from codescope.infrastructure.scanning.ignore_rules import IgnoreEngine


def test_ignore_engine_no_files(tmp_path: Path) -> None:
    engine = IgnoreEngine.load(tmp_path)
    assert engine.is_ignored("src/main.py") is False
    assert engine.is_ignored("build/") is False


def test_ignore_engine_gitignore_rules(tmp_path: Path) -> None:
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("*.log\n/build/\n", encoding="utf-8")

    engine = IgnoreEngine.load(tmp_path)
    assert engine.is_ignored("error.log") is True
    assert engine.is_ignored("src/main.py") is False
    assert engine.is_ignored("build/temp.txt") is True


def test_ignore_engine_codescopeignore_rules(tmp_path: Path) -> None:
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("*.log\n", encoding="utf-8")
    codescopeignore = tmp_path / ".codescopeignore"
    codescopeignore.write_text("*.tmp\n", encoding="utf-8")

    engine = IgnoreEngine.load(tmp_path)
    assert engine.is_ignored("error.log") is True
    assert engine.is_ignored("test.tmp") is True
    assert engine.is_ignored("src/main.py") is False


def test_ignore_engine_cannot_override_git_ignore(tmp_path: Path) -> None:
    # .codescopeignore cannot unignore files ignored by .gitignore
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("*.log\n", encoding="utf-8")
    codescopeignore = tmp_path / ".codescopeignore"
    codescopeignore.write_text("!error.log\n", encoding="utf-8")

    engine = IgnoreEngine.load(tmp_path)
    assert engine.is_ignored("error.log") is True


def test_ignore_engine_safe_parse_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Trigger controlled RepositoryScanError upon filesystem read failures
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("*.log\n", encoding="utf-8")

    original_open = builtins.open

    def mock_open(file: any, *args: any, **kwargs: any) -> any:
        if str(file).endswith(".gitignore"):
            raise OSError("Filesystem access error")
        return original_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", mock_open)

    with pytest.raises(RepositoryScanError) as exc_info:
        IgnoreEngine.load(tmp_path)

    assert "Ignore rules could not be loaded" in str(exc_info.value)


def test_ignore_engine_codescopeignore_safe_parse_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    codescopeignore = tmp_path / ".codescopeignore"
    codescopeignore.write_text("*.tmp\n", encoding="utf-8")

    original_open = builtins.open

    def mock_open(file: any, *args: any, **kwargs: any) -> any:
        if str(file).endswith(".codescopeignore"):
            raise OSError("Filesystem access error")
        return original_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", mock_open)

    with pytest.raises(RepositoryScanError) as exc_info:
        IgnoreEngine.load(tmp_path)

    assert "Ignore rules could not be loaded" in str(exc_info.value)
