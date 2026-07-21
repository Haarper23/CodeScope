import hashlib
import os
from pathlib import Path
from typing import cast

import pytest

from codescope.application.indexing import (
    FileChangedDuringIndexError,
    FileReadError,
)
from codescope.domain.scanning import ScannedFile, SourceLanguage
from codescope.infrastructure.indexing.source_reader import SourceContentReader


@pytest.fixture
def temp_repo(tmp_path) -> Path:
    # Resolve to get the canonical path (no symlinks in tmp_path)
    return tmp_path.resolve()


def test_reads_valid_file_successfully(temp_repo):
    file_path = temp_repo / "main.py"
    content = b"print('Hello, world!')\n"
    file_path.write_bytes(content)

    expected_sha256 = hashlib.sha256(content).hexdigest()
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=len(content),
        content_sha256=expected_sha256,
    )

    reader = SourceContentReader()
    result = reader.read_source(temp_repo, descriptor)

    assert result.relative_path == "main.py"
    assert result.language == SourceLanguage.PYTHON
    assert result.content == content
    assert result.content_sha256 == expected_sha256
    assert result.byte_length == len(content)


def test_detects_hash_mismatch_as_changed(temp_repo):
    file_path = temp_repo / "main.py"
    content = b"print('Hello, world!')\n"
    file_path.write_bytes(content)

    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=len(content),
        content_sha256="a" * 64,  # wrong hash
    )

    reader = SourceContentReader()
    with pytest.raises(
        FileChangedDuringIndexError, match="File hash changed since scan"
    ):
        reader.read_source(temp_repo, descriptor)


def test_detects_size_mismatch_as_changed(temp_repo):
    file_path = temp_repo / "main.py"
    content = b"print('Hello, world!')\n"
    file_path.write_bytes(content)

    expected_sha256 = hashlib.sha256(content).hexdigest()
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=999,  # wrong size
        content_sha256=expected_sha256,
    )

    reader = SourceContentReader()
    with pytest.raises(
        FileChangedDuringIndexError, match="File size changed since scan"
    ):
        reader.read_source(temp_repo, descriptor)


class MockScannedFile:
    def __init__(
        self,
        relative_path,
        language=SourceLanguage.PYTHON,
        size_bytes=10,
        content_sha256="a" * 64,
    ):
        self.relative_path = relative_path
        self.language = language
        self.size_bytes = size_bytes
        self.content_sha256 = content_sha256


class MockStat:
    def __init__(self, mode, ino, dev, size, mtime, mtime_ns, file_attributes=0):
        self.st_mode = mode
        self.st_ino = ino
        self.st_dev = dev
        self.st_size = size
        self.st_mtime = mtime
        self.st_mtime_ns = mtime_ns
        self.st_file_attributes = file_attributes


def test_rejects_unsafe_relative_path(temp_repo):
    descriptor = cast(ScannedFile, MockScannedFile(relative_path="../main.py"))

    import re

    reader = SourceContentReader()
    msg = "Path cannot contain '..' segments"
    with pytest.raises(ValueError, match=re.escape(msg)):
        reader.read_source(temp_repo, descriptor)


def test_rejects_path_escaping_root(temp_repo):
    descriptor = cast(ScannedFile, MockScannedFile(relative_path="/etc/passwd"))

    reader = SourceContentReader()
    with pytest.raises(ValueError, match="Path cannot be absolute"):
        reader.read_source(temp_repo, descriptor)


def test_rejects_symlink_file(temp_repo):
    target_file = temp_repo / "target.py"
    target_file.write_bytes(b"content")

    link_path = temp_repo / "link.py"
    try:
        os.symlink(target_file, link_path)
    except OSError:
        pytest.skip("Symlink creation is not permitted on this platform/user context")

    descriptor = ScannedFile(
        relative_path="link.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )

    reader = SourceContentReader()
    with pytest.raises(FileReadError, match="Symbolic links are not supported"):
        reader.read_source(temp_repo, descriptor)


def test_rejects_oversized_file(temp_repo):
    file_path = temp_repo / "large.py"
    # Create file larger than 2 MiB
    limit = 2 * 1024 * 1024
    content = b"x" * (limit + 1)
    file_path.write_bytes(content)

    descriptor = ScannedFile(
        relative_path="large.py",
        language=SourceLanguage.PYTHON,
        size_bytes=len(content),
        content_sha256=hashlib.sha256(content).hexdigest(),
    )

    reader = SourceContentReader()
    # Pre-open lstat will catch size > 2 MiB
    with pytest.raises(FileReadError, match="File size exceeds 2 MiB limit"):
        reader.read_source(temp_repo, descriptor)


def test_handles_binary_and_invalid_utf8_as_bytes(temp_repo):
    file_path = temp_repo / "binary.py"
    # Invalid UTF-8 bytes mixed with binary
    content = b"\x80\xff\x00\x01hello"
    file_path.write_bytes(content)

    expected_sha256 = hashlib.sha256(content).hexdigest()
    descriptor = ScannedFile(
        relative_path="binary.py",
        language=SourceLanguage.PYTHON,
        size_bytes=len(content),
        content_sha256=expected_sha256,
    )

    reader = SourceContentReader()
    # Note: binary files are skipped by the scanner, but if we do read one
    # directly with the reader, it should read it successfully as bytes.
    result = reader.read_source(temp_repo, descriptor)
    assert result.content == content


def test_read_root_cannot_be_symlink(temp_repo):
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=10,
        content_sha256="a" * 64,
    )
    reader = SourceContentReader()
    import stat as stat_mod
    from unittest.mock import patch

    original_lstat = Path.lstat

    def mock_lstat(self_obj):
        if str(self_obj) == str(temp_repo):
            st = original_lstat(self_obj)
            return MockStat(
                mode=stat_mod.S_IFLNK,
                ino=st.st_ino,
                dev=st.st_dev,
                size=st.st_size,
                mtime=st.st_mtime,
                mtime_ns=getattr(st, "st_mtime_ns", 0),
            )
        return original_lstat(self_obj)

    with patch.object(Path, "lstat", mock_lstat):
        with pytest.raises(FileReadError, match="Repository root cannot be a symlink"):
            reader.read_source(temp_repo, descriptor)


def test_read_root_reparse_point_fail_closed(temp_repo):
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=10,
        content_sha256="a" * 64,
    )
    reader = SourceContentReader()
    from unittest.mock import patch

    original_lstat = Path.lstat

    def mock_lstat(self_obj):
        if str(self_obj) == str(temp_repo):
            st = original_lstat(self_obj)
            return MockStat(
                mode=st.st_mode,
                ino=st.st_ino,
                dev=st.st_dev,
                size=st.st_size,
                mtime=st.st_mtime,
                mtime_ns=getattr(st, "st_mtime_ns", 0),
                file_attributes=0x400,
            )
        return original_lstat(self_obj)

    with patch.object(Path, "lstat", mock_lstat):
        with pytest.raises(
            FileReadError, match="Repository root cannot be a reparse point"
        ):
            reader.read_source(temp_repo, descriptor)


def test_read_parent_symlink_fail_closed(temp_repo):
    nested_dir = temp_repo / "sub"
    nested_dir.mkdir()
    file_path = nested_dir / "main.py"
    file_path.write_bytes(b"content")

    descriptor = ScannedFile(
        relative_path="sub/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    import stat as stat_mod
    from unittest.mock import patch

    original_lstat = Path.lstat

    def mock_lstat(self_obj):
        if "sub" in str(self_obj) and not str(self_obj).endswith("main.py"):
            st = original_lstat(self_obj)
            return MockStat(
                mode=stat_mod.S_IFLNK,
                ino=st.st_ino,
                dev=st.st_dev,
                size=st.st_size,
                mtime=st.st_mtime,
                mtime_ns=getattr(st, "st_mtime_ns", 0),
            )
        return original_lstat(self_obj)

    with patch.object(Path, "lstat", mock_lstat):
        with pytest.raises(FileReadError, match="Symbolic links are not supported"):
            reader.read_source(temp_repo, descriptor)


def test_read_parent_reparse_point_fail_closed(temp_repo):
    nested_dir = temp_repo / "sub"
    nested_dir.mkdir()
    file_path = nested_dir / "main.py"
    file_path.write_bytes(b"content")

    descriptor = ScannedFile(
        relative_path="sub/main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    from unittest.mock import patch

    original_lstat = Path.lstat

    def mock_lstat(self_obj):
        if "sub" in str(self_obj) and not str(self_obj).endswith("main.py"):
            st = original_lstat(self_obj)
            return MockStat(
                mode=st.st_mode,
                ino=st.st_ino,
                dev=st.st_dev,
                size=st.st_size,
                mtime=st.st_mtime,
                mtime_ns=getattr(st, "st_mtime_ns", 0),
                file_attributes=0x400,
            )
        return original_lstat(self_obj)

    with patch.object(Path, "lstat", mock_lstat):
        with pytest.raises(
            FileReadError, match="Windows reparse points are not supported"
        ):
            reader.read_source(temp_repo, descriptor)


def test_read_root_must_be_directory(temp_repo):
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=10,
        content_sha256="a" * 64,
    )
    reader = SourceContentReader()
    from unittest.mock import patch

    with patch.object(Path, "is_dir", return_value=False):
        with pytest.raises(FileReadError, match="Repository root must be a directory"):
            reader.read_source(temp_repo, descriptor)


def test_read_root_does_not_exist():
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=10,
        content_sha256="a" * 64,
    )
    reader = SourceContentReader()
    with pytest.raises(FileReadError, match="Repository root does not exist"):
        reader.read_source(Path("/non/existent/path/for/sure"), descriptor)


def test_read_escapes_boundary(temp_repo):
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=10,
        content_sha256="a" * 64,
    )
    reader = SourceContentReader()
    from unittest.mock import patch

    with patch.object(Path, "relative_to", side_effect=ValueError("outside root")):
        with pytest.raises(FileReadError, match="Access denied"):
            reader.read_source(temp_repo, descriptor)


def test_read_lstat_fails(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    import inspect
    from unittest.mock import patch

    original_lstat = Path.lstat

    def mock_lstat(self_obj, *args, **kwargs):
        stack = inspect.stack()
        in_resolve = any(frame.function == "resolve" for frame in stack)
        if not in_resolve and "main.py" in str(self_obj):
            raise OSError("Access denied")
        return original_lstat(self_obj, *args, **kwargs)

    with patch.object(Path, "lstat", mock_lstat):
        with pytest.raises(FileReadError, match="Failed to retrieve file metadata"):
            reader.read_source(temp_repo, descriptor)


def test_read_weak_identity(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    import inspect
    from unittest.mock import patch

    original_lstat = Path.lstat

    def mock_lstat(self_obj, *args, **kwargs):
        stack = inspect.stack()
        in_resolve = any(frame.function == "resolve" for frame in stack)
        if not in_resolve and "main.py" in str(self_obj):
            stat_info = original_lstat(self_obj)
            return MockStat(
                mode=stat_info.st_mode,
                ino=0,
                dev=0,
                size=stat_info.st_size,
                mtime=stat_info.st_mtime,
                mtime_ns=getattr(stat_info, "st_mtime_ns", 1000),
                file_attributes=getattr(stat_info, "st_file_attributes", 0),
            )
        return original_lstat(self_obj, *args, **kwargs)

    with patch.object(Path, "lstat", mock_lstat):
        with pytest.raises(
            FileChangedDuringIndexError, match="Weak or unstable file identity"
        ):
            reader.read_source(temp_repo, descriptor)


def test_read_reparse_point(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    import inspect
    from unittest.mock import patch

    original_lstat = Path.lstat

    def mock_lstat(self_obj, *args, **kwargs):
        stack = inspect.stack()
        in_resolve = any(frame.function == "resolve" for frame in stack)
        if not in_resolve and "main.py" in str(self_obj):
            stat_info = original_lstat(self_obj)
            return MockStat(
                mode=stat_info.st_mode,
                ino=stat_info.st_ino,
                dev=stat_info.st_dev,
                size=stat_info.st_size,
                mtime=stat_info.st_mtime,
                mtime_ns=getattr(stat_info, "st_mtime_ns", 1000),
                file_attributes=0x400,
            )
        return original_lstat(self_obj, *args, **kwargs)

    with patch.object(Path, "lstat", mock_lstat):
        with pytest.raises(
            FileReadError, match="Windows reparse points are not supported"
        ):
            reader.read_source(temp_repo, descriptor)


def test_read_open_fails(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    import errno
    from unittest.mock import patch

    original_open = os.open

    def mock_open(path, *args, **kwargs):
        if "main.py" in str(path):
            err = OSError("Symlink loop")
            err.errno = errno.ELOOP
            raise err
        return original_open(path, *args, **kwargs)

    with patch("os.open", mock_open):
        with pytest.raises(FileReadError, match="Symlink or loop detected during open"):
            reader.read_source(temp_repo, descriptor)


def test_read_open_generic_error(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    from unittest.mock import patch

    original_open = os.open

    def mock_open(path, *args, **kwargs):
        if "main.py" in str(path):
            raise OSError("Generic error")
        return original_open(path, *args, **kwargs)

    with patch("os.open", mock_open):
        with pytest.raises(FileReadError, match="Failed to open file descriptor"):
            reader.read_source(temp_repo, descriptor)


def test_read_not_regular_file(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    import stat as stat_mod
    from unittest.mock import patch

    original_open = os.open
    target_fd = -1

    def mock_open(path, *args, **kwargs):
        nonlocal target_fd
        fd = original_open(path, *args, **kwargs)
        if "main.py" in str(path):
            target_fd = fd
        return fd

    original_fstat = os.fstat

    def mock_fstat(fd):
        if fd == target_fd and target_fd != -1:
            stat_info = original_fstat(fd)
            return MockStat(
                mode=stat_mod.S_IFDIR,
                ino=stat_info.st_ino,
                dev=stat_info.st_dev,
                size=stat_info.st_size,
                mtime=stat_info.st_mtime,
                mtime_ns=getattr(stat_info, "st_mtime_ns", 1000),
                file_attributes=getattr(stat_info, "st_file_attributes", 0),
            )
        return original_fstat(fd)

    with patch("os.open", mock_open), patch("os.fstat", mock_fstat):
        with pytest.raises(FileReadError, match="Not a regular file"):
            reader.read_source(temp_repo, descriptor)


def test_read_identity_changed_on_open(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    from unittest.mock import patch

    original_open = os.open
    target_fd = -1

    def mock_open(path, *args, **kwargs):
        nonlocal target_fd
        fd = original_open(path, *args, **kwargs)
        if "main.py" in str(path):
            target_fd = fd
        return fd

    original_fstat = os.fstat

    def mock_fstat(fd):
        if fd == target_fd and target_fd != -1:
            stat_info = original_fstat(fd)
            return MockStat(
                mode=stat_info.st_mode,
                ino=stat_info.st_ino + 123,
                dev=stat_info.st_dev,
                size=stat_info.st_size,
                mtime=stat_info.st_mtime,
                mtime_ns=getattr(stat_info, "st_mtime_ns", 1000),
                file_attributes=getattr(stat_info, "st_file_attributes", 0),
            )
        return original_fstat(fd)

    with patch("os.open", mock_open), patch("os.fstat", mock_fstat):
        with pytest.raises(
            FileChangedDuringIndexError, match="File changed between check and open"
        ):
            reader.read_source(temp_repo, descriptor)


def test_read_reparse_point_on_open(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    from unittest.mock import patch

    original_open = os.open
    target_fd = -1

    def mock_open(path, *args, **kwargs):
        nonlocal target_fd
        fd = original_open(path, *args, **kwargs)
        if "main.py" in str(path):
            target_fd = fd
        return fd

    original_fstat = os.fstat

    def mock_fstat(fd):
        if fd == target_fd and target_fd != -1:
            stat_info = original_fstat(fd)
            return MockStat(
                mode=stat_info.st_mode,
                ino=stat_info.st_ino,
                dev=stat_info.st_dev,
                size=stat_info.st_size,
                mtime=stat_info.st_mtime,
                mtime_ns=getattr(stat_info, "st_mtime_ns", 1000),
                file_attributes=0x400,
            )
        return original_fstat(fd)

    with patch("os.open", mock_open), patch("os.fstat", mock_fstat):
        with pytest.raises(
            FileReadError, match="Reparse point detected on open handle"
        ):
            reader.read_source(temp_repo, descriptor)


def test_read_large_file_on_open(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    from unittest.mock import patch

    original_open = os.open
    target_fd = -1

    def mock_open(path, *args, **kwargs):
        nonlocal target_fd
        fd = original_open(path, *args, **kwargs)
        if "main.py" in str(path):
            target_fd = fd
        return fd

    original_fstat = os.fstat

    def mock_fstat(fd):
        if fd == target_fd and target_fd != -1:
            stat_info = original_fstat(fd)
            return MockStat(
                mode=stat_info.st_mode,
                ino=stat_info.st_ino,
                dev=stat_info.st_dev,
                size=3 * 1024 * 1024,
                mtime=stat_info.st_mtime,
                mtime_ns=getattr(stat_info, "st_mtime_ns", 1000),
                file_attributes=getattr(stat_info, "st_file_attributes", 0),
            )
        return original_fstat(fd)

    with (
        patch("os.open", mock_open),
        patch("os.fstat", mock_fstat),
        patch(
            "codescope.infrastructure.indexing.source_reader._compare_stats",
            return_value=True,
        ),
    ):
        with pytest.raises(
            FileReadError, match="File size exceeds limit on open handle"
        ):
            reader.read_source(temp_repo, descriptor)


def test_read_swapped_after_read(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    from unittest.mock import patch

    original_lstat = Path.lstat
    original_open = os.open
    open_called = False

    def mock_open(path, *args, **kwargs):
        nonlocal open_called
        if "main.py" in str(path):
            open_called = True
        return original_open(path, *args, **kwargs)

    def mock_lstat(self_obj, *args, **kwargs):
        if "main.py" in str(self_obj) and open_called:
            raise OSError("Deleted")
        return original_lstat(self_obj, *args, **kwargs)

    with patch("os.open", mock_open), patch.object(Path, "lstat", mock_lstat):
        with pytest.raises(
            FileChangedDuringIndexError, match="File swapped or deleted after read"
        ):
            reader.read_source(temp_repo, descriptor)


def test_rejects_symlink_mocked(temp_repo):
    file_path = temp_repo / "main.py"
    file_path.write_bytes(b"content")
    descriptor = ScannedFile(
        relative_path="main.py",
        language=SourceLanguage.PYTHON,
        size_bytes=7,
        content_sha256=hashlib.sha256(b"content").hexdigest(),
    )
    reader = SourceContentReader()
    import inspect
    import stat as stat_mod
    from unittest.mock import patch

    original_lstat = Path.lstat

    def mock_lstat(self_obj, *args, **kwargs):
        stack = inspect.stack()
        in_resolve = any(frame.function == "resolve" for frame in stack)
        if not in_resolve and "main.py" in str(self_obj):
            stat_info = original_lstat(self_obj)
            return MockStat(
                mode=stat_mod.S_IFLNK,
                ino=stat_info.st_ino,
                dev=stat_info.st_dev,
                size=stat_info.st_size,
                mtime=stat_info.st_mtime,
                mtime_ns=getattr(stat_info, "st_mtime_ns", 1000),
                file_attributes=getattr(stat_info, "st_file_attributes", 0),
            )
        return original_lstat(self_obj, *args, **kwargs)

    with patch.object(Path, "lstat", mock_lstat):
        with pytest.raises(FileReadError, match="Symbolic links are not supported"):
            reader.read_source(temp_repo, descriptor)
