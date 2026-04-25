from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel


@dataclass(frozen=True)
class TokenStatus:
    valid: bool
    reason: str


class ApiResponse(BaseModel):
    message: str


class ClaimResponse(ApiResponse):
    token: str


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
