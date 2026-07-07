# pyright: reportUnknownParameterType=false, reportUnknownArgumentType=false, reportGeneralTypeIssues=false, reportUnknownMemberType=false, reportUnknownVariableType=false, reportAttributeAccessIssue=false
import hashlib
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from codescope.domain.scanning import (
    InvalidRepositoryRootError,
    RepositoryScanError,
    ScanSkipReason,
    SourceLanguage,
)
from codescope.infrastructure.scanning.repository_scanner import (
    MAX_FILE_SIZE,
    RepositoryScanner,
)

VALID_HASH = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


# ==========================================
# 1. Root Validation Tests
# ==========================================


def test_scan_non_existent_root() -> None:
    scanner = RepositoryScanner()
    with pytest.raises(InvalidRepositoryRootError) as exc:
        scanner.scan(Path("/non/existent/path/for/sure"))
    assert "does not exist" in str(exc.value)
    # Ensure raw absolute path is not leaked in the exception message
    assert "non/existent" not in str(exc.value)


def test_scan_file_as_root(tmp_path: Path) -> None:
    file_path = tmp_path / "regular_file.py"
    file_path.write_text("print('hello')", encoding="utf-8")

    scanner = RepositoryScanner()
    with pytest.raises(InvalidRepositoryRootError) as exc:
        scanner.scan(file_path)
    assert "must be a directory" in str(exc.value)


def test_scan_symlink_as_root(tmp_path: Path) -> None:
    scanner = RepositoryScanner()
    with patch.object(Path, "is_symlink", return_value=True):
        with pytest.raises(InvalidRepositoryRootError) as exc:
            scanner.scan(tmp_path / "link")
    assert "cannot be a symlink" in str(exc.value)


def test_scan_permission_error_on_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    p = tmp_path / "restricted"
    p.mkdir()

    def mock_resolve(*args: any, **kwargs: any) -> Path:
        raise PermissionError("Access Denied")

    monkeypatch.setattr(Path, "resolve", mock_resolve)

    scanner = RepositoryScanner()
    with pytest.raises(InvalidRepositoryRootError) as exc:
        scanner.scan(p)
    assert "Repository root cannot be accessed" in str(exc.value)
    # Ensure OS details or raw path are not leaked
    assert "Access Denied" not in str(exc.value)
    assert str(p) not in str(exc.value)


# ==========================================
# 2. Traversal & Directory Filtering Tests
# ==========================================


def test_scan_successful_traversal_and_deterministic_order(
    tmp_path: Path,
) -> None:
    # Setup folders and files
    (tmp_path / "dir_b").mkdir()
    (tmp_path / "dir_a").mkdir()

    file_b = tmp_path / "dir_b" / "b.py"
    file_a = tmp_path / "dir_a" / "a.py"
    file_root = tmp_path / "root.java"

    file_b.write_text("print('b')", encoding="utf-8")
    file_a.write_text("print('a')", encoding="utf-8")
    file_root.write_text("class Root {}", encoding="utf-8")

    # Unsupported extension
    unsupported = tmp_path / "dir_a" / "notes.txt"
    unsupported.write_text("some notes", encoding="utf-8")

    scanner = RepositoryScanner()
    report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 3
    assert report.skipped_entry_count == 1

    # Check deterministic sorting by relative POSIX paths
    assert report.files[0].relative_path == "dir_a/a.py"
    assert report.files[0].language == SourceLanguage.PYTHON
    assert report.files[1].relative_path == "dir_b/b.py"
    assert report.files[2].relative_path == "root.java"
    assert report.files[2].language == SourceLanguage.JAVA

    assert report.skipped[0].relative_path == "dir_a/notes.txt"
    assert report.skipped[0].reason == ScanSkipReason.UNSUPPORTED_EXTENSION


def test_scan_traversal_with_permission_denied_subdir(tmp_path: Path) -> None:
    sub_dir = tmp_path / "restricted_dir"
    sub_dir.mkdir()
    (sub_dir / "secret.py").write_text("print('secret')", encoding="utf-8")

    normal_file = tmp_path / "main.py"
    normal_file.write_text("print('main')", encoding="utf-8")

    scanner = RepositoryScanner()

    original_scandir = os.scandir

    def mock_scandir(path: str) -> any:
        if "restricted_dir" in str(path):
            raise PermissionError("Access denied to subdir")
        return original_scandir(path)

    with patch("os.scandir", mock_scandir):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 1
    assert report.files[0].relative_path == "main.py"

    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "restricted_dir"
    assert report.skipped[0].reason == ScanSkipReason.UNREADABLE


def test_scan_symlink_traversal_protection(tmp_path: Path) -> None:
    scanner = RepositoryScanner()

    mock_entry = MagicMock(spec=os.DirEntry)
    mock_entry.name = "symlink_dir"
    mock_entry.path = os.path.join(str(tmp_path), "symlink_dir")
    mock_entry.is_symlink.return_value = True

    with patch("os.scandir", return_value=[mock_entry]):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "symlink_dir"
    assert report.skipped[0].reason == ScanSkipReason.SYMLINK


# ==========================================
# 3. Exclusions & Ignore Rules Tests
# ==========================================


def test_mandatory_exclusions(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "main.py").write_text("print(1)", encoding="utf-8")

    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "package.js").write_text(
        "console.log(1)", encoding="utf-8"
    )

    env_file = tmp_path / ".env"
    env_file.write_text("SECRET=1", encoding="utf-8")

    env_dev_file = tmp_path / ".env.development"
    env_dev_file.write_text("SECRET=2", encoding="utf-8")

    key_file = tmp_path / "cert.pem"
    key_file.write_text("PEM KEY", encoding="utf-8")

    rsa_file = tmp_path / "id_rsa"
    rsa_file.write_text("RSA", encoding="utf-8")

    normal_file = tmp_path / "app.ts"
    normal_file.write_text("console.log(0)", encoding="utf-8")

    scanner = RepositoryScanner()
    report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 1
    assert report.files[0].relative_path == "app.ts"

    skipped_paths = [s.relative_path for s in report.skipped]
    assert ".git" in skipped_paths
    assert "node_modules" in skipped_paths
    assert ".env" in skipped_paths
    assert ".env.development" in skipped_paths
    assert "cert.pem" in skipped_paths
    assert "id_rsa" in skipped_paths

    for s in report.skipped:
        if s.relative_path in (
            ".git",
            "node_modules",
            ".env",
            ".env.development",
            "cert.pem",
            "id_rsa",
        ):
            assert s.reason == ScanSkipReason.MANDATORY_EXCLUSION


def test_mandatory_exclusion_cannot_be_negated(tmp_path: Path) -> None:
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("!.git/\n!node_modules/\n!.env\n", encoding="utf-8")

    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "a.js").write_text("1", encoding="utf-8")

    scanner = RepositoryScanner()
    report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    skipped_entries = {s.relative_path: s.reason for s in report.skipped}
    assert "node_modules" in skipped_entries
    assert skipped_entries["node_modules"] == ScanSkipReason.MANDATORY_EXCLUSION


def test_gitignore_and_codescopeignore_integration(tmp_path: Path) -> None:
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("*.js\n", encoding="utf-8")

    codescopeignore = tmp_path / ".codescopeignore"
    codescopeignore.write_text("*.ts\n", encoding="utf-8")

    f_js = tmp_path / "app.js"
    f_js.write_text("1", encoding="utf-8")

    f_ts = tmp_path / "app.ts"
    f_ts.write_text("2", encoding="utf-8")

    f_py = tmp_path / "app.py"
    f_py.write_text("3", encoding="utf-8")

    scanner = RepositoryScanner()
    report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 1
    assert report.files[0].relative_path == "app.py"

    skipped_reasons = {s.relative_path: s.reason for s in report.skipped}
    assert skipped_reasons["app.js"] == ScanSkipReason.IGNORED
    assert skipped_reasons["app.ts"] == ScanSkipReason.IGNORED


# ==========================================
# 4. File Suitability & Filtering Tests
# ==========================================


def test_case_insensitive_extensions(tmp_path: Path) -> None:
    f_upper = tmp_path / "main.PY"
    f_upper.write_text("print('upper')", encoding="utf-8")

    scanner = RepositoryScanner()
    report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 1
    assert report.files[0].relative_path == "main.PY"
    assert report.files[0].language == SourceLanguage.PYTHON


def test_oversized_file_rejection(tmp_path: Path) -> None:
    large_file = tmp_path / "large.py"
    with open(large_file, "wb") as f:
        f.write(b"a" * (MAX_FILE_SIZE + 1))

    exact_file = tmp_path / "exact.py"
    with open(exact_file, "wb") as f:
        f.write(b"a" * MAX_FILE_SIZE)

    scanner = RepositoryScanner()
    report = scanner.scan(tmp_path)

    scanned_paths = [sf.relative_path for sf in report.files]
    assert "exact.py" in scanned_paths
    assert "large.py" not in scanned_paths

    skipped_entries = {se.relative_path: se.reason for se in report.skipped}
    assert skipped_entries["large.py"] == ScanSkipReason.OVERSIZED


def test_binary_file_rejection(tmp_path: Path) -> None:
    binary_file = tmp_path / "bin.py"
    binary_file.write_bytes(b"print('hello')\x00")

    empty_file = tmp_path / "empty.py"
    empty_file.write_bytes(b"")

    scanner = RepositoryScanner()
    report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 1
    assert report.files[0].relative_path == "empty.py"
    assert report.files[0].size_bytes == 0

    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "bin.py"
    assert report.skipped[0].reason == ScanSkipReason.BINARY


# ==========================================
# 5. Fingerprint & TOCTOU Verification Tests
# ==========================================


def test_sha256_fingerprint_correctness(tmp_path: Path) -> None:
    content = b"def hello():\n    return 'world'"
    expected_hash = hashlib.sha256(content).hexdigest().lower()

    f = tmp_path / "hello.py"
    f.write_bytes(content)

    scanner = RepositoryScanner()
    report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 1
    assert report.files[0].content_sha256 == expected_hash


def test_file_identity_stat_mismatch_prevents_scan(tmp_path: Path) -> None:
    f = tmp_path / "swap.py"
    f.write_text("print('original')", encoding="utf-8")

    # Mock Path.lstat to return device=1, but os.fstat to return device=2
    # (simulating target swap)
    scanner = RepositoryScanner()
    original_open = os.open
    original_lstat = Path.lstat
    original_fstat = os.fstat
    test_fds = set()

    def mock_open(path: any, flags: int, mode: int = 0o777) -> int:
        fd = original_open(path, flags, mode)
        if "swap.py" in str(path):
            test_fds.add(fd)
        return fd

    def mock_lstat(self_obj: any, *args: any, **kwargs: any) -> any:
        res = original_lstat(self_obj)
        if "swap.py" in str(self_obj):
            mock_res = MagicMock(wraps=res)
            mock_res.st_dev = 1
            mock_res.st_ino = 100
            mock_res.st_mode = int(res.st_mode)
            mock_res.st_size = int(res.st_size)
            mock_res.st_mtime = res.st_mtime
            mock_res.st_mtime_ns = getattr(res, "st_mtime_ns", 1000)
            mock_res.st_file_attributes = 0
            return mock_res
        return res

    def mock_fstat(fd: int) -> any:
        res = original_fstat(fd)
        if fd in test_fds:
            mock_res = MagicMock(wraps=res)
            mock_res.st_mode = int(res.st_mode)
            mock_res.st_size = int(res.st_size)
            mock_res.st_mtime = res.st_mtime
            mock_res.st_mtime_ns = getattr(res, "st_mtime_ns", 1000)
            mock_res.st_dev = 2  # Mismatched device identity
            mock_res.st_ino = 100
            mock_res.st_file_attributes = 0
            return mock_res
        return res

    with (
        patch.object(Path, "lstat", mock_lstat),
        patch("os.open", mock_open),
        patch("os.fstat", mock_fstat),
    ):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "swap.py"
    assert report.skipped[0].reason == ScanSkipReason.CHANGED_DURING_SCAN


def test_file_changed_during_scan_via_mtime_ns(tmp_path: Path) -> None:
    f = tmp_path / "volatile.py"
    f.write_text("print(1)", encoding="utf-8")

    # Mock fstat to return a different st_mtime_ns after hashing
    scanner = RepositoryScanner()
    original_open = os.open
    original_fstat = os.fstat
    test_fds = set()

    def mock_open(path: any, flags: int, mode: int = 0o777) -> int:
        fd = original_open(path, flags, mode)
        if "volatile.py" in str(path):
            test_fds.add(fd)
        return fd

    fstat_call_count = 0

    def mock_fstat(fd: int) -> any:
        res = original_fstat(fd)
        if fd in test_fds:
            nonlocal fstat_call_count
            fstat_call_count += 1
            mock_res = MagicMock(wraps=res)
            mock_res.st_mode = int(res.st_mode)
            mock_res.st_size = int(res.st_size)
            mock_res.st_mtime = res.st_mtime
            mock_res.st_dev = res.st_dev
            mock_res.st_ino = res.st_ino
            # Return different nanosecond timestamp on second query
            if fstat_call_count > 1:
                mock_res.st_mtime_ns = getattr(res, "st_mtime_ns", 1000) + 9999
            else:
                mock_res.st_mtime_ns = getattr(res, "st_mtime_ns", 1000)
            mock_res.st_file_attributes = 0
            return mock_res
        return res

    with patch("os.open", mock_open), patch("os.fstat", mock_fstat):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "volatile.py"
    assert report.skipped[0].reason == ScanSkipReason.CHANGED_DURING_SCAN


def test_file_replaced_post_hash_detected(tmp_path: Path) -> None:
    # Simulates replacing the path target after fingerprint hashing completed
    f = tmp_path / "swap_late.py"
    f.write_text("print('test')", encoding="utf-8")

    scanner = RepositoryScanner()
    original_lstat = Path.lstat
    lstat_call_count = 0

    def mock_lstat(self_obj: any, *args: any, **kwargs: any) -> any:
        nonlocal lstat_call_count
        res = original_lstat(self_obj)
        if "swap_late.py" in str(self_obj):
            lstat_call_count += 1
            if lstat_call_count > 1:  # Second call occurs after fd hashing finishes
                mock_res = MagicMock(wraps=res)
                mock_res.st_dev = res.st_dev
                mock_res.st_ino = res.st_ino + 9999  # Simulated new Inode target
                mock_res.st_mode = res.st_mode
                mock_res.st_size = res.st_size
                mock_res.st_mtime = res.st_mtime
                mock_res.st_mtime_ns = getattr(res, "st_mtime_ns", 1000)
                mock_res.st_file_attributes = 0
                return mock_res
        return res

    with patch.object(Path, "lstat", mock_lstat):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "swap_late.py"
    assert report.skipped[0].reason == ScanSkipReason.CHANGED_DURING_SCAN


# ==========================================
# 6. Safety & Side Effects Tests
# ==========================================


def test_scanner_is_read_only_and_produces_no_files(tmp_path: Path) -> None:
    (tmp_path / "test.py").write_text("print('test')", encoding="utf-8")

    scanner = RepositoryScanner()

    before_files = {p.relative_to(tmp_path) for p in tmp_path.rglob("*")}

    report = scanner.scan(tmp_path)

    after_files = {p.relative_to(tmp_path) for p in tmp_path.rglob("*")}
    assert before_files == after_files
    assert not (tmp_path / ".codescope").exists()
    assert report.scanned_file_count == 1


def test_scan_general_traversal_exception(tmp_path: Path) -> None:
    scanner = RepositoryScanner()
    with patch("os.scandir", side_effect=OSError("Disk fault")):
        with pytest.raises(RepositoryScanError) as exc:
            scanner.scan(tmp_path)
        assert "Repository traversal failed" in str(exc.value)
        # Verify absolute path is not leaked
        assert str(tmp_path) not in str(exc.value)


def test_scan_file_lstat_exception(tmp_path: Path) -> None:
    f = tmp_path / "app.py"
    f.write_text("print(1)", encoding="utf-8")

    scanner = RepositoryScanner()
    original_lstat = Path.lstat

    def mock_lstat(self_obj: any, *args: any, **kwargs: any) -> any:
        if "app.py" in str(self_obj):
            raise OSError("Read permission denied")
        return original_lstat(self_obj, *args, **kwargs)

    # Mock Path.lstat to fail specifically for app.py
    with patch.object(Path, "lstat", mock_lstat):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].reason == ScanSkipReason.UNREADABLE


def test_scan_file_open_no_follow_exception(tmp_path: Path) -> None:
    f = tmp_path / "app.py"
    f.write_text("print(1)", encoding="utf-8")

    scanner = RepositoryScanner()

    # Mock os.open to raise ELOOP/EMLINK (symlink detection)
    import errno

    with patch("os.open", side_effect=OSError(errno.ELOOP, "Symlink loop")):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].reason == ScanSkipReason.SYMLINK


def test_scan_file_read_exception(tmp_path: Path) -> None:
    f = tmp_path / "app.py"
    f.write_text("print(1)", encoding="utf-8")

    scanner = RepositoryScanner()

    # Mock os.read to fail
    with patch("os.read", side_effect=OSError("I/O error")):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].reason == ScanSkipReason.UNREADABLE


# ==========================================
# 7. Stable Identity & Named Reparse Constant Tests
# ==========================================


def test_named_reparse_point_constant_definition() -> None:
    from codescope.infrastructure.scanning import repository_scanner

    assert hasattr(repository_scanner, "_WINDOWS_REPARSE_POINT_FLAG")
    assert repository_scanner._WINDOWS_REPARSE_POINT_FLAG == 1024  # pyright: ignore[reportPrivateUsage]


def test_weak_identity_pre_open_ino_zero(tmp_path: Path) -> None:
    f = tmp_path / "weak_ino.py"
    f.write_text("print('weak')", encoding="utf-8")

    scanner = RepositoryScanner()
    original_lstat = Path.lstat

    def mock_lstat(self_obj: any, *args: any, **kwargs: any) -> any:
        res = original_lstat(self_obj)
        if "weak_ino.py" in str(self_obj):
            mock_res = MagicMock(wraps=res)
            mock_res.st_ino = 0  # Invalid inode
            mock_res.st_dev = 1
            mock_res.st_file_attributes = 0
            return mock_res
        return res

    with patch.object(Path, "lstat", mock_lstat):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "weak_ino.py"
    assert report.skipped[0].reason == ScanSkipReason.CHANGED_DURING_SCAN


def test_weak_identity_pre_open_dev_zero(tmp_path: Path) -> None:
    f = tmp_path / "weak_dev.py"
    f.write_text("print('weak')", encoding="utf-8")

    scanner = RepositoryScanner()
    original_lstat = Path.lstat

    def mock_lstat(self_obj: any, *args: any, **kwargs: any) -> any:
        res = original_lstat(self_obj)
        if "weak_dev.py" in str(self_obj):
            mock_res = MagicMock(wraps=res)
            mock_res.st_ino = 1
            mock_res.st_dev = 0  # Invalid device
            mock_res.st_file_attributes = 0
            return mock_res
        return res

    with patch.object(Path, "lstat", mock_lstat):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "weak_dev.py"
    assert report.skipped[0].reason == ScanSkipReason.CHANGED_DURING_SCAN


def test_weak_identity_descriptor_ino_zero(tmp_path: Path) -> None:
    f = tmp_path / "weak_desc.py"
    f.write_text("print('weak')", encoding="utf-8")

    scanner = RepositoryScanner()
    original_fstat = os.fstat

    def mock_fstat(fd: int) -> any:
        res = original_fstat(fd)
        mock_res = MagicMock(wraps=res)
        mock_res.st_ino = 0  # Weak descriptor inode
        mock_res.st_dev = 1
        mock_res.st_file_attributes = 0
        return mock_res

    with patch("os.fstat", mock_fstat):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "weak_desc.py"
    assert report.skipped[0].reason == ScanSkipReason.CHANGED_DURING_SCAN


def test_weak_identity_post_hash_descriptor_unavailable(tmp_path: Path) -> None:
    f = tmp_path / "weak_post_hash.py"
    f.write_text("print('weak')", encoding="utf-8")

    scanner = RepositoryScanner()
    original_fstat = os.fstat
    fstat_call = 0

    def mock_fstat(fd: int) -> any:
        nonlocal fstat_call
        res = original_fstat(fd)
        fstat_call += 1
        mock_res = MagicMock(wraps=res)
        mock_res.st_mode = int(res.st_mode)
        mock_res.st_size = int(res.st_size)
        mock_res.st_mtime = res.st_mtime
        mock_res.st_mtime_ns = getattr(res, "st_mtime_ns", 1000)
        mock_res.st_dev = 1
        if fstat_call > 1:  # Late query after hashing
            mock_res.st_ino = 0  # Inode suddenly becomes 0 (unavailable/weak)
        else:
            mock_res.st_ino = 100
        mock_res.st_file_attributes = 0
        return mock_res

    with patch("os.fstat", mock_fstat):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "weak_post_hash.py"
    assert report.skipped[0].reason == ScanSkipReason.CHANGED_DURING_SCAN


def test_weak_identity_post_path_lstat_unavailable(tmp_path: Path) -> None:
    f = tmp_path / "weak_post_path.py"
    f.write_text("print('weak')", encoding="utf-8")

    scanner = RepositoryScanner()
    original_lstat = Path.lstat
    lstat_call = 0

    def mock_lstat(self_obj: any, *args: any, **kwargs: any) -> any:
        nonlocal lstat_call
        res = original_lstat(self_obj)
        if "weak_post_path.py" in str(self_obj):
            lstat_call += 1
            if lstat_call > 1:  # Query post-hashing
                mock_res = MagicMock(wraps=res)
                mock_res.st_ino = 0  # Inode becomes 0
                mock_res.st_dev = 1
                mock_res.st_file_attributes = 0
                return mock_res
        return res

    with patch.object(Path, "lstat", mock_lstat):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "weak_post_path.py"
    assert report.skipped[0].reason == ScanSkipReason.CHANGED_DURING_SCAN


def test_same_metadata_different_identity_replacement(tmp_path: Path) -> None:
    f = tmp_path / "replace_identity.py"
    f.write_text("print('test')", encoding="utf-8")

    scanner = RepositoryScanner()
    original_lstat = Path.lstat
    lstat_call = 0

    def mock_lstat(self_obj: any, *args: any, **kwargs: any) -> any:
        nonlocal lstat_call
        res = original_lstat(self_obj)
        if "replace_identity.py" in str(self_obj):
            lstat_call += 1
            if lstat_call > 1:  # Late lstat path check
                mock_res = MagicMock(wraps=res)
                # Same size, mode, and mtime_ns
                mock_res.st_size = res.st_size
                mock_res.st_mode = res.st_mode
                mock_res.st_mtime_ns = getattr(res, "st_mtime_ns", 1000)
                mock_res.st_mtime = res.st_mtime
                mock_res.st_dev = res.st_dev
                # BUT different inode (simulating swapped file with same metadata)
                mock_res.st_ino = res.st_ino + 9999
                mock_res.st_file_attributes = 0
                return mock_res
        return res

    with patch.object(Path, "lstat", mock_lstat):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "replace_identity.py"
    assert report.skipped[0].reason == ScanSkipReason.CHANGED_DURING_SCAN


def test_socket_or_device_file_skipped(tmp_path: Path) -> None:
    scanner = RepositoryScanner()
    mock_entry = MagicMock(spec=os.DirEntry)
    mock_entry.name = "socket.sock"
    mock_entry.path = os.path.join(str(tmp_path), "socket.sock")
    mock_entry.is_symlink.return_value = False
    mock_entry.is_dir.return_value = False
    mock_entry.is_file.return_value = False

    with patch("os.scandir", return_value=[mock_entry]):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].relative_path == "socket.sock"
    assert report.skipped[0].reason == ScanSkipReason.UNREADABLE


def test_lseek_failure_skips_as_unreadable(tmp_path: Path) -> None:
    f = tmp_path / "app.py"
    f.write_text("print(1)", encoding="utf-8")

    scanner = RepositoryScanner()
    with patch("os.lseek", side_effect=OSError("Lseek failed")):
        report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].reason == ScanSkipReason.UNREADABLE


def test_directory_boundary_resolution_failure(tmp_path: Path) -> None:
    sub_dir = tmp_path / "outside_dir"
    sub_dir.mkdir()

    scanner = RepositoryScanner()

    original_resolve = Path.resolve

    def mock_resolve(self_obj: any, *args: any, **kwargs: any) -> any:
        if "outside_dir" in str(self_obj):
            raise OSError("Resolve error")
        return original_resolve(self_obj, *args, **kwargs)

    with patch.object(Path, "resolve", mock_resolve):
        report = scanner.scan(tmp_path)

    skipped_reasons = {s.relative_path: s.reason for s in report.skipped}
    assert skipped_reasons["outside_dir"] == ScanSkipReason.OUTSIDE_ROOT


def test_unsupported_file_extension_skipped(tmp_path: Path) -> None:
    f = tmp_path / "unsupported.txt"
    f.write_text("text", encoding="utf-8")

    scanner = RepositoryScanner()
    report = scanner.scan(tmp_path)

    assert report.scanned_file_count == 0
    assert report.skipped_entry_count == 1
    assert report.skipped[0].reason == ScanSkipReason.UNSUPPORTED_EXTENSION
