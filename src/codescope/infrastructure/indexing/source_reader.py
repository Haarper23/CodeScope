"""Concrete infrastructure source code reader with TOCTOU protection.

Implements SourceContentReaderPort by reading files using secure file descriptors.
Ensures that files are regular files, are within the root directory, do not contain
reparse points or symlinks, are under 2 MiB, and match the scanner fingerprint.
"""

import hashlib
import os
import stat
from pathlib import Path

from codescope.application.indexing import (
    FileChangedDuringIndexError,
    FileReadError,
    ReadSourceResult,
    SourceContentReaderPort,
)
from codescope.domain.scanning import ScannedFile, validate_posix_relative_path

MAX_FILE_SIZE = 2 * 1024 * 1024  # 2 MiB
HASH_BUFFER_SIZE = 65536
_WINDOWS_REPARSE_POINT_FLAG = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def _has_stable_file_identity(stat_info: os.stat_result) -> bool:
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


def _compare_stats(stat1: os.stat_result, stat2: os.stat_result) -> bool:
    if not _has_stable_file_identity(stat1) or not _has_stable_file_identity(stat2):
        return False

    dev1 = int(getattr(stat1, "st_dev", 0))
    dev2 = int(getattr(stat2, "st_dev", 0))
    if dev1 != dev2:
        return False

    ino1 = int(getattr(stat1, "st_ino", 0))
    ino2 = int(getattr(stat2, "st_ino", 0))
    if ino1 != ino2:
        return False

    if stat1.st_mode != stat2.st_mode:
        return False

    if stat1.st_size != stat2.st_size:
        return False

    mtime_ns1 = getattr(stat1, "st_mtime_ns", None)
    mtime_ns2 = getattr(stat2, "st_mtime_ns", None)
    if mtime_ns1 is not None and mtime_ns2 is not None:
        if mtime_ns1 != mtime_ns2:
            return False
    else:
        if stat1.st_mtime != stat2.st_mtime:
            return False

    return True


def _check_path_component(p: Path) -> None:
    try:
        st = p.lstat()
    except OSError as e:
        raise FileReadError("Failed to retrieve path component metadata.") from e

    if stat.S_ISLNK(st.st_mode):
        raise FileReadError("Symbolic links are not supported.")

    attr = getattr(st, "st_file_attributes", 0)
    if attr & _WINDOWS_REPARSE_POINT_FLAG:
        raise FileReadError("Windows reparse points are not supported.")


class SourceContentReader(SourceContentReaderPort):
    """Secure source reader implementing the SourceContentReaderPort."""

    def read_source(self, root: Path, descriptor: ScannedFile) -> ReadSourceResult:
        """Securely reads file contents from the root matching the descriptor."""
        p = Path(root)
        try:
            root_st = p.lstat()
        except OSError as e:
            raise FileReadError("Repository root does not exist.") from e

        if stat.S_ISLNK(root_st.st_mode):
            raise FileReadError("Repository root cannot be a symlink.")

        root_attr = getattr(root_st, "st_file_attributes", 0)
        if root_attr & _WINDOWS_REPARSE_POINT_FLAG:
            raise FileReadError("Repository root cannot be a reparse point.")

        try:
            canonical_root = p.resolve(strict=True)
        except OSError as e:
            raise FileReadError("Repository root does not exist.") from e

        if not canonical_root.is_dir():
            raise FileReadError("Repository root must be a directory.")

        # Validate relative path and prevent directory traversal
        validate_posix_relative_path(descriptor.relative_path)

        # Construct target path by joining pieces to prevent manipulation
        parts = [part for part in descriptor.relative_path.split("/") if part]
        target_path = canonical_root.joinpath(*parts)

        # 1. Traverse and verify every directory component from root to target parent
        current_dir = canonical_root
        for part in parts[:-1]:
            current_dir = current_dir / part
            _check_path_component(current_dir)

        # 2. Resolve target parent directory and verify it is under canonical root
        parent_path = target_path.parent
        try:
            resolved_parent = parent_path.resolve(strict=True)
            resolved_parent.relative_to(canonical_root)
        except (ValueError, OSError) as e:
            raise FileReadError(
                "Access denied: file parent escapes repository boundaries."
            ) from e

        # 3. Get lstat of the final component BEFORE resolving it
        try:
            pre_lstat = target_path.lstat()
        except OSError as e:
            raise FileReadError("Failed to retrieve file metadata.") from e

        if not _has_stable_file_identity(pre_lstat):
            raise FileChangedDuringIndexError("Weak or unstable file identity.")

        if stat.S_ISLNK(pre_lstat.st_mode):
            raise FileReadError("Symbolic links are not supported.")

        pre_attr = getattr(pre_lstat, "st_file_attributes", 0)
        if pre_attr & _WINDOWS_REPARSE_POINT_FLAG:
            raise FileReadError("Windows reparse points are not supported.")

        if pre_lstat.st_size > MAX_FILE_SIZE:
            raise FileReadError("File size exceeds 2 MiB limit.")

        # 3. Resolve the target path securely now that final component is checked
        try:
            resolved_target = target_path.resolve(strict=True)
            resolved_target.relative_to(canonical_root)
        except (ValueError, OSError) as e:
            raise FileReadError(
                "Access denied: file escapes repository boundaries."
            ) from e

        # Open with descriptor protections
        fd = -1
        try:
            flags = os.O_RDONLY
            if hasattr(os, "O_BINARY"):
                flags |= int(getattr(os, "O_BINARY", 0))
            if hasattr(os, "O_NOFOLLOW"):
                flags |= int(getattr(os, "O_NOFOLLOW", 0))

            try:
                fd = os.open(resolved_target, flags)
            except OSError as e:
                import errno

                if e.errno in (errno.ELOOP, errno.EMLINK):
                    raise FileReadError("Symlink or loop detected during open.") from e
                raise FileReadError("Failed to open file descriptor.") from e

            # Retrieve fstat
            fstat_before = os.fstat(fd)
            if not _has_stable_file_identity(fstat_before):
                raise FileChangedDuringIndexError("Weak file identity on open handle.")

            if not stat.S_ISREG(fstat_before.st_mode):
                raise FileReadError("Not a regular file.")

            if not _compare_stats(pre_lstat, fstat_before):
                raise FileChangedDuringIndexError(
                    "File changed between check and open."
                )

            fb_attr = getattr(fstat_before, "st_file_attributes", 0)
            if fb_attr & _WINDOWS_REPARSE_POINT_FLAG:
                raise FileReadError("Reparse point detected on open handle.")

            if fstat_before.st_size > MAX_FILE_SIZE:
                raise FileReadError("File size exceeds limit on open handle.")

            # Chunked read and sha256 hashing
            sha256_hash = hashlib.sha256()
            content_chunks: list[bytes] = []
            total_bytes_read = 0

            while chunk := os.read(fd, HASH_BUFFER_SIZE):
                total_bytes_read += len(chunk)
                if total_bytes_read > MAX_FILE_SIZE:
                    raise FileReadError("File size limit exceeded during read.")
                sha256_hash.update(chunk)
                content_chunks.append(chunk)

            content = b"".join(content_chunks)
            hash_str = sha256_hash.hexdigest().lower()

            # Post-read verification
            fstat_after = os.fstat(fd)
            if not _has_stable_file_identity(fstat_after):
                raise FileChangedDuringIndexError("Weak file identity after read.")

            if not _compare_stats(fstat_before, fstat_after):
                raise FileChangedDuringIndexError("File changed during reading.")

            try:
                post_lstat = resolved_target.lstat()
            except OSError as e:
                raise FileChangedDuringIndexError(
                    "File swapped or deleted after read."
                ) from e

            if not _has_stable_file_identity(post_lstat):
                raise FileChangedDuringIndexError(
                    "Weak file identity on post-read validation."
                )

            if stat.S_ISLNK(post_lstat.st_mode):
                raise FileChangedDuringIndexError("Swapped to symlink post-read.")

            post_attr = getattr(post_lstat, "st_file_attributes", 0)
            if post_attr & _WINDOWS_REPARSE_POINT_FLAG:
                raise FileChangedDuringIndexError("Swapped to reparse point post-read.")

            if not _compare_stats(fstat_before, post_lstat):
                raise FileChangedDuringIndexError(
                    "File replaced or modified post-read."
                )

            # Reconcile size and fingerprint against scanner descriptor
            if total_bytes_read != descriptor.size_bytes:
                raise FileChangedDuringIndexError("File size changed since scan.")
            if hash_str != descriptor.content_sha256:
                raise FileChangedDuringIndexError("File hash changed since scan.")

            return ReadSourceResult(
                relative_path=descriptor.relative_path,
                language=descriptor.language,
                content=content,
                content_sha256=hash_str,
                byte_length=total_bytes_read,
            )

        except FileChangedDuringIndexError:
            raise
        except FileReadError:
            raise
        except OSError:
            # Shield raw exceptions and avoid path exposure
            raise FileReadError("Secure file read failed.") from None
        finally:
            if fd != -1:
                try:
                    os.close(fd)
                except OSError:
                    pass
