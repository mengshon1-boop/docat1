"""
docat indexer
~~~~~~~~~~~~~

Full-text search indexer for docat documentation.
"""

import html
import os
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from tinydb import Query, TinyDB
from tinydb.table import Document

INDEX_DB_PATH = "index.json"


class MatchField(Enum):
    CONTENT = "content"
    FILE_NAME = "file_name"
    FILE_PATH = "file_path"
    PROJECT = "project"
    VERSION = "version"


@dataclass
class MatchInfo:
    field: MatchField
    matched_text: str
    score: float


WEIGHTS = {
    MatchField.FILE_NAME: 5.0,
    MatchField.PROJECT: 4.0,
    MatchField.VERSION: 3.0,
    MatchField.FILE_PATH: 2.0,
    MatchField.CONTENT: 1.0,
}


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
    tokens = []
    text_lower = text.lower()

    semantic_versions = re.findall(
        r"\b\d+\.\d+(?:\.\d+)?(?:[._-][a-zA-Z0-9]+)?\b",
        text_lower,
    )
    tokens.extend(semantic_versions)

    hyphenated = re.findall(
        r"\b[a-zA-Z][a-zA-Z0-9]*(?:-[a-zA-Z0-9]+)+\b",
        text_lower,
    )
    tokens.extend(hyphenated)

    underscored = re.findall(
        r"\b[a-zA-Z][a-zA-Z0-9]*(?:_[a-zA-Z0-9]+)+\b",
        text_lower,
    )
    tokens.extend(underscored)

    dotted = re.findall(
        r"\b[a-zA-Z][a-zA-Z0-9]*(?:\.[a-zA-Z0-9]+)+\b",
        text_lower,
    )
    tokens.extend(dotted)

    simple_tokens = re.findall(r"\b[a-zA-Z0-9_]{2,}\b", text_lower)
    tokens.extend(simple_tokens)

    return list(set(tokens))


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
                        content_tokens = tokenize(text)
                        relative_path = str(file_path.relative_to(version_path))
                        file_name = file_path.name

                        project_tokens = tokenize(project)
                        version_tokens = tokenize(version)
                        file_name_tokens = tokenize(file_name)
                        file_path_tokens = tokenize(relative_path)

                        all_tokens = list(
                            set(content_tokens + project_tokens + version_tokens + file_name_tokens + file_path_tokens)
                        )

                        doc = Document(
                            {
                                "project": project,
                                "version": version,
                                "file_path": relative_path,
                                "file_name": file_name,
                                "content": text,
                                "tokens": all_tokens,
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


def find_token_positions(text: str, query_tokens: list[str]) -> list[tuple[int, int, str]]:
    """
    Find all positions of query tokens in text.

    Args:
        text: Text to search in
        query_tokens: Tokens to find

    Returns:
        List of (start, end, matched_token) tuples
    """
    positions: list[tuple[int, int, str]] = []
    text_lower = text.lower()

    for token in query_tokens:
        token_lower = token.lower()
        pos = 0
        while True:
            pos = text_lower.find(token_lower, pos)
            if pos == -1:
                break
            positions.append((pos, pos + len(token), token))
            pos += 1

    return positions


def generate_snippet_from_field(
    field_value: str,
    query_tokens: list[str],
    field_name: str,
    context_chars: int = 60,
) -> str:
    """
    Generate a snippet from a specific field.

    Args:
        field_value: Value of the field
        query_tokens: Search query tokens
        field_name: Name of the field for prefix
        context_chars: Number of context characters

    Returns:
        Formatted snippet with field indicator
    """
    if not field_value:
        return ""

    positions = find_token_positions(field_value, query_tokens)

    if not positions:
        return f"[{field_name}]: {field_value}"

    positions.sort(key=lambda x: x[0])

    best_start = max(0, positions[0][0] - context_chars)
    best_end = min(len(field_value), positions[-1][1] + context_chars)

    snippet = field_value[best_start:best_end]

    if best_start > 0:
        snippet = "..." + snippet
    if best_end < len(field_value):
        snippet = snippet + "..."

    return f"[{field_name}]: {snippet}"


def find_best_matching_field(
    doc: dict[str, Any],
    query_tokens: list[str],
) -> tuple[MatchInfo | None, float]:
    """
    Find which field has the best match for the query tokens.

    Args:
        doc: Document from index
        query_tokens: Search query tokens

    Returns:
        Tuple of (MatchInfo or None, total_score)
    """
    best_match: MatchInfo | None = None
    total_score = 0.0

    fields_to_check = [
        (MatchField.FILE_NAME, doc.get("file_name", "")),
        (MatchField.PROJECT, doc.get("project", "")),
        (MatchField.VERSION, doc.get("version", "")),
        (MatchField.FILE_PATH, doc.get("file_path", "")),
        (MatchField.CONTENT, doc.get("content", "")),
    ]

    for field, value in fields_to_check:
        if not value:
            continue

        value_lower = value.lower()
        matched_count = sum(1 for t in query_tokens if t.lower() in value_lower)

        if matched_count > 0:
            score = matched_count * WEIGHTS[field]
            total_score += score

            if best_match is None or score > best_match.score:
                best_match = MatchInfo(field=field, matched_text=value, score=score)

    return best_match, total_score


def find_matching_snippet(content: str, query_tokens: list[str], context_chars: int = 80) -> str:
    """
    Find a snippet of content that contains the query terms.

    Args:
        content: Full document content
        query_tokens: Search query tokens
        context_chars: Number of characters to include around matches

    Returns:
        A snippet with context around the match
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


def generate_result_snippet(
    doc: dict[str, Any],
    query_tokens: list[str],
    best_match: MatchInfo | None,
) -> str:
    """
    Generate the appropriate snippet for search results.

    Args:
        doc: Document from index
        query_tokens: Search query tokens
        best_match: Information about the best matching field

    Returns:
        Formatted snippet string
    """
    if best_match is None:
        content = doc.get("content", "")
        if content:
            return find_matching_snippet(content, query_tokens)
        return ""

    if best_match.field == MatchField.CONTENT:
        content = doc.get("content", "")
        return find_matching_snippet(content, query_tokens)

    field_display_names = {
        MatchField.FILE_NAME: "文件名",
        MatchField.PROJECT: "项目",
        MatchField.VERSION: "版本",
        MatchField.FILE_PATH: "路径",
    }

    field_name = field_display_names.get(best_match.field, best_match.field.value)
    return generate_snippet_from_field(best_match.matched_text, query_tokens, field_name)


def tokens_match_query(doc_tokens: list[str], query_tokens: list[str]) -> bool:
    """
    Check if document tokens match query tokens with partial matching support.

    Args:
        doc_tokens: Tokens from the document
        query_tokens: Tokens from the search query

    Returns:
        True if there's a match
    """
    for qt in query_tokens:
        for dt in doc_tokens:
            if qt in dt or dt in qt:
                return True
    return False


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

    DocIndex = Query()

    filter_expr = DocIndex.doc_id.exists()

    if project:
        filter_expr = filter_expr & (DocIndex.project == project)

    if version:
        filter_expr = filter_expr & (DocIndex.version == version)

    if not include_hidden:
        filter_expr = filter_expr & (DocIndex.hidden == False)  # noqa: E712

    docs = index_db.search(filter_expr)

    results: list[dict[str, Any]] = []

    query_lower = query.lower()

    for doc in docs:
        doc_tokens = doc.get("tokens", [])

        token_match = tokens_match_query(doc_tokens, query_tokens)

        if not token_match:
            project_name = doc.get("project", "").lower()
            version_name = doc.get("version", "").lower()
            file_name = doc.get("file_name", "").lower()
            file_path = doc.get("file_path", "").lower()

            metadata_match = False
            for qt in query_tokens:
                if (
                    qt in project_name
                    or qt in version_name
                    or qt in file_name
                    or qt in file_path
                ):
                    metadata_match = True
                    break

            if not metadata_match:
                continue

        best_match, total_score = find_best_matching_field(doc, query_tokens)

        if total_score == 0:
            continue

        snippet = generate_result_snippet(doc, query_tokens, best_match)

        results.append(
            {
                "project": doc["project"],
                "version": doc["version"],
                "file_path": doc["file_path"],
                "file_name": doc["file_name"],
                "score": total_score,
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
    docs = index_db.search(DocIndex.project == old_project_name)

    if not docs:
        return 0

    for doc in docs:
        project_tokens = tokenize(new_project_name)
        existing_tokens = doc.get("tokens", [])

        old_project_tokens = tokenize(old_project_name)
        new_tokens = [t for t in existing_tokens if t not in old_project_tokens]
        new_tokens = list(set(new_tokens + project_tokens))

        index_db.update(
            {"project": new_project_name, "tokens": new_tokens},
            doc_ids=[doc.doc_id],
        )

    return len(docs)
