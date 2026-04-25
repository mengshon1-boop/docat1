import io
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

import docat.app as docat
from docat.models import UploadErrorType
from docat.utils import (
    MAX_FILE_SIZE,
    UploadValidationResult,
    is_invalid_path,
    validate_zip_file,
)


def create_test_zip(files: dict[str, bytes]) -> bytes:
    """Create a zip file in memory with the given files."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buffer.getvalue()


class TestValidateZipFile:
    """Tests for validate_zip_file function."""

    def test_valid_zip_with_index_html(self):
        """Should return valid for a zip with index.html."""
        zip_bytes = create_test_zip({"index.html": b"<html></html>"})
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is True
        assert result.error_type is None
        assert result.error_message is None

    def test_valid_zip_with_multiple_files(self):
        """Should return valid for a zip with multiple valid files."""
        zip_bytes = create_test_zip({
            "index.html": b"<html></html>",
            "style.css": b"body {}",
            "script.js": b"console.log('test')",
            "images/logo.png": b"fake_png_content",
        })
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is True

    def test_corrupted_zip(self):
        """Should return corrupted_zip error for invalid zip bytes."""
        corrupted_bytes = b"not a valid zip file at all"
        result = validate_zip_file(corrupted_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.CORRUPTED_ZIP
        assert "corrupted" in result.error_message.lower()

    def test_empty_zip(self):
        """Should return empty_zip error for zip with no files."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            pass
        empty_zip = buffer.getvalue()
        
        result = validate_zip_file(empty_zip)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.EMPTY_ZIP
        assert "empty" in result.error_message.lower()

    def test_zip_with_only_directories(self):
        """Should return empty_zip error for zip with only directories."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            zf.writestr(zipfile.ZipInfo("subdir/"), b"")
            zf.writestr(zipfile.ZipInfo("another/"), b"")
        dirs_only_zip = buffer.getvalue()
        
        result = validate_zip_file(dirs_only_zip)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.EMPTY_ZIP

    def test_zip_with_path_traversal(self):
        """Should return invalid_path error for zip with path traversal."""
        zip_bytes = create_test_zip({
            "../../etc/passwd": b"malicious content",
            "index.html": b"<html></html>",
        })
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.INVALID_PATH
        assert ".." in result.details or "path" in result.error_message.lower()

    def test_zip_with_absolute_path(self):
        """Should return invalid_path error for zip with absolute paths."""
        zip_bytes = create_test_zip({
            "/etc/passwd": b"malicious content",
            "index.html": b"<html></html>",
        })
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.INVALID_PATH

    def test_zip_with_windows_drive_path(self):
        """Should return invalid_path error for zip with Windows drive paths."""
        zip_bytes = create_test_zip({
            "C:/Windows/system32/test.txt": b"malicious content",
            "index.html": b"<html></html>",
        })
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.INVALID_PATH

    def test_zip_with_unsupported_file_type(self):
        """Should return unsupported_type error for disallowed file types."""
        zip_bytes = create_test_zip({
            "index.html": b"<html></html>",
            "script.php": b"<?php phpinfo(); ?>",
            "data.exe": b"executable content",
        })
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is False
        assert result.error_type == UploadErrorType.UNSUPPORTED_TYPE
        assert ".php" in result.details or ".exe" in result.details

    def test_zip_with_all_allowed_types(self):
        """Should accept all allowed file types."""
        allowed_files = {
            "index.html": b"<html></html>",
            "page.htm": b"<html></html>",
            "style.css": b"body {}",
            "app.js": b"console.log('test')",
            "config.json": b'{"key": "value"}',
            "logo.png": b"fake",
            "photo.jpg": b"fake",
            "image.jpeg": b"fake",
            "anim.gif": b"fake",
            "icon.svg": b"<svg></svg>",
            "favicon.ico": b"fake",
            "doc.pdf": b"fake",
            "readme.txt": b"text",
            "notes.md": b"# markdown",
            "font.woff": b"fake",
            "font2.woff2": b"fake",
            "font3.ttf": b"fake",
            "font4.eot": b"fake",
            "data.xml": b"<xml/>",
            "config.yaml": b"key: value",
            "config2.yml": b"key: value",
            "config3.toml": b'key = "value"',
            "js.map": b"{}",
            "module.wasm": b"wasm",
        }
        zip_bytes = create_test_zip(allowed_files)
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is True, f"Expected valid, but got: {result}"

    def test_zip_with_subdirectory_index_html(self):
        """Should accept zip where index.html is in subdirectory (warning later)."""
        zip_bytes = create_test_zip({
            "subdir/index.html": b"<html></html>",
            "subdir/style.css": b"body {}",
        })
        result = validate_zip_file(zip_bytes)
        
        assert result.valid is True


class TestIsInvalidPath:
    """Tests for is_invalid_path function."""

    def test_normal_path_is_valid(self):
        """Normal relative paths should be valid."""
        assert is_invalid_path("index.html") is False
        assert is_invalid_path("subdir/file.txt") is False
        assert is_invalid_path("css/style.css") is False

    def test_path_with_dotdot_is_invalid(self):
        """Paths containing .. should be invalid."""
        assert is_invalid_path("../file.txt") is True
        assert is_invalid_path("subdir/../file.txt") is True
        assert is_invalid_path("../../etc/passwd") is True

    def test_absolute_path_is_invalid(self):
        """Absolute paths should be invalid."""
        assert is_invalid_path("/etc/passwd") is True
        assert is_invalid_path("/home/user/file.txt") is True

    def test_windows_absolute_path_is_invalid(self):
        """Windows-style absolute paths should be invalid."""
        assert is_invalid_path("C:/Windows/file.txt") is True
        assert is_invalid_path("D:\\Documents\\file.txt") is True

    def test_empty_path_is_invalid(self):
        """Empty paths should be invalid."""
        assert is_invalid_path("") is True

    def test_null_byte_in_path_is_invalid(self):
        """Paths with null bytes should be invalid."""
        assert is_invalid_path("file.txt\x00.php") is True


class TestUploadValidationIntegration:
    """Integration tests for upload validation with the API."""

    def test_upload_corrupted_zip(self, client_with_claimed_project):
        """Uploading a corrupted zip should return proper error."""
        corrupted_zip = b"PK\x03\x04not valid zip content at all"
        
        response = client_with_claimed_project.post(
            "/api/some-project/1.0.0",
            files={"file": ("test.zip", corrupted_zip, "application/zip")}
        )
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error_type"] == "corrupted_zip"
        assert "corrupted" in data["message"].lower()

    def test_upload_empty_zip(self, client_with_claimed_project):
        """Uploading an empty zip should return proper error."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            pass
        empty_zip = buffer.getvalue()
        
        response = client_with_claimed_project.post(
            "/api/some-project/1.0.0",
            files={"file": ("test.zip", empty_zip, "application/zip")}
        )
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error_type"] == "empty_zip"

    def test_upload_zip_with_path_traversal(self, client_with_claimed_project):
        """Uploading a zip with path traversal should be rejected."""
        zip_bytes = create_test_zip({
            "../../malicious.txt": b"bad stuff",
            "index.html": b"<html></html>",
        })
        
        response = client_with_claimed_project.post(
            "/api/some-project/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error_type"] == "invalid_path"
        
        version_path = docat.DOCAT_UPLOAD_FOLDER / "some-project" / "1.0.0"
        assert not version_path.exists(), "Should not create version directory on validation failure"

    def test_upload_zip_with_unsupported_type(self, client_with_claimed_project):
        """Uploading a zip with unsupported file types should be rejected."""
        zip_bytes = create_test_zip({
            "index.html": b"<html></html>",
            "backdoor.php": b"<?php system('id'); ?>",
        })
        
        response = client_with_claimed_project.post(
            "/api/some-project/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error_type"] == "unsupported_type"
        
        version_path = docat.DOCAT_UPLOAD_FOLDER / "some-project" / "1.0.0"
        assert not version_path.exists(), "Should not create version directory on validation failure"

    def test_upload_valid_zip_succeeds(self, client_with_claimed_project):
        """Uploading a valid zip should succeed."""
        zip_bytes = create_test_zip({
            "index.html": b"<html><body>Test</body></html>",
            "style.css": b"body { color: red; }",
        })
        
        response = client_with_claimed_project.post(
            "/api/some-project/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert "successfully" in data["message"].lower()
        
        version_path = docat.DOCAT_UPLOAD_FOLDER / "some-project" / "1.0.0"
        assert version_path.exists()
        assert (version_path / "index.html").exists()
        assert (version_path / "style.css").exists()

    def test_upload_no_index_html_warning(self, client_with_claimed_project):
        """Uploading without index.html should succeed but with warning."""
        zip_bytes = create_test_zip({
            "subdir/page.html": b"<html></html>",
            "style.css": b"body {}",
        })
        
        response = client_with_claimed_project.post(
            "/api/some-project/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert data["error_type"] == "no_index_html"
        assert "no index.html" in data["message"].lower()

    def test_validation_failure_does_not_create_project(self, client_with_claimed_project):
        """When validation fails, no project directory should be created."""
        project_path = docat.DOCAT_UPLOAD_FOLDER / "new-project"
        assert not project_path.exists()
        
        zip_bytes = create_test_zip({
            "../../etc/passwd": b"malicious",
            "index.html": b"<html></html>",
        })
        
        response = client_with_claimed_project.post(
            "/api/new-project/1.0.0",
            files={"file": ("test.zip", zip_bytes, "application/zip")}
        )
        
        assert response.status_code == 400
        assert not project_path.exists(), "Project directory should not be created on validation failure"


class TestUploadRollback:
    """Tests for upload rollback on failure."""

    def test_extraction_failure_rollback(self, client_with_claimed_project):
        """If extraction fails, created directories should be cleaned up."""
        valid_zip = create_test_zip({
            "index.html": b"<html></html>",
        })
        
        with patch("docat.app.extract_archive") as mock_extract:
            mock_extract.side_effect = Exception("Simulated extraction failure")
            
            response = client_with_claimed_project.post(
                "/api/rollback-test/1.0.0",
                files={"file": ("test.zip", valid_zip, "application/zip")}
            )
        
        assert response.status_code == 400
        data = response.json()
        assert data["success"] is False
        assert data["error_type"] == "extraction_failed"
        
        project_path = docat.DOCAT_UPLOAD_FOLDER / "rollback-test"
        version_path = project_path / "1.0.0"
        
        assert not version_path.exists(), "Version directory should be cleaned up on extraction failure"

    def test_existing_version_preserved_on_validation_failure(self, client_with_claimed_project, temp_project_version):
        """If updating an existing version and validation fails, the original should be preserved."""
        temp_project_version("existing-project", "1.0.0")
        
        original_index = docat.DOCAT_UPLOAD_FOLDER / "existing-project" / "1.0.0" / "index.html"
        assert original_index.exists()
        
        invalid_zip = create_test_zip({
            "../../etc/passwd": b"malicious",
        })
        
        response = client_with_claimed_project.post(
            "/api/existing-project/1.0.0",
            files={"file": ("test.zip", invalid_zip, "application/zip")}
        )
        
        assert response.status_code == 400
        assert original_index.exists(), "Original version should be preserved on validation failure"
