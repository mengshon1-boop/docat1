from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from pydantic import BaseModel


class Role(str, Enum):
    ADMIN = "admin"
    EDITOR = "editor"
    VISITOR = "visitor"


@dataclass(frozen=True)
class TokenStatus:
    valid: bool
    reason: str


class UploadErrorType(str, Enum):
    CORRUPTED_ZIP = "corrupted_zip"
    EMPTY_ZIP = "empty_zip"
    INVALID_PATH = "invalid_path"
    FILE_TOO_LARGE = "file_too_large"
    UNSUPPORTED_TYPE = "unsupported_type"
    NO_INDEX_HTML = "no_index_html"
    EXTRACTION_FAILED = "extraction_failed"
    SERVER_ERROR = "server_error"


class ApiResponse(BaseModel):
    message: str


class UploadResponse(ApiResponse):
    success: bool = True
    error_type: UploadErrorType | None = None
    details: str | None = None


class ClaimResponse(ApiResponse):
    token: str


class User(BaseModel):
    username: str
    role: Role = Role.VISITOR
    created_at: datetime | None = None


class UserCreate(BaseModel):
    username: str
    password: str
    role: Role = Role.VISITOR


class UserLogin(BaseModel):
    username: str
    password: str


class UserResponse(ApiResponse):
    user: User | None = None
    token: str | None = None


class Share(BaseModel):
    project: str
    version: str | None = None
    token: str
    created_by: str
    created_at: datetime
    expires_at: datetime | None = None
    is_active: bool = True


class ShareCreate(BaseModel):
    project: str
    version: str | None = None
    expires_days: int | None = None


class ShareResponse(ApiResponse):
    share_url: str | None = None
    token: str | None = None


class ProjectPermission(BaseModel):
    project: str
    user: str
    role: Role
    granted_by: str
    granted_at: datetime


class PermissionCreate(BaseModel):
    project: str
    username: str
    role: Role


class ProjectVersion(BaseModel):
    name: str
    timestamp: datetime
    tags: list[str]
    hidden: bool


class Project(BaseModel):
    name: str
    logo: bool
    storage: str
    versions: list[ProjectVersion]


class Projects(BaseModel):
    projects: list[Project]


class Stats(BaseModel):
    n_projects: int
    n_versions: int
    storage: str


class ProjectDetail(BaseModel):
    name: str
    storage: str
    versions: list[ProjectVersion]


class FileInfo(BaseModel):
    path: str
    name: str
    size: int
    is_binary: bool
    last_modified: datetime


class FileListResponse(BaseModel):
    files: list[FileInfo]


class DiffSegment(BaseModel):
    type: str
    content: str
    line_number_old: int | None = None
    line_number_new: int | None = None


class TextFileDiff(BaseModel):
    path: str
    segments: list[DiffSegment]
    added_lines: int
    removed_lines: int


class BinaryFileDiff(BaseModel):
    path: str
    size_old: int
    size_new: int
    size_change: int
    last_modified_old: datetime
    last_modified_new: datetime


class FileDiff(BaseModel):
    path: str
    type: str
    text_diff: TextFileDiff | None = None
    binary_diff: BinaryFileDiff | None = None


class CompareResponse(BaseModel):
    version_old: str
    version_new: str
    files_added: list[str]
    files_removed: list[str]
    files_modified: list[FileDiff]
    files_unchanged: list[str]
