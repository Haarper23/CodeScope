from pathlib import Path

import pytest

from codescope.domain.indexing import FileIndexStatus
from codescope.domain.scanning import SourceLanguage
from codescope.infrastructure.indexing.indexing_pipeline import IndexingPipeline


@pytest.fixture
def temp_repo(tmp_path) -> Path:
    repo = tmp_path.resolve()
    return repo


def test_full_pipeline_success(temp_repo):
    # Create Python and JS files
    py_content = b"def greet():\n    pass\n"
    js_content = b"function test() {}\n"

    (temp_repo / "main.py").write_bytes(py_content)
    (temp_repo / "app.js").write_bytes(js_content)

    pipeline = IndexingPipeline()
    report = pipeline.run(temp_repo)

    assert report.total_files == 2
    assert report.indexed_files == 2
    assert report.failed_files == 0
    assert report.changed_files == 0

    # Sorted order of files is: app.js, main.py
    assert report.files[0].relative_path == "app.js"
    assert report.files[0].status == FileIndexStatus.INDEXED
    assert report.files[0].language == SourceLanguage.JAVASCRIPT
    assert report.files[0].symbol_count == 1
    assert report.files[0].parse_report is not None
    assert report.files[0].symbol_report is not None

    assert report.files[1].relative_path == "main.py"
    assert report.files[1].status == FileIndexStatus.INDEXED
    assert report.files[1].language == SourceLanguage.PYTHON
    assert report.files[1].symbol_count == 1


def test_malformed_source_does_not_crash(temp_repo):
    # Syntax error in Python
    py_content = b"def greet(\n"
    (temp_repo / "main.py").write_bytes(py_content)

    pipeline = IndexingPipeline()
    report = pipeline.run(temp_repo)

    assert report.total_files == 1
    assert (
        report.indexed_files == 1
    )  # Indexed file with syntax diagnostics is still INDEXED status
    assert report.files[0].status == FileIndexStatus.INDEXED
    assert report.files[0].diagnostics_count == 1


def test_changed_file_becomes_changed_during_index(temp_repo):
    py_content = b"def greet():\n    pass\n"
    file_path = temp_repo / "main.py"
    file_path.write_bytes(py_content)

    # We simulate a change between scanner scan and reader read by modifying file
    # during execution using a custom interceptor.
    pipeline = IndexingPipeline()
    original_read = pipeline._use_case._reader.read_source

    def mock_read_source(root, descriptor):
        # Modify the file on disk right before reading it!
        file_path.write_bytes(b"modified content")
        # Ensure mtime updates or size/hash is different
        return original_read(root, descriptor)

    pipeline._use_case._reader.read_source = mock_read_source

    report = pipeline.run(temp_repo)
    assert report.total_files == 1
    assert report.changed_files == 1
    assert report.files[0].status == FileIndexStatus.CHANGED_DURING_INDEX


def test_source_content_not_in_repr_or_report(temp_repo):
    py_content = b"secret_key_12345 = 'xyz'\n"
    (temp_repo / "main.py").write_bytes(py_content)

    pipeline = IndexingPipeline()
    report = pipeline.run(temp_repo)

    report_repr = repr(report)
    assert "secret_key_12345" not in report_repr
    assert "xyz" not in report_repr

    file_record_repr = repr(report.files[0])
    assert "secret_key_12345" not in file_record_repr
    assert "xyz" not in file_record_repr
