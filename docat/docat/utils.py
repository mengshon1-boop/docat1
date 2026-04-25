"""
docat utilities
"""

import difflib
import hashlib
import io
import os
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from functools import cache
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from docat.models import (
    BinaryFileDiff,
    DiffSegment,
    FileDiff,
    FileInfo,
    FileListResponse,
    Project,
    ProjectDetail,
    Projects,
    ProjectVersion,
    Stats,
    TextFileDiff,
    UploadErrorType,
)


@dataclass(frozen=True)
class UploadValidationResult:
    valid: bool
    error_type: UploadErrorType | None = None
    error_message: str | None = None
    details: str | None = None


MAX_FILE_SIZE = 500 * 1024 * 1024
ALLOWED_EXTENSIONS = {
    ".html", ".htm", ".css", ".js", ".json",
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico",
    ".pdf", ".txt", ".md",
    ".woff", ".woff2", ".ttf", ".eot",
    ".xml", ".yaml", ".yml", ".toml",
    ".map", ".wasm"
}

NGINX_CONFIG_PATH = Path("/etc/nginx/locations.d")
UPLOAD_FOLDER = "doc"
DB_PATH = "db.json"


def sanitize_path(base_path: Path, user_path: str) -> Path | None:
    """
    Sanitize a user-provided path to prevent path traversal attacks.
    
    Returns the resolved absolute path if it's within the base_path,
    otherwise returns None.
    """
    try:
        user_path_obj = Path(user_path)
        
        if user_path_obj.is_absolute():
            return None
        
        if ".." in user_path_obj.parts:
            return None
        
        if user_path.startswith("/") or user_path.startswith("\\"):
            return None
        
        resolved_base = base_path.resolve()
        resolved_path = (resolved_base / user_path).resolve()
        
        relative_path = resolved_path.relative_to(resolved_base)
        
        if ".." in str(relative_path):
            return None
        
        return resolved_path
    except (ValueError, RuntimeError):
        return None


def compute_file_hash(file_path: Path, algorithm: str = "sha256") -> str:
    """
    Compute the hash of a file using the specified algorithm.
    
    Defaults to SHA-256 for security, but can use other algorithms
    like md5 for faster (but less secure) comparisons.
    """
    hash_func = hashlib.new(algorithm)
    
    try:
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                hash_func.update(chunk)
        return hash_func.hexdigest()
    except Exception:
        return ""


def is_dir(self):
    """Return True if this archive member is a directory."""
    if self.filename.endswith("/"):
        return True
    # The ZIP format specification requires to use forward slashes
    # as the directory separator, but in practice some ZIP files
    # created on Windows can use backward slashes.  For compatibility
    # with the extraction code which already handles this:
    if os.path.altsep:
        return self.filename.endswith((os.path.sep, os.path.altsep))
    return False


# Patch is_dir to allow windows zip files to be
# extracted correctly
# see: https://github.com/python/cpython/issues/117084
ZipInfo.is_dir = is_dir  # type: ignore[method-assign]


def validate_zip_file(zip_bytes: bytes) -> UploadValidationResult:
    """
    Validate a zip file before extraction.
    
    Checks:
    1. Is it a valid zip file?
    2. Is it empty (no files)?
    3. Are all file paths valid (no path traversal)?
    4. Are individual files within size limits?
    5. Are all file types allowed?
    
    Returns:
        UploadValidationResult with validation status and error details
    """
    try:
        with io.BytesIO(zip_bytes) as zip_buffer:
            with ZipFile(zip_buffer, "r") as zipf:
                file_list = zipf.infolist()
                
                if not file_list:
                    return UploadValidationResult(
                        valid=False,
                        error_type=UploadErrorType.EMPTY_ZIP,
                        error_message="The zip file is empty",
                        details="No files found in the zip archive. Please ensure your zip contains at least one file."
                    )
                
                has_files = False
                invalid_paths = []
                oversized_files = []
                unsupported_types = []
                index_html_found = False
                
                for info in file_list:
                    if info.is_dir():
                        continue
                    
                    has_files = True
                    
                    filename = info.filename
                    
                    if filename == "index.html" or filename.endswith("/index.html"):
                        if "/" not in filename:
                            index_html_found = True
                    
                    if is_invalid_path(filename):
                        invalid_paths.append(filename)
                        continue
                    
                    if info.file_size > MAX_FILE_SIZE:
                        oversized_files.append(f"{filename} ({readable_size(info.file_size)})")
                        continue
                    
                    ext = Path(filename).suffix.lower()
                    if ext and ext not in ALLOWED_EXTENSIONS:
                        unsupported_types.append(f"{filename} ({ext})")
                
                if not has_files:
                    return UploadValidationResult(
                        valid=False,
                        error_type=UploadErrorType.EMPTY_ZIP,
                        error_message="The zip file contains no valid files",
                        details="The zip archive only contains directories or is empty. Please ensure it contains at least one document file."
                    )
                
                if invalid_paths:
                    return UploadValidationResult(
                        valid=False,
                        error_type=UploadErrorType.INVALID_PATH,
                        error_message="Invalid file paths detected in zip file",
                        details=f"The following paths are invalid: {', '.join(invalid_paths[:5])}. "
                                f"Paths must not contain '..' or start with '/'. "
                                f"Found {len(invalid_paths)} invalid path(s) total."
                    )
                
                if oversized_files:
                    return UploadValidationResult(
                        valid=False,
                        error_type=UploadErrorType.FILE_TOO_LARGE,
                        error_message="File size limit exceeded",
                        details=f"The following files exceed the maximum size of {readable_size(MAX_FILE_SIZE)}: "
                                f"{', '.join(oversized_files[:5])}. "
                                f"Found {len(oversized_files)} oversized file(s) total."
                    )
                
                if unsupported_types:
                    return UploadValidationResult(
                        valid=False,
                        error_type=UploadErrorType.UNSUPPORTED_TYPE,
                        error_message="Unsupported file types detected",
                        details=f"The following file types are not allowed: {', '.join(unsupported_types[:5])}. "
                                f"Allowed types include: html, css, js, images, fonts, and common document formats. "
                                f"Found {len(unsupported_types)} unsupported file(s) total."
                    )
                
                return UploadValidationResult(
                    valid=True,
                    error_type=None,
                    error_message=None,
                    details=None
                )
                
    except zipfile.BadZipFile as e:
        return UploadValidationResult(
            valid=False,
            error_type=UploadErrorType.CORRUPTED_ZIP,
            error_message="The zip file is corrupted",
            details=f"Failed to read zip file: {str(e)}. Please ensure the file is a valid zip archive."
        )
    except Exception as e:
        return UploadValidationResult(
            valid=False,
            error_type=UploadErrorType.SERVER_ERROR,
            error_message="Error validating zip file",
            details=f"Unexpected error during validation: {str(e)}"
        )


def is_invalid_path(filename: str) -> bool:
    """
    Check if a file path is invalid (path traversal, absolute paths, etc.).
    
    Returns True if the path is invalid, False if it's safe.
    """
    if not filename:
        return True
    
    if ".." in filename.split("/") or ".." in filename.split("\\"):
        return True
    
    if filename.startswith("/") or filename.startswith("\\"):
        return True
    
    if ":" in filename and len(filename) > 2 and filename[1] == ":":
        return True
    
    try:
        if "\x00" in filename:
            return True
    except Exception:
        pass
    
    return False


def create_symlink(source, destination):
    """
    Create a symlink from source to destination, if the
    destination is already a symlink, it will be overwritten.

    Args:
        source (pathlib.Path): path to the source
        destination (pathlib.Path): path to the destination
    """
    if not destination.exists() or (destination.exists() and destination.is_symlink()):
        if destination.is_symlink():
            destination.unlink()  # overwrite existing tag
        destination.symlink_to(source)
        return True
    else:
        return False


def extract_archive(target_file, destination):
    """
    Extracts the given archive to the directory
    and deletes the source afterwards.

    Args:
        target_file (pathlib.Path): target archive
        destination: (pathlib.Path): destination of the extracted archive
    """
    if target_file.suffix == ".zip":
        # this is required to extract zip files created
        # on windows machines (https://stackoverflow.com/a/52091659/12356463)
        os.path.altsep = "\\"
        with ZipFile(target_file, "r") as zipf:
            zipf.extractall(path=destination)
        target_file.unlink()  # remove the zip file


def remove_docs(project: str, version: str, upload_folder_path: Path):
    """
    Delete documentation

    Args:
        project (str): name of the project
        version (str): project version
    """
    docs = upload_folder_path / project / version
    if docs.exists():
        # remove the requested version
        # rmtree can not remove a symlink
        if docs.is_symlink():
            docs.unlink()
        else:
            shutil.rmtree(docs)

        # remove dead symlinks
        for link in (s for s in docs.parent.iterdir() if s.is_symlink()):
            if not link.resolve().exists():
                link.unlink()

        # remove size info
        (upload_folder_path / project / ".size").unlink(missing_ok=True)

        # remove empty projects
        if not [d for d in docs.parent.iterdir() if d.is_dir()]:
            docs.parent.rmdir()
            nginx_config = NGINX_CONFIG_PATH / f"{project}-doc.conf"
            if nginx_config.exists():
                nginx_config.unlink()
    else:
        return f"Could not find version '{docs}'"


def calculate_token(password, salt):
    """
    Wrapper function for pbkdf2_hmac to ensure consistent use of
    hash digest algorithm and iteration count.

    Args:
        password (str): the password to hash
        salt (byte): the salt used for the password
    """
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000).hex()


def is_forbidden_project_name(name: str) -> bool:
    """
    Checks if the given project name is forbidden.
    The project name is forbidden if it conflicts with
    a page on the docat website.
    """
    name = name.lower().strip()
    return name in ["upload", "claim", "delete", "help", "doc", "api"]


UNITS_MAPPING = [
    (1 << 50, " PB"),
    (1 << 40, " TB"),
    (1 << 30, " GB"),
    (1 << 20, " MB"),
    (1 << 10, " KB"),
    (1, " byte"),
]


def readable_size(bytes: int) -> str:
    """
    Get human-readable file sizes.
    simplified version of https://pypi.python.org/pypi/hurry.filesize/

    https://stackoverflow.com/a/12912296/12356463
    """
    size_suffix = ""
    for factor, suffix in UNITS_MAPPING:
        if bytes >= factor:
            size_suffix = suffix
            break

    amount = int(bytes / factor)
    if size_suffix == " byte" and amount > 1:
        size_suffix = size_suffix + "s"

    if amount == 0:
        size_suffix = " bytes"

    return str(amount) + size_suffix


@cache
def get_dir_size(path: Path) -> int:
    """
    Calculate the total size of a directory.

    Results are cached (memoizing) by path.
    """
    total = 0
    with os.scandir(path) as it:
        for entry in it:
            if entry.is_symlink():
                # skip symlinks
                pass
            elif entry.is_file():
                total += entry.stat().st_size
            elif entry.is_dir():
                total += get_dir_size(entry.path)
    return total


@cache
def get_system_stats(upload_folder_path: Path) -> Stats:
    """
    Return all docat statistics.

    Results are cached (memoizing) by path.
    """
    dirs = 0
    versions = 0
    size = 0
    # Note: Not great nesting with the deep nesting
    # but it needs to run fast, consider speed when refactoring!
    with os.scandir(upload_folder_path) as root:
        for f in root:
            if f.is_dir():
                dirs += 1
                with os.scandir(f.path) as project:
                    for v in project:
                        if v.is_dir() and not v.is_symlink():
                            size += get_dir_size(v.path)
                            versions += 1

    return Stats(
        n_projects=dirs,
        n_versions=versions,
        storage=readable_size(size),
    )


def get_all_projects(upload_folder_path: Path, include_hidden: bool) -> Projects:
    """
    Returns all projects in the upload folder.
    """
    projects: list[Project] = []

    for project in sorted(upload_folder_path.iterdir()):
        if not project.is_dir():
            continue

        details = get_project_details(upload_folder_path, project.name, include_hidden)

        if details is None:
            continue

        if len(details.versions) < 1:
            continue

        project_name = str(project.relative_to(upload_folder_path))
        project_has_logo = (upload_folder_path / project / "logo").exists()
        projects.append(
            Project(
                name=project_name,
                logo=project_has_logo,
                versions=details.versions,
                storage=readable_size(get_dir_size(upload_folder_path / project)),
            )
        )

    return Projects(projects=projects)


def get_version_timestamp(version_folder: Path) -> datetime:
    """
    Returns the timestamp of a version
    """
    return datetime.fromtimestamp(version_folder.stat().st_ctime)


def get_project_details(upload_folder_path: Path, project_name: str, include_hidden: bool) -> ProjectDetail | None:
    """
    Returns all versions and tags for a project.
    """
    docs_folder = upload_folder_path / project_name

    if not docs_folder.exists():
        return None

    tags = [x for x in docs_folder.iterdir() if x.is_dir() and x.is_symlink()]

    def should_include(name: str) -> bool:
        if include_hidden:
            return True

        return not (docs_folder / name / ".hidden").exists()

    return ProjectDetail(
        name=project_name,
        storage=readable_size(get_dir_size(docs_folder)),
        versions=sorted(
            [
                ProjectVersion(
                    name=str(x.relative_to(docs_folder)),
                    tags=[str(t.relative_to(docs_folder)) for t in tags if t.resolve() == x],
                    timestamp=get_version_timestamp(x),
                    hidden=(docs_folder / x.name / ".hidden").exists(),
                )
                for x in docs_folder.iterdir()
                if x.is_dir() and not x.is_symlink() and should_include(x.name)
            ],
            key=lambda k: k.name,
            reverse=True,
        ),
    )


def is_binary_file(file_path: Path) -> bool:
    """
    Check if a file is binary by looking for null bytes in the first 1024 bytes.
    """
    try:
        with open(file_path, 'rb') as f:
            chunk = f.read(1024)
            if b'\x00' in chunk:
                return True
        return False
    except Exception:
        return True


def get_file_list(version_path: Path) -> FileListResponse:
    """
    Get a list of all files in a version directory.
    """
    files: list[FileInfo] = []
    
    if not version_path.exists():
        return FileListResponse(files=files)
    
    for root, dirs, filenames in os.walk(version_path):
        for filename in filenames:
            file_path = Path(root) / filename
            if file_path.name == ".hidden":
                continue
            try:
                stat = file_path.stat()
                relative_path = str(file_path.relative_to(version_path)).replace('\\', '/')
                files.append(FileInfo(
                    path=relative_path,
                    name=filename,
                    size=stat.st_size,
                    is_binary=is_binary_file(file_path),
                    last_modified=datetime.fromtimestamp(stat.st_mtime),
                ))
            except Exception:
                continue
    
    return FileListResponse(files=files)


def read_text_file(file_path: Path) -> list[str]:
    """
    Read a text file and return its lines.
    """
    try:
        with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
            return f.readlines()
    except Exception:
        return []


def compute_text_diff(
    path: str,
    lines_old: list[str],
    lines_new: list[str]
) -> TextFileDiff:
    """
    Compute the difference between two text files.
    """
    segments: list[DiffSegment] = []
    added_lines = 0
    removed_lines = 0
    
    matcher = difflib.SequenceMatcher(None, lines_old, lines_new)
    
    line_num_old = 1
    line_num_new = 1
    
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == 'equal':
            for i in range(i1, i2):
                segments.append(DiffSegment(
                    type='equal',
                    content=lines_old[i],
                    line_number_old=line_num_old,
                    line_number_new=line_num_new,
                ))
                line_num_old += 1
                line_num_new += 1
        elif tag == 'delete':
            for i in range(i1, i2):
                segments.append(DiffSegment(
                    type='delete',
                    content=lines_old[i],
                    line_number_old=line_num_old,
                    line_number_new=None,
                ))
                line_num_old += 1
                removed_lines += 1
        elif tag == 'insert':
            for j in range(j1, j2):
                segments.append(DiffSegment(
                    type='insert',
                    content=lines_new[j],
                    line_number_old=None,
                    line_number_new=line_num_new,
                ))
                line_num_new += 1
                added_lines += 1
        elif tag == 'replace':
            for i in range(i1, i2):
                segments.append(DiffSegment(
                    type='delete',
                    content=lines_old[i],
                    line_number_old=line_num_old,
                    line_number_new=None,
                ))
                line_num_old += 1
                removed_lines += 1
            for j in range(j1, j2):
                segments.append(DiffSegment(
                    type='insert',
                    content=lines_new[j],
                    line_number_old=None,
                    line_number_new=line_num_new,
                ))
                line_num_new += 1
                added_lines += 1
    
    return TextFileDiff(
        path=path,
        segments=segments,
        added_lines=added_lines,
        removed_lines=removed_lines,
    )


def compare_versions(
    version_old_path: Path,
    version_new_path: Path,
    version_old_name: str,
    version_new_name: str
) -> tuple[list[str], list[str], list[FileDiff], list[str]]:
    """
    Compare two versions and return the differences.
    
    Returns:
        files_added, files_removed, files_modified, files_unchanged
    """
    files_old = get_file_list(version_old_path)
    files_new = get_file_list(version_new_path)
    
    paths_old = {f.path for f in files_old.files}
    paths_new = {f.path for f in files_new.files}
    
    files_added = list(paths_new - paths_old)
    files_removed = list(paths_old - paths_new)
    files_modified: list[FileDiff] = []
    files_unchanged: list[str] = []
    
    for path in paths_old & paths_new:
        file_old = next((f for f in files_old.files if f.path == path), None)
        file_new = next((f for f in files_new.files if f.path == path), None)
        
        if file_old is None or file_new is None:
            continue
        
        is_binary_old = file_old.is_binary
        is_binary_new = file_new.is_binary
        
        if is_binary_old or is_binary_new:
            hash_old = compute_file_hash(version_old_path / path)
            hash_new = compute_file_hash(version_new_path / path)
            
            if hash_old == hash_new and hash_old != "":
                files_unchanged.append(path)
            else:
                binary_diff = BinaryFileDiff(
                    path=path,
                    size_old=file_old.size,
                    size_new=file_new.size,
                    size_change=file_new.size - file_old.size,
                    last_modified_old=file_old.last_modified,
                    last_modified_new=file_new.last_modified,
                )
                files_modified.append(FileDiff(
                    path=path,
                    type='binary',
                    binary_diff=binary_diff,
                ))
        else:
            lines_old = read_text_file(version_old_path / path)
            lines_new = read_text_file(version_new_path / path)
            
            if lines_old == lines_new:
                files_unchanged.append(path)
            else:
                text_diff = compute_text_diff(path, lines_old, lines_new)
                files_modified.append(FileDiff(
                    path=path,
                    type='text',
                    text_diff=text_diff,
                ))
    
    return files_added, files_removed, files_modified, files_unchanged
