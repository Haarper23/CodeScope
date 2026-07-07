import hashlib
import os
import stat
from pathlib import Path

from codescope.application.scanning import RepositoryScannerPort
from codescope.domain.scanning import (
    InvalidRepositoryRootError,
    RepositoryScanError,
    ScannedFile,
    ScanReport,
    ScanSkipReason,
    SkippedEntry,
    SourceLanguage,
)
from codescope.infrastructure.scanning.ignore_rules import IgnoreEngine

MAX_FILE_SIZE = 2 * 1024 * 1024  # 2 MiB
BINARY_CHECK_SIZE = 1024
HASH_BUFFER_SIZE = 65536

_WINDOWS_REPARSE_POINT_FLAG = getattr(
    stat,
    "FILE_ATTRIBUTE_REPARSE_POINT",
    0x400,
)


class RepositoryScanner(RepositoryScannerPort):
    """Concrete implementation of RepositoryScannerPort with secure traversal.

    Provides protection against TOCTOU race conditions and traversal escape.
    """

    def scan(self, root_path: Path) -> ScanReport:
        """Scan the repository securely and produce a ScanReport.

        Args:
            root_path: The directory path of the repository root.

        Returns:
            A ScanReport containing successfully scanned files and skipped entries.

        Raises:
            InvalidRepositoryRootError: If root is invalid.
            RepositoryScanError: For traversal and filesystem exceptions.
        """
        p = Path(root_path)

        # The root itself must not be a symlink
        if p.is_symlink():
            raise InvalidRepositoryRootError("Repository root cannot be a symlink.")

        try:
            canonical_root = p.resolve(strict=True)
        except FileNotFoundError as e:
            raise InvalidRepositoryRootError("Repository root does not exist.") from e
        except OSError as e:
            raise InvalidRepositoryRootError(
                "Repository root cannot be accessed"
            ) from e

        if not canonical_root.is_dir():
            raise InvalidRepositoryRootError("Repository root must be a directory.")

        # Load gitignore and codescopeignore engine
        ignore_engine = IgnoreEngine.load(canonical_root)

        files: list[ScannedFile] = []
        skipped: list[SkippedEntry] = []

        self._traverse(canonical_root, canonical_root, ignore_engine, files, skipped)

        # Sort results deterministically by relative path
        files.sort(key=lambda x: x.relative_path)

        # Sort skipped deterministically by relative path and reason
        skipped.sort(key=lambda x: (x.relative_path, x.reason))

        return ScanReport(
            files=tuple(files),
            skipped=tuple(skipped),
        )

    def _has_stable_file_identity(self, stat_info: os.stat_result) -> bool:
        dev = getattr(stat_info, "st_dev", 0)
        ino = getattr(stat_info, "st_ino", 0)
        if dev is None or ino is None:
            return False
        try:
            if int(dev) <= 0 or int(ino) <= 0:
                return False
        except (ValueError, TypeError):
            return False
        return True

    def _compare_stats(self, stat1: os.stat_result, stat2: os.stat_result) -> bool:
        # Check stable identity first (fail-closed if identity is weak/zero)
        if not self._has_stable_file_identity(
            stat1
        ) or not self._has_stable_file_identity(stat2):
            return False

        # Compare dev and inode
        dev1 = int(getattr(stat1, "st_dev", 0))
        dev2 = int(getattr(stat2, "st_dev", 0))
        if dev1 != dev2:
            return False

        ino1 = int(getattr(stat1, "st_ino", 0))
        ino2 = int(getattr(stat2, "st_ino", 0))
        if ino1 != ino2:
            return False

        # Compare mode and size
        if stat1.st_mode != stat2.st_mode:
            return False
        if stat1.st_size != stat2.st_size:
            return False

        # Compare nanosecond mtimes if available, fallback to st_mtime
        mtime_ns1 = getattr(stat1, "st_mtime_ns", None)
        mtime_ns2 = getattr(stat2, "st_mtime_ns", None)
        if mtime_ns1 is not None and mtime_ns2 is not None:
            if mtime_ns1 != mtime_ns2:
                return False
        else:
            if stat1.st_mtime != stat2.st_mtime:
                return False

        return True

    def _scan_regular_file(self, entry_path: Path) -> tuple[int, str] | ScanSkipReason:
        # 1. Pre-open lstat metadata check
        try:
            pre_lstat = entry_path.lstat()
        except OSError:
            return ScanSkipReason.UNREADABLE

        # Fail-closed check for stable identity on pre_lstat
        if not self._has_stable_file_identity(pre_lstat):
            return ScanSkipReason.CHANGED_DURING_SCAN

        # Reject symlinks / reparse points before opening
        if stat.S_ISLNK(pre_lstat.st_mode):
            return ScanSkipReason.SYMLINK

        # Check for Windows reparse points safely using our named constant
        pre_attr = getattr(pre_lstat, "st_file_attributes", 0)
        if pre_attr & _WINDOWS_REPARSE_POINT_FLAG:
            return ScanSkipReason.SYMLINK

        # 2. Open file descriptor with no-follow protection
        flags = os.O_RDONLY
        if hasattr(os, "O_BINARY"):
            flags |= int(getattr(os, "O_BINARY", 0))
        if hasattr(os, "O_NOFOLLOW"):
            flags |= int(getattr(os, "O_NOFOLLOW", 0))

        fd = -1
        try:
            fd = os.open(entry_path, flags)

            # 3. Retrieve descriptor fstat metadata
            fstat_before = os.fstat(fd)

            # Fail-closed check for stable identity on fstat_before
            if not self._has_stable_file_identity(fstat_before):
                return ScanSkipReason.CHANGED_DURING_SCAN

            # 4. Verify it is a regular file
            if not stat.S_ISREG(fstat_before.st_mode):
                return ScanSkipReason.UNREADABLE

            # 5. Check if the descriptor points to the same pre-open target
            if not self._compare_stats(pre_lstat, fstat_before):
                return ScanSkipReason.CHANGED_DURING_SCAN

            fb_attr = getattr(fstat_before, "st_file_attributes", 0)
            if fb_attr & _WINDOWS_REPARSE_POINT_FLAG:
                return ScanSkipReason.SYMLINK

            # 6. Check size limit
            if fstat_before.st_size > MAX_FILE_SIZE:
                return ScanSkipReason.OVERSIZED

            # 7. Binary check (read first 1024 bytes)
            header = os.read(fd, BINARY_CHECK_SIZE)
            if b"\x00" in header:
                return ScanSkipReason.BINARY

            # 8. Reset descriptor offset to start
            os.lseek(fd, 0, os.SEEK_SET)

            # 9. Chunked SHA-256 calculation
            sha256_hash = hashlib.sha256()
            while chunk := os.read(fd, HASH_BUFFER_SIZE):
                sha256_hash.update(chunk)
            hash_str = sha256_hash.hexdigest().lower()

            # 10. fstat check after hashing
            fstat_after = os.fstat(fd)

            # Fail-closed check for stable identity on fstat_after
            if not self._has_stable_file_identity(fstat_after):
                return ScanSkipReason.CHANGED_DURING_SCAN

            if not self._compare_stats(fstat_before, fstat_after):
                return ScanSkipReason.CHANGED_DURING_SCAN

            # 11. Post-open lstat check on path to prevent late swap
            try:
                post_lstat = entry_path.lstat()
            except OSError:
                return ScanSkipReason.CHANGED_DURING_SCAN

            # Fail-closed check for stable identity on post_lstat
            if not self._has_stable_file_identity(post_lstat):
                return ScanSkipReason.CHANGED_DURING_SCAN

            if stat.S_ISLNK(post_lstat.st_mode):
                return ScanSkipReason.CHANGED_DURING_SCAN

            post_attr = getattr(post_lstat, "st_file_attributes", 0)
            if post_attr & _WINDOWS_REPARSE_POINT_FLAG:
                return ScanSkipReason.CHANGED_DURING_SCAN

            if not self._compare_stats(fstat_before, post_lstat):
                return ScanSkipReason.CHANGED_DURING_SCAN

            return fstat_before.st_size, hash_str

        except OSError as e:
            import errno

            if e.errno in (errno.ELOOP, errno.EMLINK):
                return ScanSkipReason.SYMLINK
            return ScanSkipReason.UNREADABLE
        finally:
            if fd != -1:
                try:
                    os.close(fd)
                except OSError:
                    pass

    def _traverse(
        self,
        current_dir: Path,
        canonical_root: Path,
        ignore_engine: IgnoreEngine,
        files: list[ScannedFile],
        skipped: list[SkippedEntry],
    ) -> None:
        try:
            entries = list(os.scandir(current_dir))
        except PermissionError:
            rel_dir = current_dir.relative_to(canonical_root).as_posix()
            if not rel_dir:
                rel_dir = "<root>"
            skipped.append(
                SkippedEntry(relative_path=rel_dir, reason=ScanSkipReason.UNREADABLE)
            )
            return
        except OSError as e:
            raise RepositoryScanError("Repository traversal failed") from e

        for entry in entries:
            entry_path = Path(entry.path)
            rel_path = entry_path.relative_to(canonical_root).as_posix()

            # Reject symlinks immediately (both directory and file symlinks)
            if entry.is_symlink():
                skipped.append(
                    SkippedEntry(relative_path=rel_path, reason=ScanSkipReason.SYMLINK)
                )
                continue

            if entry.is_dir():
                # Check mandatory exclusions for directories
                if self._is_mandatory_exclusion(entry.name, is_dir=True):
                    skipped.append(
                        SkippedEntry(
                            relative_path=rel_path,
                            reason=ScanSkipReason.MANDATORY_EXCLUSION,
                        )
                    )
                    continue

                # Ignore check for directory (pathspec matches dirs ending with '/')
                if ignore_engine.is_ignored(rel_path + "/") or ignore_engine.is_ignored(
                    rel_path
                ):
                    skipped.append(
                        SkippedEntry(
                            relative_path=rel_path,
                            reason=ScanSkipReason.IGNORED,
                        )
                    )
                    continue

                # Boundary validation before recursion
                try:
                    resolved_dir = entry_path.resolve(strict=True)
                    resolved_dir.relative_to(canonical_root)
                except (ValueError, OSError):
                    skipped.append(
                        SkippedEntry(
                            relative_path=rel_path,
                            reason=ScanSkipReason.OUTSIDE_ROOT,
                        )
                    )
                    continue

                self._traverse(
                    entry_path, canonical_root, ignore_engine, files, skipped
                )

            elif entry.is_file():
                self._process_file_path(
                    entry,
                    entry_path,
                    rel_path,
                    canonical_root,
                    ignore_engine,
                    files,
                    skipped,
                )
            else:
                # Socket, named pipe, device, etc.
                skipped.append(
                    SkippedEntry(
                        relative_path=rel_path, reason=ScanSkipReason.UNREADABLE
                    )
                )

    def _process_file_path(
        self,
        entry: os.DirEntry[str],
        entry_path: Path,
        rel_path: str,
        canonical_root: Path,
        ignore_engine: IgnoreEngine,
        files: list[ScannedFile],
        skipped: list[SkippedEntry],
    ) -> None:
        # Mandatory exclusion check for files
        if self._is_mandatory_exclusion(entry.name, is_dir=False):
            skipped.append(
                SkippedEntry(
                    relative_path=rel_path,
                    reason=ScanSkipReason.MANDATORY_EXCLUSION,
                )
            )
            return

        # Ignore rules check
        if ignore_engine.is_ignored(rel_path):
            skipped.append(
                SkippedEntry(relative_path=rel_path, reason=ScanSkipReason.IGNORED)
            )
            return

        # Boundary check
        try:
            resolved_path = entry_path.resolve(strict=True)
            resolved_path.relative_to(canonical_root)
        except (ValueError, OSError):
            skipped.append(
                SkippedEntry(relative_path=rel_path, reason=ScanSkipReason.OUTSIDE_ROOT)
            )
            return

        # Supported extension check
        ext = entry_path.suffix.lower()
        lang = self._map_extension_to_language(ext)
        if lang is None:
            skipped.append(
                SkippedEntry(
                    relative_path=rel_path,
                    reason=ScanSkipReason.UNSUPPORTED_EXTENSION,
                )
            )
            return

        # Perform secure fingerprinting & verification via descriptor helper
        result = self._scan_regular_file(entry_path)
        if isinstance(result, ScanSkipReason):
            skipped.append(SkippedEntry(relative_path=rel_path, reason=result))
        else:
            size_bytes, hash_str = result
            files.append(
                ScannedFile(
                    relative_path=rel_path,
                    language=lang,
                    size_bytes=size_bytes,
                    content_sha256=hash_str,
                )
            )

    def _is_mandatory_exclusion(self, name: str, is_dir: bool) -> bool:
        name_lower = name.lower()
        if is_dir:
            excluded_dirs = {
                ".git",
                ".codescope",
                "node_modules",
                ".venv",
                "venv",
                "__pycache__",
                ".pytest_cache",
                ".ruff_cache",
                ".mypy_cache",
                ".uv-cache",
                "dist",
                "build",
                "target",
                "coverage",
                ".idea",
                ".vscode",
            }
            return name_lower in excluded_dirs
        else:
            extensions = (".pem", ".key", ".p12", ".pfx", ".jks")
            if name_lower.endswith(extensions):
                return True
            if name_lower == ".env" or name_lower.startswith(".env."):
                return True
            if name_lower in ("id_rsa", "id_ed25519"):
                return True
            return False

    def _map_extension_to_language(self, ext: str) -> SourceLanguage | None:
        if ext in (".py", ".pyi"):
            return SourceLanguage.PYTHON
        elif ext == ".java":
            return SourceLanguage.JAVA
        elif ext in (".ts", ".tsx"):
            return SourceLanguage.TYPESCRIPT
        elif ext in (".js", ".jsx", ".mjs", ".cjs"):
            return SourceLanguage.JAVASCRIPT
        return None
