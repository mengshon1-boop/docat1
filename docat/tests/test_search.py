"""
Tests for the search functionality.
"""

import io
from datetime import datetime
from unittest.mock import patch

import docat.app as docat
from docat.indexer import extract_text_from_html, find_matching_snippet, tokenize


def create_test_html(content: str, title: str = "Test") -> bytes:
    """Create a simple HTML file with given content."""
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


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_basic_text(_, client_with_claimed_project):
    """
    Test that basic text search works correctly.
    """
    html_content = create_test_html(
        "This is a documentation about Python programming. "
        "Python is a great language for data science and web development.",
        "Python Guide",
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
        "This is version 1.0 documentation. It contains legacy API.",
        "Legacy Docs",
    )
    html_v2 = create_test_html(
        "This is version 2.0 documentation. It has new modern API.",
        "Modern Docs",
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

    search_response = client_with_claimed_project.get("/api/search?q=documentation")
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
        "This is the public version documentation.",
        "Public Docs",
    )
    html_hidden = create_test_html(
        "This is the hidden version documentation with secret content.",
        "Hidden Docs",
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

    search_response = client_with_claimed_project.get("/api/search?q=documentation")
    assert search_response.status_code == 200

    search_data = search_response.json()
    versions = {r["version"] for r in search_data["results"]}
    assert "1.0.0" in versions
    assert "2.0.0" not in versions


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_include_hidden_versions(_, client_with_claimed_project):
    """
    Test that hidden versions can be included in search with include_hidden=true.
    """
    html_hidden = create_test_html(
        "This is the hidden version documentation with special content.",
        "Hidden Docs",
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

    search_default = client_with_claimed_project.get("/api/search?q=special")
    assert search_default.json()["total"] == 0

    search_with_hidden = client_with_claimed_project.get("/api/search?q=special&include_hidden=true")
    assert search_with_hidden.json()["total"] >= 1


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_after_delete(_, client_with_claimed_project):
    """
    Test that deleted versions are removed from search results.
    """
    html_content = create_test_html(
        "This documentation will be deleted soon.",
        "Temporary Docs",
    )

    upload_response = client_with_claimed_project.post(
        "/api/temp-project/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_before = client_with_claimed_project.get("/api/search?q=deleted")
    assert search_before.json()["total"] >= 1

    delete_response = client_with_claimed_project.delete(
        "/api/temp-project/1.0.0",
        headers={"Docat-Api-Key": "1234"},
    )
    assert delete_response.status_code == 200

    search_after = client_with_claimed_project.get("/api/search?q=deleted")
    assert search_after.json()["total"] == 0


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_no_results(_, client_with_claimed_project):
    """
    Test that search returns empty results for non-matching queries.
    """
    html_content = create_test_html(
        "This is normal documentation content.",
        "Normal Docs",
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
        "Documentation for project one with shared keyword.",
        "Project One",
    )
    html_project2 = create_test_html(
        "Documentation for project two with shared keyword.",
        "Project Two",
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
        "Version 1 content with specific word.",
        "V1",
    )
    html_v2 = create_test_html(
        "Version 2 content with specific word.",
        "V2",
    )

    client_with_claimed_project.post(
        "/api/version-test/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_v1), "text/html")},
    )
    client_with_claimed_project.post(
        "/api/version-test/2.0.0",
        files={"file": ("index.html", io.BytesIO(html_v2), "text/html")},
    )

    search_all = client_with_claimed_project.get("/api/search?q=specific")
    assert search_all.json()["total"] == 2

    search_v1 = client_with_claimed_project.get("/api/search?q=specific&project=version-test&version=1.0.0")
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
    assert "2.5-beta" in tokens or any("2.5" in t for t in tokens)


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
def test_search_by_file_name(_, client_with_claimed_project):
    """
    Test that searching by file name works.
    """
    html_content = create_test_html(
        "Some content about installation.",
        "Installation Guide",
    )

    upload_response = client_with_claimed_project.post(
        "/api/file-search-project/1.0.0",
        files={"file": ("installation-guide.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=installation")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 1

    result = search_data["results"][0]
    assert result["file_name"] == "installation-guide.html"
    assert "installation" in result["snippet"].lower()


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_by_project_name(_, client_with_claimed_project):
    """
    Test that searching by project name works.
    """
    html_content = create_test_html(
        "Random content that doesn't contain the project name.",
        "Random Page",
    )

    upload_response = client_with_claimed_project.post(
        "/api/python-framework/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=python")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 1

    result = search_data["results"][0]
    assert result["project"] == "python-framework"


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_by_version_name(_, client_with_claimed_project):
    """
    Test that searching by version name works.
    """
    html_content = create_test_html(
        "Content without version reference.",
        "Test Page",
    )

    upload_response = client_with_claimed_project.post(
        "/api/version-search-test/2.5.0",
        files={"file": ("index.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=2.5")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 1

    result = search_data["results"][0]
    assert result["version"] == "2.5.0"


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_by_file_path(_, client_with_claimed_project):
    """
    Test that searching by file path works.
    """
    import zipfile

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as zf:
        html_index = create_test_html("Index content", "Index")
        html_api = create_test_html("API documentation", "API")

        zf.writestr("index.html", html_index)
        zf.writestr("docs/api-guide.html", html_api)

    zip_buffer.seek(0)

    upload_response = client_with_claimed_project.post(
        "/api/path-search-test/1.0.0",
        files={"file": ("docs.zip", zip_buffer, "application/zip")},
    )
    assert upload_response.status_code == 201

    search_response = client_with_claimed_project.get("/api/search?q=api")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 1

    found_api_file = any(
        "api" in r["file_path"].lower() or "api" in r["snippet"].lower() for r in search_data["results"]
    )
    assert found_api_file


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_overwrite_upload_updates_index(_, client_with_claimed_project):
    """
    Test that overwriting upload removes old index and adds new content.
    """
    old_html = create_test_html(
        "This is the OLD content about legacy topics.",
        "Old Content",
    )
    new_html = create_test_html(
        "This is the NEW content about modern features.",
        "New Content",
    )

    first_upload = client_with_claimed_project.post(
        "/api/overwrite-test/1.0.0",
        files={"file": ("index.html", io.BytesIO(old_html), "text/html")},
    )
    assert first_upload.status_code == 201

    search_old = client_with_claimed_project.get("/api/search?q=legacy")
    assert search_old.json()["total"] >= 1

    search_new_before = client_with_claimed_project.get("/api/search?q=modern")
    assert search_new_before.json()["total"] == 0

    second_upload = client_with_claimed_project.post(
        "/api/overwrite-test/1.0.0",
        files={"file": ("index.html", io.BytesIO(new_html), "text/html")},
        headers={"Docat-Api-Key": "1234"},
    )
    assert second_upload.status_code == 201

    search_old_after = client_with_claimed_project.get("/api/search?q=legacy")
    assert search_old_after.json()["total"] == 0

    search_new_after = client_with_claimed_project.get("/api/search?q=modern")
    assert search_new_after.json()["total"] >= 1


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_search_result_ordering_by_field_weight(_, client_with_claimed_project):
    """
    Test that file name matches rank higher than content matches.
    """
    html1 = create_test_html(
        "This document contains the word quickstart in its content.",
        "Doc 1",
    )
    html2 = create_test_html(
        "Some random content about other things.",
        "Doc 2",
    )

    client_with_claimed_project.post(
        "/api/rank-test/1.0.0",
        files={"file": ("other.html", io.BytesIO(html1), "text/html")},
    )
    client_with_claimed_project.post(
        "/api/rank-test/1.0.0",
        files={"file": ("quickstart.html", io.BytesIO(html2), "text/html")},
        headers={"Docat-Api-Key": "1234"},
    )

    search_response = client_with_claimed_project.get("/api/search?q=quickstart")
    assert search_response.status_code == 200

    search_data = search_response.json()
    assert search_data["total"] >= 2

    first_result = search_data["results"][0]
    second_result = search_data["results"][1]

    assert first_result["file_name"] == "quickstart.html"
    assert first_result["score"] >= second_result["score"]


@patch("docat.utils.get_version_timestamp", return_value=datetime(2000, 1, 1, 1, 1, 0))
def test_show_version_restores_in_search_results(_, client_with_claimed_project):
    """
    Test that showing a version (after hiding) restores it in search results.
    """
    html_content = create_test_html(
        "Content that will be hidden then shown.",
        "Test",
    )

    upload_response = client_with_claimed_project.post(
        "/api/hide-show-test/1.0.0",
        files={"file": ("index.html", io.BytesIO(html_content), "text/html")},
    )
    assert upload_response.status_code == 201

    search_before_hide = client_with_claimed_project.get("/api/search?q=hidden")
    assert search_before_hide.json()["total"] >= 1

    hide_response = client_with_claimed_project.post(
        "/api/hide-show-test/1.0.0/hide",
        headers={"Docat-Api-Key": "1234"},
    )
    assert hide_response.status_code == 200

    search_after_hide = client_with_claimed_project.get("/api/search?q=hidden")
    assert search_after_hide.json()["total"] == 0

    show_response = client_with_claimed_project.post(
        "/api/hide-show-test/1.0.0/show",
        headers={"Docat-Api-Key": "1234"},
    )
    assert show_response.status_code == 200

    search_after_show = client_with_claimed_project.get("/api/search?q=hidden")
    assert search_after_show.json()["total"] >= 1
