"""CLI entry point for CodeScope."""

import typer
from rich.console import Console

from codescope.version import __version__

app = typer.Typer(
    name="codescope",
    no_args_is_help=True,
)
console = Console()


@app.callback()
def main() -> None:
    """CodeScope: A local-first semantic codebase search developer tool."""
    pass


@app.command(name="version")
def version_cmd() -> None:
    """Display the application version."""
    console.print(f"CodeScope v{__version__}")


if __name__ == "__main__":
    app()
