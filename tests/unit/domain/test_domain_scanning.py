from dataclasses import FrozenInstanceError

import pytest

from codescope.domain.scanning import (
    ScannedFile,
    ScanReport,
    ScanSkipReason,
    SkippedEntry,
    SourceLanguage,
)

VALID_HASH = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_source_language_enum() -> None:
    assert SourceLanguage.PYTHON == "PYTHON"
    assert SourceLanguage.JAVA == "JAVA"
    assert SourceLanguage.TYPESCRIPT == "TYPESCRIPT"
    assert SourceLanguage.JAVASCRIPT == "JAVASCRIPT"


def test_scan_skip_reason_enum() -> None:
    assert ScanSkipReason.IGNORED == "ignored"
    assert ScanSkipReason.MANDATORY_EXCLUSION == "mandatory_exclusion"
    assert ScanSkipReason.SYMLINK == "symlink"
    assert ScanSkipReason.OUTSIDE_ROOT == "outside_root"
    assert ScanSkipReason.UNSUPPORTED_EXTENSION == "unsupported_extension"
    assert ScanSkipReason.OVERSIZED == "oversized"
    assert ScanSkipReason.BINARY == "binary"
    assert ScanSkipReason.UNREADABLE == "unreadable"
    assert ScanSkipReason.INVALID_ROOT == "invalid_root"
    assert ScanSkipReason.CHANGED_DURING_SCAN == "changed_during_scan"


def test_valid_scanned_file() -> None:
    sf = ScannedFile("src/main.py", SourceLanguage.PYTHON, 1024, VALID_HASH)
    assert sf.relative_path == "src/main.py"
    assert sf.language == SourceLanguage.PYTHON
    assert sf.size_bytes == 1024
    assert sf.content_sha256 == VALID_HASH


def test_scanned_file_invalid_paths() -> None:
    # Empty path rejected
    with pytest.raises(ValueError, match="cannot be empty"):
        ScannedFile("", SourceLanguage.PYTHON, 100, VALID_HASH)

    # Absolute path rejected
    with pytest.raises(ValueError, match="cannot be absolute"):
        ScannedFile("/src/main.py", SourceLanguage.PYTHON, 100, VALID_HASH)

    # Dot path rejected
    with pytest.raises(ValueError, match=r"cannot be '\.'"):
        ScannedFile(".", SourceLanguage.PYTHON, 100, VALID_HASH)

    # Backslash rejected
    with pytest.raises(ValueError, match="backslashes not allowed"):
        ScannedFile("src\\main.py", SourceLanguage.PYTHON, 100, VALID_HASH)

    # '..' rejected
    with pytest.raises(ValueError, match=r"cannot contain '\.\.'"):
        ScannedFile("src/../main.py", SourceLanguage.PYTHON, 100, VALID_HASH)

    # Non-normalized path rejected
    with pytest.raises(ValueError, match="normalized POSIX form"):
        ScannedFile("src//main.py", SourceLanguage.PYTHON, 100, VALID_HASH)

    # Windows drive paths rejected
    with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
        ScannedFile("C:/repo/file.py", SourceLanguage.PYTHON, 100, VALID_HASH)

    with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
        ScannedFile("c:/repo/file.py", SourceLanguage.PYTHON, 100, VALID_HASH)

    with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
        ScannedFile("C:relative.py", SourceLanguage.PYTHON, 100, VALID_HASH)

    # UNC paths rejected
    with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
        ScannedFile("//server/share/file.py", SourceLanguage.PYTHON, 100, VALID_HASH)

    with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
        ScannedFile(
            "\\\\server\\share\\file.py", SourceLanguage.PYTHON, 100, VALID_HASH
        )

    # Normal directory starting with 'C' accepted
    sf_c_dir = ScannedFile("C/file.py", SourceLanguage.PYTHON, 100, VALID_HASH)
    assert sf_c_dir.relative_path == "C/file.py"

    # Ensure raw path details do not leak in error message
    with pytest.raises(ValueError) as excinfo:
        ScannedFile("C:/secret/path/app.py", SourceLanguage.PYTHON, 100, VALID_HASH)
    assert "secret/path" not in str(excinfo.value)


def test_scanned_file_invalid_size() -> None:
    with pytest.raises(ValueError, match="size cannot be negative"):
        ScannedFile("src/main.py", SourceLanguage.PYTHON, -1, VALID_HASH)


def test_scanned_file_invalid_hash() -> None:
    # Short hash rejected
    with pytest.raises(ValueError, match="exactly 64 lowercase hex characters"):
        ScannedFile("src/main.py", SourceLanguage.PYTHON, 100, "abc123")

    # Uppercase hash rejected
    with pytest.raises(ValueError, match="exactly 64 lowercase hex characters"):
        ScannedFile("src/main.py", SourceLanguage.PYTHON, 100, VALID_HASH.upper())

    # Non-hex rejected
    non_hex = "g" * 64
    with pytest.raises(ValueError, match="exactly 64 lowercase hex characters"):
        ScannedFile("src/main.py", SourceLanguage.PYTHON, 100, non_hex)


def test_skipped_entry_invariants() -> None:
    # Valid SkippedEntry
    se = SkippedEntry("src/main.py", ScanSkipReason.IGNORED)
    assert se.relative_path == "src/main.py"
    assert se.reason == ScanSkipReason.IGNORED

    # Root skipped placeholder accepted
    se_root = SkippedEntry("<root>", ScanSkipReason.UNREADABLE)
    assert se_root.relative_path == "<root>"

    # Invalid paths rejected
    with pytest.raises(ValueError, match="cannot be empty"):
        SkippedEntry("", ScanSkipReason.IGNORED)

    with pytest.raises(ValueError, match="cannot be absolute"):
        SkippedEntry("/src", ScanSkipReason.IGNORED)

    with pytest.raises(ValueError, match=r"cannot be '\.'"):
        SkippedEntry(".", ScanSkipReason.IGNORED)

    # Windows drive paths rejected
    with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
        SkippedEntry("C:/repo/file.py", ScanSkipReason.IGNORED)

    with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
        SkippedEntry("c:/repo/file.py", ScanSkipReason.IGNORED)

    with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
        SkippedEntry("C:relative.py", ScanSkipReason.IGNORED)

    # UNC paths rejected
    with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
        SkippedEntry("//server/share/file.py", ScanSkipReason.IGNORED)

    with pytest.raises(ValueError, match="Windows drive prefix or UNC share"):
        SkippedEntry("\\\\server\\share\\file.py", ScanSkipReason.IGNORED)

    # Normal directory starting with 'C' accepted
    se_c_dir = SkippedEntry("C/file.py", ScanSkipReason.IGNORED)
    assert se_c_dir.relative_path == "C/file.py"


def test_scan_report_properties_and_sorting() -> None:
    sf1 = ScannedFile("src/a.py", SourceLanguage.PYTHON, 10, VALID_HASH)
    sf2 = ScannedFile("src/b.py", SourceLanguage.PYTHON, 20, VALID_HASH)
    se1 = SkippedEntry("src/c.py", ScanSkipReason.IGNORED)
    se2 = SkippedEntry("src/d.py", ScanSkipReason.BINARY)

    # Correct sorting
    report = ScanReport((sf1, sf2), (se1, se2))
    assert report.scanned_file_count == 2
    assert report.skipped_entry_count == 2
    assert report.files == (sf1, sf2)
    assert report.skipped == (se1, se2)

    # Invalid sorting (files) rejected
    with pytest.raises(ValueError, match="must be sorted by relative_path"):
        ScanReport((sf2, sf1), (se1, se2))

    # Invalid sorting (skipped) rejected
    with pytest.raises(ValueError, match="must be sorted by relative_path and reason"):
        ScanReport((sf1, sf2), (se2, se1))


def test_models_immutability() -> None:
    sf = ScannedFile("src/main.py", SourceLanguage.PYTHON, 100, VALID_HASH)
    with pytest.raises(FrozenInstanceError):
        sf.relative_path = "new/path"  # type: ignore

    se = SkippedEntry("src/main.py", ScanSkipReason.IGNORED)
    with pytest.raises(FrozenInstanceError):
        se.relative_path = "new/path"  # type: ignore

    sr = ScanReport((sf,), (se,))
    with pytest.raises(FrozenInstanceError):
        sr.files = ()  # type: ignore
