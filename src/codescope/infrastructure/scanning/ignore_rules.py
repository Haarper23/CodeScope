from pathlib import Path

from pathspec import GitIgnoreSpec

from codescope.domain.scanning import RepositoryScanError


class IgnoreEngine:
    """Handles ignore matching using .gitignore and .codescopeignore specs."""

    def __init__(
        self,
        gitignore_spec: GitIgnoreSpec | None,
        codescopeignore_spec: GitIgnoreSpec | None,
    ) -> None:
        self._gitignore_spec = gitignore_spec
        self._codescopeignore_spec = codescopeignore_spec

    @classmethod
    def load(cls, root_path: Path) -> "IgnoreEngine":
        """Load ignore configurations from the repository root.

        Args:
            root_path: The repository root directory.

        Returns:
            An IgnoreEngine instance.

        Raises:
            RepositoryScanError: If pattern parsing fails.
        """
        gitignore_spec = None
        codescopeignore_spec = None

        gitignore_path = root_path / ".gitignore"
        codescopeignore_path = root_path / ".codescopeignore"

        try:
            if gitignore_path.is_file():
                with open(gitignore_path, encoding="utf-8", errors="ignore") as f:
                    lines = f.read().splitlines()
                gitignore_spec = GitIgnoreSpec.from_lines(lines)
        except (OSError, UnicodeError) as e:
            raise RepositoryScanError("Ignore rules could not be loaded") from e

        try:
            if codescopeignore_path.is_file():
                with open(codescopeignore_path, encoding="utf-8", errors="ignore") as f:
                    lines = f.read().splitlines()
                codescopeignore_spec = GitIgnoreSpec.from_lines(lines)
        except (OSError, UnicodeError) as e:
            raise RepositoryScanError("Ignore rules could not be loaded") from e

        return cls(gitignore_spec, codescopeignore_spec)

    def is_ignored(self, relative_path: str) -> bool:
        """Check if a POSIX relative path is ignored by gitignore or codescopeignore.

        A path is ignored if:
        - It matches .gitignore patterns, OR
        - It matches .codescopeignore patterns.

        Note: .codescopeignore negation rules cannot override (unignore) a path
        that is already ignored by .gitignore.
        """
        if self._gitignore_spec and self._gitignore_spec.match_file(relative_path):
            return True

        if self._codescopeignore_spec and self._codescopeignore_spec.match_file(
            relative_path
        ):
            return True

        return False
