"""Entrypoint wrapper allowing execution via python -m codescope."""

from codescope.cli import app

if __name__ == "__main__":
    app()
