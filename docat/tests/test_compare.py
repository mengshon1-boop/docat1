import io
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import docat.app as docat
from docat.utils import compute_file_hash, sanitize_path


class TestSanitizePath:
    """Tests for path sanitization to prevent path traversal attacks."""

    def test_normal_path(self):
        """Test that normal relative paths are allowed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_path = Path(tmpdir)

            result = sanitize_path(base_path, "index.html")
            assert result is not None
            assert str(result) == str(base_path / "index.html")

            result = sanitize_path(base_path, "subdir/file.txt")
            assert result is not None
            assert str(result) == str(base_path / "subdir" / "file.txt")

            result = sanitize_path(base_path, "assets/images/logo.png")
            assert result is not None
            assert str(result) == str(base_path / "assets" / "images" / "logo.png")

    def test_path_with_dot_dot(self):
        """Test that paths containing .. are rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_path = Path(tmpdir)

            assert sanitize_path(base_path, "../sensitive.txt") is None
            assert sanitize_path(base_path, "subdir/../sensitive.txt") is None
            assert sanitize_path(base_path, "../../etc/passwd") is None
            assert sanitize_path(base_path, "../") is None

    def test_absolute_path(self):
        """Test that absolute paths are rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_path = Path(tmpdir)

            assert sanitize_path(base_path, "/etc/passwd") is None
            assert sanitize_path(base_path, "\\\\server\\share") is None
            assert sanitize_path(base_path, "/") is None

    def test_path_with_leading_slash(self):
        """Test that paths starting with / or \\ are rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_path = Path(tmpdir)

            assert sanitize_path(base_path, "/etc/passwd") is None
            assert sanitize_path(base_path, "\\etc\\passwd") is None

    def test_resolve_outside_base(self):
        """Test that paths resolving outside base are rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_path = Path(tmpdir)

            tricky_paths = [
                "subdir/../../sensitive.txt",
                "a/../b/../../sensitive.txt",
                "..\\..\\sensitive.txt",
            ]

            for path in tricky_paths:
                assert sanitize_path(base_path, path) is None, f"Path '{path}' should be rejected"

    def test_empty_path(self):
        """Test empty path handling."""
        with tempfile.TemporaryDirectory() as tmpdir:
            base_path = Path(tmpdir)

            result = sanitize_path(base_path, "")
            assert result is not None
            assert str(result) == str(base_path)


class TestComputeFileHash:
    """Tests for file hash computation."""

    def test_compute_hash_same_content(self):
        """Test that same content produces same hash."""
        with tempfile.NamedTemporaryFile(delete=False, mode="wb") as f:
            f.write(b"Hello, World!")
            temp_path = Path(f.name)

        try:
            hash1 = compute_file_hash(temp_path)
            hash2 = compute_file_hash(temp_path)

            assert hash1 == hash2
            assert hash1 != ""
        finally:
            temp_path.unlink()

    def test_compute_hash_different_content(self):
        """Test that different content produces different hashes."""
        with tempfile.NamedTemporaryFile(delete=False, mode="wb") as f1:
            f1.write(b"Hello, World!")
            temp_path1 = Path(f1.name)

        with tempfile.NamedTemporaryFile(delete=False, mode="wb") as f2:
            f2.write(b"Hello, World?")
            temp_path2 = Path(f2.name)

        try:
            hash1 = compute_file_hash(temp_path1)
            hash2 = compute_file_hash(temp_path2)

            assert hash1 != hash2
            assert hash1 != ""
            assert hash2 != ""
        finally:
            temp_path1.unlink()
            temp_path2.unlink()

    def test_compute_hash_non_existent_file(self):
        """Test that non-existent file returns empty string."""
        non_existent = Path("/non/existent/file.txt")
        assert compute_file_hash(non_existent) == ""

    def test_compute_hash_different_algorithms(self):
        """Test that different algorithms produce different hashes."""
        with tempfile.NamedTemporaryFile(delete=False, mode="wb") as f:
            f.write(b"Hello, World!")
            temp_path = Path(f.name)

        try:
            hash_sha256 = compute_file_hash(temp_path, "sha256")
            hash_md5 = compute_file_hash(temp_path, "md5")

            assert hash_sha256 != hash_md5
            assert len(hash_sha256) == 64
            assert len(hash_md5) == 32
        finally:
            temp_path.unlink()


class TestCompareVersionsAPI:
    """Tests for the compare versions API endpoints."""

    def test_compare_versions_normal_flow(self, client):
        """Test normal version comparison flow."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World v1.0.0</h1>")

        version_1_0_1 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.1"
        version_1_0_1.mkdir(parents=True)
        (version_1_0_1 / "index.html").write_text("<h1>Hello World v1.0.1</h1>")

        response = client.get("/api/test-project/compare/1.0.0/1.0.1")
        data = response.json()

        assert response.status_code == 200
        assert data["version_old"] == "1.0.0"
        assert data["version_new"] == "1.0.1"

    def test_compare_versions_project_not_found(self, client):
        """Test comparing versions of a non-existent project."""
        response = client.get("/api/non-existent-project/compare/1.0.0/1.0.1")

        assert response.status_code == 404

    def test_compare_versions_old_version_not_found(self, client):
        """Test comparing with a non-existent old version."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World</h1>")

        response = client.get("/api/test-project/compare/non-existent/1.0.0")

        assert response.status_code == 404

    def test_compare_versions_new_version_not_found(self, client):
        """Test comparing with a non-existent new version."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World</h1>")

        response = client.get("/api/test-project/compare/1.0.0/non-existent")

        assert response.status_code == 404


class TestFileContentAPI:
    """Tests for the file content API endpoint."""

    def test_get_file_content_text_file(self, client):
        """Test getting content of a text file."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World</h1>")

        response = client.get("/api/test-project/1.0.0/file/index.html")
        data = response.json()

        assert response.status_code == 200
        assert data["type"] == "text"
        assert data["path"] == "index.html"
        assert "<h1>Hello World</h1>" in "".join(data["content"])

    def test_get_file_content_binary_file(self, client):
        """Test getting info of a binary file."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")

        response = client.get("/api/test-project/1.0.0/file/image.png")
        data = response.json()

        assert response.status_code == 200
        assert data["type"] == "binary"
        assert data["path"] == "image.png"
        assert data["size"] > 0

    def test_get_file_content_file_not_found(self, client):
        """Test getting a non-existent file."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World</h1>")

        response = client.get("/api/test-project/1.0.0/file/non-existent.txt")

        assert response.status_code == 404

    def test_get_file_content_project_not_found(self, client):
        """Test getting file from non-existent project."""
        response = client.get("/api/non-existent-project/1.0.0/file/index.html")

        assert response.status_code == 404

    def test_get_file_content_version_not_found(self, client):
        """Test getting file from non-existent version."""
        project_path = docat.DOCAT_UPLOAD_FOLDER / "test-project"
        project_path.mkdir(parents=True)

        response = client.get("/api/test-project/non-existent-version/file/index.html")

        assert response.status_code == 404

    def test_get_file_content_path_traversal_attack(self, client):
        """Test that path traversal attacks are blocked."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World</h1>")

        attack_paths = [
            "../secret.txt",
            "../../etc/passwd",
            "subdir/../sensitive.txt",
            "/etc/passwd",
            "..\\..\\windows\\system32\\drivers\\etc\\hosts",
        ]

        for attack_path in attack_paths:
            response = client.get(f"/api/test-project/1.0.0/file/{attack_path}")
            assert response.status_code in [400, 404], f"Path '{attack_path}' should be blocked"


class TestFileListAPI:
    """Tests for the file list API endpoint."""

    def test_get_file_list_normal(self, client):
        """Test getting file list for a version."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World</h1>")

        subdir = version_1_0_0 / "assets"
        subdir.mkdir()
        (subdir / "style.css").write_text("body { color: red; }")

        response = client.get("/api/test-project/1.0.0/files")
        data = response.json()

        assert response.status_code == 200
        assert len(data["files"]) == 2

        paths = {f["path"] for f in data["files"]}
        assert "index.html" in paths
        assert "assets/style.css" in paths

    def test_get_file_list_project_not_found(self, client):
        """Test getting file list for non-existent project."""
        response = client.get("/api/non-existent-project/1.0.0/files")

        assert response.status_code == 404

    def test_get_file_list_version_not_found(self, client):
        """Test getting file list for non-existent version."""
        project_path = docat.DOCAT_UPLOAD_FOLDER / "test-project"
        project_path.mkdir(parents=True)

        response = client.get("/api/test-project/non-existent-version/files")

        assert response.status_code == 404


class TestCompareVersionsFunctionality:
    """Tests for the version comparison functionality."""

    def test_text_file_content_change(self, client):
        """Test that text file content changes are detected."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World</h1>")

        version_1_0_1 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.1"
        version_1_0_1.mkdir(parents=True)
        (version_1_0_1 / "index.html").write_text("<h1>Hello World Updated</h1>")

        response = client.get("/api/test-project/compare/1.0.0/1.0.1")
        data = response.json()

        assert response.status_code == 200
        assert len(data["files_modified"]) == 1
        assert data["files_modified"][0]["type"] == "text"
        assert data["files_modified"][0]["text_diff"]["added_lines"] > 0
        assert data["files_modified"][0]["text_diff"]["removed_lines"] > 0

    def test_text_file_same_content(self, client):
        """Test that text files with same content are marked as unchanged."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World</h1>")

        version_1_0_1 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.1"
        version_1_0_1.mkdir(parents=True)
        (version_1_0_1 / "index.html").write_text("<h1>Hello World</h1>")

        response = client.get("/api/test-project/compare/1.0.0/1.0.1")
        data = response.json()

        assert response.status_code == 200
        assert "index.html" in data["files_unchanged"]

    def test_binary_file_change(self, client):
        """Test that binary file changes are detected."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRversion1")

        version_1_0_1 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.1"
        version_1_0_1.mkdir(parents=True)
        (version_1_0_1 / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRversion2_modified")

        response = client.get("/api/test-project/compare/1.0.0/1.0.1")
        data = response.json()

        assert response.status_code == 200
        assert len(data["files_modified"]) == 1
        assert data["files_modified"][0]["type"] == "binary"

    def test_binary_file_same_content(self, client):
        """Test that binary files with same content are marked as unchanged."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRcontent")

        version_1_0_1 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.1"
        version_1_0_1.mkdir(parents=True)
        (version_1_0_1 / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRcontent")

        response = client.get("/api/test-project/compare/1.0.0/1.0.1")
        data = response.json()

        assert response.status_code == 200
        assert "image.png" in data["files_unchanged"]

    def test_added_file(self, client):
        """Test that added files are detected."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World</h1>")

        version_1_0_1 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.1"
        version_1_0_1.mkdir(parents=True)
        (version_1_0_1 / "index.html").write_text("<h1>Hello World</h1>")
        (version_1_0_1 / "new-file.txt").write_text("This is a new file")

        response = client.get("/api/test-project/compare/1.0.0/1.0.1")
        data = response.json()

        assert response.status_code == 200
        assert "new-file.txt" in data["files_added"]

    def test_removed_file(self, client):
        """Test that removed files are detected."""
        version_1_0_0 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.0"
        version_1_0_0.mkdir(parents=True)
        (version_1_0_0 / "index.html").write_text("<h1>Hello World</h1>")
        (version_1_0_0 / "old-file.txt").write_text("This is an old file")

        version_1_0_1 = docat.DOCAT_UPLOAD_FOLDER / "test-project" / "1.0.1"
        version_1_0_1.mkdir(parents=True)
        (version_1_0_1 / "index.html").write_text("<h1>Hello World</h1>")

        response = client.get("/api/test-project/compare/1.0.0/1.0.1")
        data = response.json()

        assert response.status_code == 200
        assert "old-file.txt" in data["files_removed"]
