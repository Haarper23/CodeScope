"""Tests for CodeScope CLI and import behavior."""

import importlib
import os
import runpy
import shutil
import subprocess
import sys
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

import codescope
from codescope.cli import app
from codescope.version import __version__

runner = CliRunner()


def get_codescope_executable() -> str:
    """Return the installed CodeScope console script path."""
    executable = shutil.which("codescope")
    assert executable is not None, "Installed codescope console script was not found"
    return executable


def test_import_side_effects() -> None:
    """Verify importing codescope has no side effects (no network or files created)."""
    codescope_dir = os.path.join(os.getcwd(), ".codescope")

    # Reload and verify no .codescope directory is created
    importlib.reload(codescope)
    assert not os.path.exists(codescope_dir), (
        "Importing codescope should not create .codescope directory"
    )


def test_cli_help_runner() -> None:
    """Verify codescope --help outputs the correct application documentation."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "CodeScope" in result.stdout
    assert "semantic codebase search" in result.stdout


def test_cli_version_runner() -> None:
    """Verify codescope version outputs the correct version using CliRunner."""
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_subprocess_m_help() -> None:
    """Verify invoking python -m codescope --help works as a subprocess."""
    result = subprocess.run(
        [sys.executable, "-m", "codescope", "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.returncode == 0
    assert "CodeScope" in result.stdout
    assert "semantic codebase search" in result.stdout


def test_subprocess_m_version() -> None:
    """Verify invoking python -m codescope version outputs the correct version."""
    result = subprocess.run(
        [sys.executable, "-m", "codescope", "version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.returncode == 0
    assert __version__ in result.stdout


def test_installed_executable_help() -> None:
    """Verify invoking the installed codescope CLI executable --help."""
    result = subprocess.run(
        [get_codescope_executable(), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.returncode == 0
    assert "CodeScope" in result.stdout
    assert "semantic codebase search" in result.stdout


def test_installed_executable_version() -> None:
    """Verify invoking the installed codescope CLI executable version."""
    result = subprocess.run(
        [get_codescope_executable(), "version"],
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.returncode == 0
    assert __version__ in result.stdout


def test_main_via_runpy() -> None:
    """Verify executing __main__.py directly using runpy to get coverage."""
    with patch.object(sys, "argv", ["codescope", "version"]):
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_module("codescope.__main__", run_name="__main__")
        assert excinfo.value.code == 0
