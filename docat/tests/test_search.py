"""
Tests for the search functionality.
"""

import io
import zipfile
from datetime import datetime
from unittest.mock import patch

import docat.app as docat
from docat.indexer import (
    extract_text_from_html,
    find_matching_snippet,
    tokenize,
)


def create_test_html(content: str, title: str = "Page") -> bytes:
    """
    Create a simple HTML file with given content.

    IMPORTANT: This function uses default title "Page" to ensure
    title does not interfere with metadata-only search tests.
    """
    html = f"""
    <!DOCTYPE html>
    <html>
    <head><title>{title}</title></head>
    <body>
        <h1>{title}</h1>
        <p>{content}</p>
    </body>
    </html>
    """.encode("utf-8")
    return html


def create_metadata_search_html() -> bytes:
    """
    Create an HTML file with generic content that won't interfere with
    metadata-only search tests (file name, project name, version, path).

    Uses generic words that won't match search keywords used in tests.
    """
    return create_test_html(
        "Generic documentation content with placeholder text. "
        "Sample paragraph with neutral words like example, sample, content.",
        title="Documentation",
    )


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_basic_text(_, client_with_claimed_project):
    """
    Test that basic text search works correctly.
    """
    html_content = create_test_html(
        "This is a documentation about Python programming. "
        "Python is a great language for data science and web development.",
        title="Python Guide",
    )

    upload_response = client_with_claimed_project.post(
        "/api/python-docs/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=python")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["query"] == "python"
    assert search_data["total"] >= 1
    assert len(search_data["results"]) >= 1

    result = search_data["results"][0]
    assert result["project"] == "python-docs"
    assert result["version"] == "1.0.0"
    assert result["score"] > 0
    assert "python" in result["snippet"].lower()


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_multiple_versions(_, client_with_claimed_project):
    """
    Test search across multiple versions of the same project.
    """
    html_v1 = create_test_html(
        "This is version 1.0 content. It contains legacy functionality.",
        title="Legacy",
    )
    html_v2 = create_test_html(
        "This is version 2.0 content. It has modern functionality.",
        title="Modern",
    )

    upload_v1 = client_with_claimed_project.post(
        "/api/my-project/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_v1), "text/html")},
    )
    assert upload_v1.status_code == 201

    upload_v2 = client_with_claimed_project.post(
        "/api/my-project/2.0.0",
        files={"file": ("index.html", io.BytesIO(html_v2), "text/html")},
    )
    assert upload_v2.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=functionality")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 2

    versions = {r["version"] for r in search_data["results"]}
    assert "1.0.0" in versions
    assert "2.0.0" in versions


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_hidden_version_filtered(_, client_with_claimed_project):
    """
    Test that hidden versions are excluded from search results by default.
    """
    html_public = create_test_html(
        "This is the public version content.",
        title="Public",
    )
    html_hidden = create_test_html(
        "This is the hidden version content with confidential material.",
        title="Hidden",
    )

    upload_public = client_with_claimed_project.post(
        "/api/test-project/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_public), "text/html")},
    )
    assert upload_public.status_code == 201

    upload_hidden = client_with_claimed_project.post(
        "/api/test-project/2.0.0",
        files={"file": ("index.html", io.BytesIO(html_hidden), "text/html")},
    )
    assert upload_hidden.status_code == 201

    hide_response = client_with_claimed_project.post(
        "/api/test-project/2.0.0/hide",
        headers={"Docat-Api-Key": "1234"},
    )
    assert hide_response.status_code == 200

    search_response = client_with_claimed_project.get("/api/search?q=confidential")
    assert search_response.status_code == 200

    search_data = search_response.json()
    versions = {r["version"] for r in search_data["results"]}
    assert "1.0.0" not in versions
    assert "2.0.0" not in versions

    search_public_content = client_with_claimed_project.get("/api/search?q=public")
    search_public_data = search_public_content.json()
    public_versions = {r["version"] for r in search_public_data["results"]}
    assert "1.0.0" in public_versions
    assert "2.0.0" not in public_versions


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_include_hidden_versions(_, client_with_claimed_project):
    """
    Test that hidden versions can be included in search with include_hidden=true.
    """
    html_hidden = create_test_html(
        "This is the hidden version content with classified material.",
        title="Hidden",
    )

    upload_response = client_with_claimed_project.post(
        "/api/hidden-project/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_hidden), "text/html")},
    )
    assert upload_response.status_code == 201

    hide_response = client_with_claimed_project.post(
        "/api/hidden-project/1.0.0/hide",
        headers={"Docat-Api-Key": "1234"},
    )
    assert hide_response.status_code == 200

    search_default = client_with_claimed_project.get("/api/search?q=classified")
    assert search_default.json()["total"] == 0

    search_with_hidden = client_with_claimed_project.get("/api/search?q=classified&include_hidden=true")
    assert search_with_hidden.json()["total"] >= 1


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_after_delete(_, client_with_claimed_project):
    """
    Test that deleted versions are removed from search results.
    """
    html_content = create_test_html(
        "This documentation contains temporary material.",
        title="Temporary",
    )

    upload_response = client_with_claimed_project.post(
        "/api/temp-project/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_before = client_with_claimed_project.get("/api/search?q=temporary")
    assert search_before.json()["total"] >= 1

    delete_response = client_with_claimed_project.delete(
        "/api/temp-project/1.0.0",
        headers={"Docat-Api-Key": "1234"},
    )
    assert delete_response.status_code == 200

    search_after = client_with_claimed_project.get("/api/search?q=temporary")
    assert search_after.json()["total"] == 0


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_no_results(_, client_with_claimed_project):
    """
    Test that search returns empty results for non-matching queries.
    """
    html_content = create_test_html(
        "This is normal documentation content.",
        title="Normal",
    )

    upload_response = client_with_claimed_project.post(
        "/api/normal-project/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=nonexistentkeywordxyz123")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["query"] == "nonexistentkeywordxyz123"
    assert search_data["total"] == 0
    assert search_data["results"] == []


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_filter_by_project(_, client_with_claimed_project):
    """
    Test that search can be filtered by project.
    """
    html_project1 = create_test_html(
        "Content with shared keyword in both projects.",
        title="Project One",
    )
    html_project2 = create_test_html(
        "Content with shared keyword in both projects.",
        title="Project Two",
    )

    client_with_claimed_project.post(
        "/api/project-one/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_project1), "text/html")},
    )
    client_with_claimed_project.post(
        "/api/project-two/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_project2), "text/html")},
    )

    search_all = client_with_claimed_project.get("/api/search?q=shared")
    assert search_all.json()["total"] == 2

    search_project_one = client_with_claimed_project.get("/api/search?q=shared&project=project-one")
    assert search_project_one.json()["total"] == 1
    assert search_project_one.json()["results"][0]["project"] == "project-one"


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_filter_by_version(_, client_with_claimed_project):
    """
    Test that search can be filtered by version.
    """
    html_v1 = create_test_html(
        "Content with shared word.",
        title="V1",
    )
    html_v2 = create_test_html(
        "Content with shared word.",
        title="V2",
    )

    client_with_claimed_project.post(
        "/api/version-test/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_v1), "text/html")},
    )
    client_with_claimed_project.post(
        "/api/version-test/2.0.0",
        files={"file": ("index.html", io.BytesIO(html_v2), "text/html")},
    )

    search_all = client_with_claimed_project.get("/api/search?q=shared")
    assert search_all.json()["total"] == 2

    search_v1 = client_with_claimed_project.get("/api/search?q=shared&project=version-test&version=1.0.0")
    assert search_v1.json()["total"] == 1
    assert search_v1.json()["results"][0]["version"] == "1.0.0"


def test_extract_text_from_html():
    """
    Test that HTML text extraction works correctly.
    """
    html = """
    <!DOCTYPE html>
    <html>
    <head><title>Test Page</title></head>
    <body>
        <h1>Hello World</h1>
        <p>This is a <strong>test</strong> paragraph.</p>
        <script>console.log('should be removed');</script>
    </body>
    </html>
    """

    text = extract_text_from_html(html)

    assert "Hello World" in text
    assert "This is a test paragraph" in text
    assert "console.log" not in text
    assert "<script>" not in text
    assert "<strong>" not in text


def test_tokenize():
    """
    Test tokenization of search terms.
    """
    text = "Hello, World! This is a test_123."

    tokens = tokenize(text)

    assert "hello" in tokens
    assert "world" in tokens
    assert "this" in tokens
    assert "test_123" in tokens


def test_tokenize_semantic_versions():
    """
    Test tokenization supports semantic version numbers.
    """
    text = "Version 2.5.0 and 1.0.0 are available. Check 2.5-beta release."

    tokens = tokenize(text)

    assert "2.5.0" in tokens
    assert "1.0.0" in tokens
    assert "2.5" in tokens


def test_tokenize_hyphenated_words():
    """
    Test tokenization supports hyphenated words.
    """
    text = "The quick-start guide and user-manual are available."

    tokens = tokenize(text)

    assert "quick-start" in tokens
    assert "user-manual" in tokens


def test_tokenize_dotted_words():
    """
    Test tokenization supports dotted names like file names.
    """
    text = "Check index.html and config.json files."

    tokens = tokenize(text)

    assert "index.html" in tokens
    assert "config.json" in tokens


def test_find_matching_snippet():
    """
    Test snippet extraction with matching terms.
    """
    content = "This is the beginning. Here is the target word we want to find. This is the end."
    query_tokens = ["target", "word"]

    snippet = find_matching_snippet(content, query_tokens, context_chars=30)

    assert "target" in snippet.lower()
    assert "word" in snippet.lower()


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_by_file_name_metadata_only(_, client_with_claimed_project):
    """
    Test that searching by file name works when keyword is NOT in content.

    This is a critical test to verify metadata search works correctly.
    The search keyword 'aztec' appears only in the file name, NOT in content.
    """
    html_content = create_metadata_search_html()

    upload_response = client_with_claimed_project.post(
        "/api/file-name-test/1.0.0",
        files={"file": ("aztec-guide.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=aztec")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 1

    result = search_data["results"][0]
    assert result["file_name"] == "aztec-guide.html"
    assert "aztec" in result["snippet"].lower() or "文件名" in result["snippet"]


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_by_project_name_metadata_only(_, client_with_claimed_project):
    """
    Test that searching by project name works when keyword is NOT in content.

    The search keyword 'quantum' appears only in the project name, NOT in content.
    """
    html_content = create_metadata_search_html()

    upload_response = client_with_claimed_project.post(
        "/api/quantum-framework/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=quantum")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 1

    result = search_data["results"][0]
    assert result["project"] == "quantum-framework"


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_by_version_name_metadata_only(_, client_with_claimed_project):
    """
    Test that searching by version number works when keyword is NOT in content.

    The version '3.14.0' uses pi digits that won't be confused with content.
    """
    html_content = create_metadata_search_html()

    upload_response = client_with_claimed_project.post(
        "/api/version-meta-test/3.14.0",
        files={"file": ("index.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=3.14")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 1

    result = search_data["results"][0]
    assert result["version"] == "3.14.0"


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_by_file_path_metadata_only(_, client_with_claimed_project):
    """
    Test that searching by file path works when keyword is NOT in content.

    The path keyword 'xenon' appears only in the file path, NOT in content.
    Uses zip upload to create nested directory structure.
    """
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as zf:
        html_index = create_metadata_search_html()
        html_xenon = create_metadata_search_html()

        zf.writestr("index.html", html_index)
        zf.writestr("xenon-docs/guide.html", html_xenon)

    zip_buffer.seek(0)

    upload_response = client_with_claimed_project.post(
        "/api/path-meta-test/1.0.0",
        files={"file": ("docs.zip", zip_buffer, "application/zip")},
    )
    assert upload_response.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=xenon")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 1

    found_xenon_path = any(
        "xenon" in r["file_path"].lower() or "xenon" in r["snippet"].lower()
        for r in search_data["results"]
    )
    assert found_xenon_path


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_overwrite_upload_updates_index(_, client_with_claimed_project):
    """
    Test that overwriting upload removes old index and adds new content.

    Old content has keyword 'ancient', new content has keyword 'futuristic'.
    These are distinct to ensure index is properly updated.
    """
    old_html = create_test_html(
        "This is the old content about ancient topics.",
        title="Old",
    )
    new_html = create_test_html(
        "This is the new content about futuristic topics.",
        title="New",
    )

    first_upload = client_with_claimed_project.post(
        "/api/overwrite-test/1.0.0",
        files={"file": ("index.html", io.BytesIO(old_html), "text/html")},
    )
    assert first_upload.status_code == 201

    search_old = client_with_claimed_project.get("/api/search?q=ancient")
    assert search_old.json()["total"] >= 1

    search_new_before = client_with_claimed_project.get("/api/search?q=futuristic")
    assert search_new_before.json()["total"] == 0

    second_upload = client_with_claimed_project.post(
        "/api/overwrite-test/1.0.0",
        files={"file": ("index.html", io.BytesIO(new_html), "text/html")},
        headers={"Docat-Api-Key": "1234"},
    )
    assert second_upload.status_code == 201

    search_old_after = client_with_claimed_project.get("/api/search?q=ancient")
    assert search_old_after.json()["total"] == 0

    search_new_after = client_with_claimed_project.get("/api/search?q=futuristic")
    assert search_new_after.json()["total"] >= 1


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_result_ordering_by_field_weight(_, client_with_claimed_project):
    """
    Test that file name matches rank higher than content matches.

    File 'jupiter.html' has content that does NOT contain 'jupiter'.
    File 'mars.html' has content that DOES contain 'jupiter'.

    Result: jupiter.html (filename match) should rank higher.
    """
    html_jupiter_file = create_test_html(
        "This file talks about other planets, not the keyword.",
        title="Other",
    )
    html_mars_file = create_test_html(
        "This file talks about jupiter planet in its content.",
        title="Content",
    )

    client_with_claimed_project.post(
        "/api/rank-test/1.0.0",
        files={"file": ("mars.html", io.BytesIO(html_mars_file), "text/html")},
    )
    client_with_claimed_project.post(
        "/api/rank-test/1.0.0",
        files={"file": ("jupiter.html", io.BytesIO(html_jupiter_file), "text/html")},
        headers={"Docat-Api-Key": "1234"},
    )

    search_response = client_with_claimed_project.get("/api/search?q=jupiter")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 2

    first_result = search_data["results"][0]
    second_result = search_data["results"][1]

    assert first_result["file_name"] == "jupiter.html"
    assert first_result["score"] >= second_result["score"]


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_show_version_restores_in_search_results(_, client_with_claimed_project):
    """
    Test that showing a version (after hiding) restores it in search results.

    Uses keyword 'topsecret' that only appears in hidden version.
    """
    html_content = create_test_html(
        "This content contains topsecret material.",
        title="Classified",
    )

    upload_response = client_with_claimed_project.post(
        "/api/hide-show-meta-test/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_before_hide = client_with_claimed_project.get("/api/search?q=topsecret")
    assert search_before_hide.json()["total"] >= 1

    hide_response = client_with_claimed_project.post(
        "/api/hide-show-meta-test/1.0.0/hide",
        headers={"Docat-Api-Key": "1234"},
    )
    assert hide_response.status_code == 200

    search_after_hide = client_with_claimed_project.get("/api/search?q=topsecret")
    assert search_after_hide.json()["total"] == 0

    show_response = client_with_claimed_project.post(
        "/api/hide-show-meta-test/1.0.0/show",
        headers={"Docat-Api-Key": "1234"},
    )
    assert show_response.status_code == 200

    search_after_show = client_with_claimed_project.get("/api/search?q=topsecret")
    assert search_after_show.json()["total"] >= 1
