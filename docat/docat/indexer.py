"""
docat indexer
~~~~~~~~~~~~~

Full-text search indexer for docat documentation.
"""

import html
import os
import re
from pathlib import Path
from typing import Any

from tinydb import Query, TinyDB
from tinydb.table import Document

INDEX_DB_PATH = "index.json"


def extract_text_from_html(html_content: str) -> str:
    """
    Extract text content from HTML.

    Args:
        html_content: Raw HTML content as string

    Returns:
        Extracted plain text
    """
    text = html_content

    text = re.sub(r"<!DOCTYPE.*?>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<script.*?>.*?</script>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<style.*?>.*?</style>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<noscript.*?>.*?</noscript>", " ", text, flags=re.IGNORECASE | re.DOTALL)

    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</p>", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</h[1-6]>", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</li>", "\n", text, flags=re.IGNORECASE)

    text = re.sub(r"<[^>]+>", " ", text)

    text = html.unescape(text)

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)

    return text.strip()


def extract_text(file_path: Path) -> str:
    """
    Extract text content from a file based on its extension.

    Args:
        file_path: Path to the file

    Returns:
        Extracted text content, or empty string if file type not supported
    """
    suffix = file_path.suffix.lower()

    supported_types = [
        ".html",
        ".htm",
        ".txt",
        ".md",
        ".rst",
        ".markdown",
    ]

    if suffix not in supported_types:
        return ""

    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()

        if suffix in [".html", ".htm"]:
            return extract_text_from_html(content)
        else:
            return content
    except Exception:
        return ""


def tokenize(text: str) -> list[str]:
    """
    Tokenize text into words for indexing.

    Args:
        text: Input text

    Returns:
        List of tokens (lowercase words)
    """
    tokens = re.findall(r"\b[a-zA-Z0-9_]{2,}\b", text.lower())
    return tokens


def get_index_db(db_path: Path) -> TinyDB:
    """
    Return the TinyDB instance for the search index.

    Args:
        db_path: Path to the index database file

    Returns:
        TinyDB instance
    """
    return TinyDB(db_path)


def is_version_hidden(version_path: Path) -> bool:
    """
    Check if a version is hidden (has a .hidden file).

    Args:
        version_path: Path to the version directory

    Returns:
        True if version is hidden
    """
    return (version_path / ".hidden").exists()


def index_version(
    index_db: TinyDB,
    upload_folder: Path,
    project: str,
    version: str,
    *,
    force_reindex: bool = False,
) -> int:
    """
    Index all documentation files for a project version.

    Args:
        index_db: The index database instance
        upload_folder: Base upload folder path
        project: Project name
        version: Version name
        force_reindex: Whether to reindex even if already indexed

    Returns:
        Number of files indexed
    """
    version_path = upload_folder / project / version

    if not version_path.exists():
        return 0

    if version_path.is_symlink():
        target = version_path.resolve()
        version = target.name
        version_path = target

    is_hidden = is_version_hidden(version_path)

    DocIndex = Query()
    existing_docs = index_db.search((DocIndex.project == project) & (DocIndex.version == version))

    if existing_docs and not force_reindex:
        return len(existing_docs)

    index_db.remove((DocIndex.project == project) & (DocIndex.version == version))

    indexed_count = 0
    file_queue = [version_path]

    while file_queue:
        current_path = file_queue.pop()

        try:
            for entry in os.scandir(current_path):
                if entry.is_dir(follow_symlinks=False):
                    file_queue.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    file_path = Path(entry.path)
                    text = extract_text(file_path)

                    if text:
                        tokens = tokenize(text)
                        relative_path = str(file_path.relative_to(version_path))

                        doc = Document(
                            {
                                "project": project,
                                "version": version,
                                "file_path": relative_path,
                                "file_name": file_path.name,
                                "content": text,
                                "tokens": tokens,
                                "hidden": is_hidden,
                            },
                            doc_id=None,
                        )
                        index_db.insert(doc)
                        indexed_count += 1
        except (OSError, PermissionError):
            continue

    return indexed_count


def remove_version_from_index(index_db: TinyDB, project: str, version: str) -> int:
    """
    Remove all entries for a project version from the index.

    Args:
        index_db: The index database instance
        project: Project name
        version: Version name

    Returns:
        Number of documents removed
    """
    DocIndex = Query()
    removed = index_db.remove((DocIndex.project == project) & (DocIndex.version == version))
    return len(removed)


def update_version_hidden_status(
    index_db: TinyDB,
    project: str,
    version: str,
    is_hidden: bool,
) -> int:
    """
    Update the hidden status for all documents in a version.

    Args:
        index_db: The index database instance
        project: Project name
        version: Version name
        is_hidden: Whether the version is hidden

    Returns:
        Number of documents updated
    """
    DocIndex = Query()
    updated = index_db.update(
        {"hidden": is_hidden},
        (DocIndex.project == project) & (DocIndex.version == version),
    )
    return len(updated)


def find_matching_snippet(content: str, query_tokens: list[str], context_chars: int = 80) -> str:
    """
    Find a snippet of content that contains the query terms.

    Args:
        content: Full document content
        query_tokens: Search query tokens
        context_chars: Number of characters to include around matches

    Returns:
        A snippet with matching terms highlighted (using [[]] brackets)
    """
    if not content or not query_tokens:
        return ""

    content_lower = content.lower()

    best_start = -1
    best_score = 0

    for token in query_tokens:
        pos = 0
        while True:
            pos = content_lower.find(token.lower(), pos)
            if pos == -1:
                break

            start = max(0, pos - context_chars)
            end = min(len(content), pos + len(token) + context_chars)

            snippet = content[start:end]
            score = sum(1 for t in query_tokens if t.lower() in snippet.lower())

            if score > best_score:
                best_score = score
                best_start = start

            pos += 1

    if best_start >= 0:
        start = max(0, best_start)
        end = min(len(content), best_start + context_chars * 2)

        snippet = content[start:end]

        if start > 0:
            snippet = "..." + snippet.lstrip()
        if end < len(content):
            snippet = snippet.rstrip() + "..."

        return snippet

    if len(content) <= context_chars * 2:
        return content

    return content[: context_chars * 2] + "..."


def search(
    index_db: TinyDB,
    query: str,
    *,
    project: str | None = None,
    version: str | None = None,
    include_hidden: bool = False,
) -> list[dict[str, Any]]:
    """
    Search the index for documents matching the query.

    Args:
        index_db: The index database instance
        query: Search query string
        project: Optional filter by project name
        version: Optional filter by version name
        include_hidden: Whether to include hidden versions

    Returns:
        List of matching documents with scores and snippets
    """
    query_tokens = tokenize(query)

    if not query_tokens:
        return []

    results: list[dict[str, Any]] = []

    DocIndex = Query()

    search_filter = DocIndex.tokens.any(query_tokens)

    if project:
        search_filter = search_filter & (DocIndex.project == project)

    if version:
        search_filter = search_filter & (DocIndex.version == version)

    if not include_hidden:
        search_filter = search_filter & (DocIndex.hidden == False)  # noqa: E712

    docs = index_db.search(search_filter)

    for doc in docs:
        doc_tokens = doc.get("tokens", [])

        matched_tokens = [t for t in query_tokens if t in doc_tokens]
        score = len(matched_tokens)

        file_name_score = sum(1 for t in query_tokens if t in doc["file_name"].lower())
        score += file_name_score * 2

        project_score = sum(1 for t in query_tokens if t in doc["project"].lower())
        score += project_score * 1.5

        snippet = find_matching_snippet(doc.get("content", ""), query_tokens)

        results.append(
            {
                "project": doc["project"],
                "version": doc["version"],
                "file_path": doc["file_path"],
                "file_name": doc["file_name"],
                "score": score,
                "snippet": snippet,
                "hidden": doc.get("hidden", False),
            }
        )

    results.sort(key=lambda x: x["score"], reverse=True)

    return results


def reindex_all(index_db: TinyDB, upload_folder: Path) -> int:
    """
    Reindex all projects and versions.

    Args:
        index_db: The index database instance
        upload_folder: Base upload folder path

    Returns:
        Total number of files indexed
    """
    index_db.truncate()

    total_indexed = 0

    if not upload_folder.exists():
        return total_indexed

    for project_entry in upload_folder.iterdir():
        if not project_entry.is_dir():
            continue

        project = project_entry.name

        for version_entry in project_entry.iterdir():
            if version_entry.is_dir() and not version_entry.is_symlink():
                version = version_entry.name
                count = index_version(index_db, upload_folder, project, version, force_reindex=True)
                total_indexed += count

    return total_indexed


def rename_project_in_index(index_db: TinyDB, old_project_name: str, new_project_name: str) -> int:
    """
    Update the project name in the index when a project is renamed.

    Args:
        index_db: The index database instance
        old_project_name: Old project name
        new_project_name: New project name

    Returns:
        Number of documents updated
    """
    DocIndex = Query()
    updated = index_db.update(
        {"project": new_project_name},
        DocIndex.project == old_project_name,
    )
    return len(updated)
