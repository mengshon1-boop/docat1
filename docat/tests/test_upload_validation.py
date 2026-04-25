import io
import os
import re
import shutil
import tempfile
import zipfile
import zlib
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import docat.app as docat
from docat.models import UploadErrorType
from docat.utils import (
    MAX_COMPRESSION_RATIO,
    MAX_FILE_COUNT,
    MAX_FILE_SIZE,
    MAX_TOTAL_SIZE,
    UploadValidationResult,
    is_invalid_path,
    normalize_zip_path,
    validate_zip_file,
)


def create_test_zip(files: dict[str, bytes]) -> bytes:
    """Create a zip file in memory with the given files."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buffer.getvalue()


def create_zip_with_windows_paths(files: dict[str, bytes]) -> bytes:
    """Create a zip file with Windows-style backslash paths."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, content in files.items():
            win_name = name.replace("/", "\\")
            zf.writestr(win_name, content)
    return buffer.getvalue()


def create_zip_with_absolute_path() -> bytes:
    """Create a zip with an absolute path entry.
    
    Note: We need to manually construct this because Python's zipfile
    normalizes paths, but actual malicious zips can have absolute paths.
    """
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("etc/passwd", b"malicious content")
    
    zip_bytes = buffer.getvalue()
    zip_bytes = zip_bytes.replace(b"etc/passwd", b"/etc/passwd")
    
    return zip_bytes


def create_zip_with_corrupted_crc(files: dict[str, bytes]) -> bytes:
    """Create a zip file with corrupted file data (CRC will mismatch).
    
    This modifies the actual compressed data so that when Python reads it,
    the computed CRC will not match the stored CRC in the header.
    """
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    
    zip_bytes = bytearray(buffer.getvalue())
    
    for i in range(min(100, len(zip_bytes) - 1)):
        if zip_bytes[i:i+4] == b"PK\x03\x04":
            if i + 30 < len(zip_bytes):
                data_start = i + 30
                if data_start + 5 < len(zip_bytes):
                    original_byte = zip_bytes[data_start]
                    zip_bytes[data_start] = original_byte ^ 0xFF
                    break
    
    return bytes(zip_bytes)


def create_duplicate_filenames_zip() -> bytes:
    """Create a zip file with duplicate filenames (case-insensitive)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("index.html", b"<html>lowercase</html>")
        zf.writestr("INDEX.HTML", b"<HTML>UPPERCASE</HTML>")
    return buffer.getvalue()


def create_large_file_zip(size: int) -> bytes:
    """Create a zip with a single large file."""
    return create_test_zip({
        "index.html": b"x" * size
    })


class TestZipPathNormalization:
    """Tests for normalize_zip_path function."""

    def test_normalize_forward_slash(self):
        """Normal path should remain unchanged."""
        assert normalize_zip_path("index.html") == "index.html"
        assert normalize_zip_path("subdir/file.txt") == "subdir/file.txt"

    def test_normalize_backslash(self):
        """Windows backslashes should be converted to forward slashes."""
        assert normalize_zip_path("subdir\\file.txt") == "subdir/file.txt"
        assert normalize_zip_path("dir\\subdir\\file.html") == "dir/subdir/file.html"

    def test_does_not_strip_leading_slashes(self):
        """Leading slashes should NOT be stripped (security measure)."""
        assert normalize_zip_path("/etc/passwd") == "/etc/passwd"
        assert normalize_zip_path("\\Windows\\system32") == "/Windows/system32"

    def test_strip_trailing_slashes(self):
        """Trailing slashes should be stripped."""
        assert normalize_zip_path("subdir/") == "subdir"
        assert normalize_zip_path("subdir\\") == "subdir"


class TestInvalidPathDetection:
    """Tests for is_invalid_path function."""

    def test_valid_paths(self):
        """Valid paths should return False."""
        assert is_invalid_path("index.html") is False
        assert is_invalid_path("subdir/file.txt") is False
        assert is_invalid_path("css/style.css") is False
        assert is_invalid_path("js/app.min.js") is False
        assert is_invalid_path("subdir\\file.css") is False

    def test_valid_windows_paths(self):
        """Normal Windows backslash paths should be valid."""
        assert is_invalid_path("subdir\\file.css") is False
        assert is_invalid_path("css\\style.css") is False

    def test_absolute_path_forward_slash(self):
        """Absolute paths starting with / should be rejected."""
        assert is_invalid_path("/etc/passwd") is True
        assert is_invalid_path("/home/user/file.txt") is True

    def test_absolute_path_backslash(self):
        """Absolute paths starting with \\ should be rejected."""
        assert is_invalid_path("\\Windows\\system32") is True
        assert is_invalid_path("\\Program Files") is True

    def test_windows_drive_paths(self):
        """Windows drive paths should be rejected."""
        assert is_invalid_path("C:/Windows/file.txt") is True
        assert is_invalid_path("D:\\Documents\\file.txt") is True
        assert is_invalid_path("C:file.txt") is True

    def test_path_traversal_forward(self):
        """Path traversal with / should be rejected."""
        assert is_invalid_path("../file.txt") is True
        assert is_invalid_path("../../etc/passwd") is True
        assert is_invalid_path("subdir/../file.txt") is True

    def test_path_traversal_backward(self):
        """Path traversal with \\ should be rejected."""
        assert is_invalid_path("..\\file.txt") is True
        assert is_invalid_path("subdir\\..\\evil.txt") is True
        assert is_invalid_path("..\\..\\Windows\\system32") is True

    def test_null_bytes(self):
        """Null bytes in paths should be rejected."""
        assert is_invalid_path("file.txt\x00.php") is True

    def test_empty_or_dot_paths(self):
        """Empty or . paths should be rejected."""
        assert is_invalid_path("") is True
        assert is_invalid_path(".") is True
        assert is_invalid_path("./file.txt") is True
        assert is_invalid_path(".\\file.txt") is True

    def test_empty_segments(self):
        """Empty segments (// or \\\\) should be rejected."""
        assert is_invalid_path("subdir//file.txt") is True
        assert is_invalid_path("subdir\\\\file.txt") is True


class TestZipValidationEnhanced:
    """Enhanced tests for validate_zip_file function."""

    def test_valid_zip_with_index_html(self):
        """Should return valid for a zip with index.html."""
        zip_bytes = create_test_zip({"index.html": b"<html></html>"})
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is True
        assert result.error_type is None

    def test_valid_zip_with_windows_paths(self):
        """Windows backslash paths should be handled correctly."""
        zip_bytes = create_zip_with_windows_paths({
            "index.html": b"<html></html>",
            "subdir/style.css": b"body {}",
        })
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is True

    def test_absolute_path_rejected(self):
        """Zip with absolute paths should be rejected."""
        zip_bytes = create_zip_with_absolute_path()
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.INVALID_PATH

    def test_corrupted_crc(self):
        """Zip with corrupted CRC should be detected."""
        zip_bytes = create_zip_with_corrupted_crc({
            "index.html": b"<html></html>",
        })
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type in [UploadErrorType.CORRUPTED_ZIP, UploadErrorType.EXTRACTION_FAILED]

    def test_duplicate_filenames_case_insensitive(self):
        """Duplicate filenames (case-insensitive) should be detected."""
        zip_bytes = create_duplicate_filenames_zip()
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.INVALID_PATH
        assert "duplicate" in result.error_message.lower()

    def test_single_file_too_large(self):
        """Single file exceeding MAX_FILE_SIZE should be detected."""
        zip_bytes = create_large_file_zip(MAX_FILE_SIZE + 1000)
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.FILE_TOO_LARGE

    def test_total_size_too_large(self):
        """Total uncompressed size exceeding limit should be detected."""
        num_files = 100
        file_size = MAX_TOTAL_SIZE // num_files + 1000
        
        files = {}
        for i in range(num_files):
            files[f"file_{i}.html"] = b"x" * file_size
        
        zip_bytes = create_test_zip(files)
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.FILE_TOO_LARGE

    def test_too_many_files(self):
        """Too many files should be detected (zip bomb prevention)."""
        files = {}
        for i in range(MAX_FILE_COUNT + 1):
            files[f"file_{i}.txt"] = b"x"
        
        zip_bytes = create_test_zip(files)
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.FILE_TOO_LARGE

    def test_unsupported_extension_case_insensitive(self):
        """Unsupported extensions should be detected regardless of case."""
        zip_bytes = create_test_zip({
            "index.html": b"<html></html>",
            "malicious.PHP": b"<?php echo 'hello'; ?>",
            "SCRIPT.EXE": b"MZ",
        })
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.UNSUPPORTED_TYPE

    def test_truncated_zip(self):
        """Truncated/incomplete zip should be detected."""
        valid_zip = create_test_zip({"index.html": b"<html></html>"})
        truncated_zip = valid_zip[:len(valid_zip) // 2]
        
        result = validate_zip_file(truncated_zip)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.CORRUPTED_ZIP


class TestUploadValidationIntegrationEnhanced:
    """Enhanced integration tests for upload validation with the API."""

    def test_upload_with_windows_paths(self, client_with_claimed_project):
        """Uploading zip with Windows backslash paths should work."""
        zip_bytes = create_zip_with_windows_paths({
            "index.html": b"<html><body>Windows Paths</body></html>",
            "css/style.css": b"body { color: red; }",
        })
        
        response = client_with_claimed_project.post(
            "/api/windows-path-test/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        
        version_path = docat.DOCAT_UPLOAD_FOLDER / "windows-path-test" / "1.0.0"
        assert version_path.exists()
        assert (version_path / "index.html").exists()
        assert (version_path / "css" / "style.css").exists()

    def test_upload_uppercase_zip_extension(self, client_with_claimed_project):
        """Uploading with .ZIP extension should still be validated."""
        zip_bytes = create_test_zip({
            "index.html": b"<html></html>",
        })
        
        response = client_with_claimed_project.post(
            "/api/uppercase-zip-test/1.0.0",
            files={"file": ("test.ZIP", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True

    def test_upload_mixed_case_zip_extension(self, client_with_claimed_project):
        """Uploading with .Zip extension should still be validated."""
        zip_bytes = create_test_zip({
            "index.html": b"<html></html>",
        })
        
        response = client_with_claimed_project.post(
            "/api/mixedcase-zip-test/1.0.0",
            files={"file": ("test.Zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True

    def test_upload_duplicate_filenames_rejected(self, client_with_claimed_project):
        """Uploading zip with duplicate filenames should be rejected."""
        zip_bytes = create_duplicate_filenames_zip()
        
        response = client_with_claimed_project.post(
            "/api/duplicate-test/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error_type"] == "invalid_path"
        
        project_path = docat.DOCAT_UPLOAD_FOLDER / "duplicate-test"
        assert not project_path.exists(), "Should not create project directory on validation failure"

    def test_upload_absolute_path_rejected(self, client_with_claimed_project):
        """Uploading zip with absolute paths should be rejected."""
        zip_bytes = create_zip_with_absolute_path()
        
        response = client_with_claimed_project.post(
            "/api/abs-path-test/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error_type"] == "invalid_path"
        
        project_path = docat.DOCAT_UPLOAD_FOLDER / "abs-path-test"
        assert not project_path.exists(), "Should not create project directory on validation failure"

    def test_upload_path_traversal_rejected(self, client_with_claimed_project):
        """Uploading zip with path traversal should be rejected."""
        zip_bytes = create_test_zip({
            "../etc/passwd": b"malicious content",
            "index.html": b"<html></html>",
        })
        
        response = client_with_claimed_project.post(
            "/api/traversal-test/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error_type"] == "invalid_path"
        
        project_path = docat.DOCAT_UPLOAD_FOLDER / "traversal-test"
        assert not project_path.exists()

    def test_upload_no_index_html_warning(self, client_with_claimed_project):
        """Uploading without index.html should succeed with warning."""
        zip_bytes = create_test_zip({
            "subdir/page.html": b"<html>Page</html>",
            "style.css": b"body {}",
        })
        
        response = client_with_claimed_project.post(
            "/api/no-index-test/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert data["error_type"] == "no_index_html"
        assert "no index.html" in data["message"].lower()

    def test_new_project_upload_failure_no_leftovers(self, client_with_claimed_project):
        """New project upload failure should not leave empty directories."""
        project_path = docat.DOCAT_UPLOAD_FOLDER / "leftover-test"
        assert not project_path.exists()
        
        zip_bytes = create_test_zip({
            "../../etc/passwd": b"malicious",
        })
        
        response = client_with_claimed_project.post(
            "/api/leftover-test/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 400
        assert not project_path.exists(), "Project directory should not exist after failed upload"

    def test_overwrite_existing_version_validation_failure_preserves_old(self, client_with_claimed_project, temp_project_version):
        """If updating existing version and validation fails, old version should be preserved."""
        temp_project_version("existing-project", "1.0.0")
        
        original_index = docat.DOCAT_UPLOAD_FOLDER / "existing-project" / "1.0.0" / "index.html"
        assert original_index.exists()
        
        with open(original_index, "rb") as f:
            original_content = f.read()
        
        invalid_zip = create_test_zip({
            "../../etc/passwd": b"malicious content",
        })
        
        response = client_with_claimed_project.post(
            "/api/existing-project/1.0.0",
            files={"file": ("test.zip", invalid_zip, "application/zip")}
        )
        
        assert response.status_code == 400
        assert original_index.exists(), "Original index.html should still exist"
        
        with open(original_index, "rb") as f:
            current_content = f.read()
        
        assert current_content == original_content, "Original content should be preserved"

    def test_overwrite_existing_version_success(self, client_with_claimed_project, temp_project_version):
        """Successfully updating an existing version should work."""
        temp_project_version("update-test", "1.0.0")
        
        version_path = docat.DOCAT_UPLOAD_FOLDER / "update-test" / "1.0.0"
        index_path = version_path / "index.html"
        
        assert index_path.exists()
        
        new_content = b"<html><body>New Version</body></html>"
        zip_bytes = create_test_zip({
            "index.html": new_content,
        })
        
        response = client_with_claimed_project.post(
            "/api/update-test/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        
        assert index_path.exists()
        with open(index_path, "rb") as f:
            assert f.read() == new_content


class TestUploadResponseFormat:
    """Tests for the upload response format."""

    def test_success_response_format(self, client_with_claimed_project):
        """Successful upload should have correct response format."""
        zip_bytes = create_test_zip({"index.html": b"<html></html>"})
        
        response = client_with_claimed_project.post(
            "/api/format-test/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 201
        data = response.json()
        
        assert "success" in data
        assert data["success"] is True
        assert "message" in data

    def test_error_response_format(self, client_with_claimed_project):
        """Failed upload should have correct response format with details."""
        invalid_zip = create_test_zip({
            "../../malicious.txt": b"bad",
        })
        
        response = client_with_claimed_project.post(
            "/api/error-format-test/1.0.0",
            files={"file": ("test.zip", invalid_zip, "application/zip")}
        )
        
        assert response.status_code == 400
        data = response.json()
        
        assert "success" in data
        assert data["success"] is False
        assert "message" in data
        assert "error_type" in data
        assert "details" in data


class TestSizeLimitsWithMonkeypatch:
    """Tests for size limits using monkeypatch to avoid large files."""

    def test_small_file_count_limit(self, monkeypatch):
        """Test file count limit with a small number using monkeypatch."""
        import docat.utils as utils
        
        original_limit = utils.MAX_FILE_COUNT
        monkeypatch.setattr(utils, "MAX_FILE_COUNT", 3)
        
        try:
            files = {}
            for i in range(5):
                files[f"file_{i}.html"] = b"content"
            
            zip_bytes = create_test_zip(files)
            result = validate_zip_file(zip_bytes)
            
            assert result.valid is False
            assert result.error_type == UploadErrorType.FILE_TOO_LARGE
        finally:
            monkeypatch.setattr(utils, "MAX_FILE_COUNT", original_limit)

    def test_small_total_size_limit(self, monkeypatch):
        """Test total size limit with a small size using monkeypatch."""
        import docat.utils as utils
        
        original_limit = utils.MAX_TOTAL_SIZE
        monkeypatch.setattr(utils, "MAX_TOTAL_SIZE", 100)
        
        try:
            files = {
                "index.html": b"x" * 50,
                "style.css": b"x" * 60,
            }
            
            zip_bytes = create_test_zip(files)
            result = validate_zip_file(zip_bytes)
            
            assert result.valid is False
            assert result.error_type == UploadErrorType.FILE_TOO_LARGE
        finally:
            monkeypatch.setattr(utils, "MAX_TOTAL_SIZE", original_limit)

    def test_small_single_file_limit(self, monkeypatch):
        """Test single file size limit with a small size using monkeypatch."""
        import docat.utils as utils
        
        original_limit = utils.MAX_FILE_SIZE
        monkeypatch.setattr(utils, "MAX_FILE_SIZE", 50)
        
        try:
            zip_bytes = create_test_zip({
                "index.html": b"x" * 100,
            })
            result = validate_zip_file(zip_bytes)
            
            assert result.valid is False
            assert result.error_type == UploadErrorType.FILE_TOO_LARGE
        finally:
            monkeypatch.setattr(utils, "MAX_FILE_SIZE", original_limit)
