import posixpath
import re
from dataclasses import dataclass
from enum import StrEnum


class SourceLanguage(StrEnum):
    PYTHON = "PYTHON"
    JAVA = "JAVA"
    TYPESCRIPT = "TYPESCRIPT"
    JAVASCRIPT = "JAVASCRIPT"


class ScanSkipReason(StrEnum):
    IGNORED = "ignored"
    MANDATORY_EXCLUSION = "mandatory_exclusion"
    SYMLINK = "symlink"
    OUTSIDE_ROOT = "outside_root"
    UNSUPPORTED_EXTENSION = "unsupported_extension"
    OVERSIZED = "oversized"
    BINARY = "binary"
    UNREADABLE = "unreadable"
    INVALID_ROOT = "invalid_root"
    CHANGED_DURING_SCAN = "changed_during_scan"


def _validate_posix_relative_path(path: str) -> None:
    if not path:
        raise ValueError("Path cannot be empty")

    # Platform-independent check for Windows drive letter or UNC prefix
    import pathlib

    drive = pathlib.PureWindowsPath(path).drive
    if drive:
        raise ValueError("Path cannot contain a Windows drive prefix or UNC share")

    if posixpath.isabs(path):
        raise ValueError("Path cannot be absolute")
    if path == ".":
        raise ValueError("Path cannot be '.'")
    if "\\" in path:
        raise ValueError("Path must use POSIX slashes, backslashes not allowed")

    segments = path.split("/")
    if ".." in segments:
        raise ValueError("Path cannot contain '..' segments")

    # Check that normalization matches the input value
    normalized = posixpath.normpath(path)
    if normalized != path:
        raise ValueError("Path must be in its normalized POSIX form")


@dataclass(frozen=True)
class ScannedFile:
    relative_path: str  # POSIX formatted relative path
    language: SourceLanguage
    size_bytes: int
    content_sha256: str  # lowercase hex string

    def __post_init__(self) -> None:
        _validate_posix_relative_path(self.relative_path)
        if self.size_bytes < 0:
            raise ValueError("File size cannot be negative")

        # Verify SHA-256 fingerprint: lowercase hex, exactly 64 characters
        if not re.match(r"^[0-9a-f]{64}$", self.content_sha256):
            raise ValueError("SHA-256 hash must be exactly 64 lowercase hex characters")


@dataclass(frozen=True)
class SkippedEntry:
    relative_path: str  # POSIX formatted relative path
    reason: ScanSkipReason

    def __post_init__(self) -> None:
        # "<root>" is a special allowed placeholder for root traversal errors
        if self.relative_path != "<root>":
            _validate_posix_relative_path(self.relative_path)


@dataclass(frozen=True)
class ScanReport:
    files: tuple[ScannedFile, ...]
    skipped: tuple[SkippedEntry, ...]

    def __post_init__(self) -> None:
        # Verify files are sorted by relative_path
        for i in range(len(self.files) - 1):
            if self.files[i].relative_path >= self.files[i + 1].relative_path:
                raise ValueError("ScanReport files must be sorted by relative_path")

        # Verify skipped are sorted by relative_path and reason
        for i in range(len(self.skipped) - 1):
            key_curr = (self.skipped[i].relative_path, self.skipped[i].reason)
            key_next = (self.skipped[i + 1].relative_path, self.skipped[i + 1].reason)
            if key_curr >= key_next:
                raise ValueError(
                    "ScanReport skipped must be sorted by relative_path and reason"
                )

    @property
    def scanned_file_count(self) -> int:
        return len(self.files)

    @property
    def skipped_entry_count(self) -> int:
        return len(self.skipped)


class InvalidRepositoryRootError(Exception):
    """Raised when the repository root is invalid.

    (missing, not a directory, or a symlink).
    """

    pass


class RepositoryScanError(Exception):
    """Raised when an error occurs during repository scanning."""

    pass
