"""
docat
~~~~~

Host your docs. Simple. Versioned. Fancy.

:copyright: (c) 2019 by docat, https://github.com/docat-org/docat
:license: MIT, see LICENSE for more details.
"""

import logging
import os
import secrets
import shutil
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

import magic
from fastapi import APIRouter, Depends, FastAPI, File, Header, Response, UploadFile, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from starlette.responses import JSONResponse
from tinydb import Query, TinyDB

from docat.models import (
    ApiResponse,
    ClaimResponse,
    CompareResponse,
    FileListResponse,
    PermissionCreate,
    ProjectDetail,
    Projects,
    Role,
    Share,
    ShareCreate,
    ShareResponse,
    Stats,
    TokenStatus,
    UploadErrorType,
    UploadResponse,
    User,
    UserCreate,
    UserLogin,
    UserResponse,
)
from docat.utils import (
    DB_PATH,
    UPLOAD_FOLDER,
    calculate_token,
    compare_versions,
    create_symlink,
    extract_archive,
    extract_archive_safely,
    get_all_projects,
    get_dir_size,
    get_file_list,
    get_project_details,
    get_system_stats,
    is_binary_file,
    is_forbidden_project_name,
    read_text_file,
    remove_docs,
    sanitize_path,
    validate_zip_file,
)

DOCAT_STORAGE_PATH = Path(os.getenv("DOCAT_STORAGE_PATH", Path("/var/docat")))
DOCAT_DB_PATH = DOCAT_STORAGE_PATH / DB_PATH
DOCAT_UPLOAD_FOLDER = DOCAT_STORAGE_PATH / UPLOAD_FOLDER

db: TinyDB | None = None

logger = logging.getLogger(__name__)


def get_db() -> TinyDB:
    """Return the TinyDB instance. Use cached 'db' if available (for testing)."""
    global db
    if db is not None:
        return db
    return TinyDB(DOCAT_DB_PATH)


security = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: TinyDB = Depends(get_db),
) -> User | None:
    """Get the current authenticated user from the Bearer token."""
    if credentials is None:
        return None
    
    token = credentials.credentials
    UserQuery = Query()
    tokens_table = db.table("user_tokens")
    token_record = tokens_table.search(UserQuery.token == token)
    
    if not token_record:
        return None
    
    token_data = token_record[0]
    expires_at = datetime.fromisoformat(token_data["expires_at"]) if token_data.get("expires_at") else None
    
    if expires_at and expires_at < datetime.now():
        tokens_table.remove(UserQuery.token == token)
        return None
    
    users_table = db.table("users")
    user_record = users_table.search(UserQuery.username == token_data["username"])
    
    if not user_record:
        return None
    
    user_data = user_record[0]
    return User(
        username=user_data["username"],
        role=Role(user_data["role"]),
        created_at=datetime.fromisoformat(user_data["created_at"]) if user_data.get("created_at") else None,
    )


def init_admin_user(db: TinyDB):
    """Initialize the default admin user if not exists.
    
    Note: In production, users should set DOCAT_ADMIN_PASSWORD environment variable.
    Default password is 'admin' but should be changed immediately.
    """
    UserQuery = Query()
    users_table = db.table("users")
    
    admin_exists = users_table.search(UserQuery.role == Role.ADMIN.value)
    if admin_exists:
        return
    
    admin_password = os.getenv("DOCAT_ADMIN_PASSWORD", "admin")
    salt = os.urandom(32)
    password_hash = calculate_token(admin_password, salt)
    
    users_table.insert({
        "username": "admin",
        "password": password_hash,
        "salt": salt.hex(),
        "role": Role.ADMIN.value,
        "created_at": datetime.now().isoformat(),
    })
    
    logger.info(
        "Default admin user created: username=admin. "
        "Please set DOCAT_ADMIN_PASSWORD environment variable in production."
    )


def check_permission_for_write(
    user: User | None,
    project: str,
    db: TinyDB,
    docat_api_key: str | None = None,
) -> tuple[bool, str]:
    """
    Check if a user has permission to perform write operations on a project.
    
    Priority:
    1. Bearer token (new RBAC system) - highest priority
    2. Docat-Api-Key (legacy system) - fallback for backward compatibility
    
    Returns:
        (has_permission, error_message)
    """
    if user is not None:
        if user.role == Role.ADMIN:
            return (True, "")
        
        if user.role == Role.EDITOR:
            PermissionQuery = Query()
            permissions_table = db.table("permissions")
            project_permission = permissions_table.search(
                (PermissionQuery.project == project) & 
                (PermissionQuery.user == user.username)
            )
            if project_permission:
                return (True, "")
            
            claims_table = db.table("claims")
            UserClaimQuery = Query()
            user_claims = claims_table.search(UserClaimQuery.claimed_by == user.username)
            for claim in user_claims:
                if claim["name"] == project:
                    return (True, "")
            
            return (False, "Insufficient permissions for this project")
        
        return (False, "Insufficient permissions: editor or admin role required")
    
    if docat_api_key is not None:
        token_status = check_token_for_project(db, docat_api_key, project)
        if token_status.valid:
            return (True, "")
        return (False, token_status.reason)
    
    return (False, "Authentication required: provide Bearer token or Docat-Api-Key")


def check_token_for_project(db, token, project) -> TokenStatus:
    """Legacy token check for Docat-Api-Key."""
    Project = Query()
    table = db.table("claims")
    result = table.search(Project.name == project)

    if result and token:
        token_hash = calculate_token(token, bytes.fromhex(result[0]["salt"]))
        if result[0]["token"] == token_hash:
            return TokenStatus(True, "Docat-Api-Key token is valid")
        else:
            return TokenStatus(False, f"Docat-Api-Key token is not valid for {project}")
    else:
        return TokenStatus(False, f"Please provide a header with a valid Docat-Api-Key token for {project}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Application lifespan handler."""
    DOCAT_UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    db = TinyDB(DOCAT_DB_PATH)
    init_admin_user(db)
    yield


app = FastAPI(
    title="docat",
    description="API for docat, https://github.com/docat-org/docat",
    openapi_url="/api/v1/openapi.json",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)
router = APIRouter()
project_router = APIRouter()


@router.get("/api/stats", response_model=Stats, status_code=status.HTTP_200_OK)
def get_stats():
    if not DOCAT_UPLOAD_FOLDER.exists():
        return Stats(n_projects=0, n_versions=0, storage="0 B")
    return get_system_stats(DOCAT_UPLOAD_FOLDER)


@router.get("/api/projects", response_model=Projects, status_code=status.HTTP_200_OK)
def get_projects(include_hidden: bool = False):
    if not DOCAT_UPLOAD_FOLDER.exists():
        return Projects(projects=[])
    return get_all_projects(DOCAT_UPLOAD_FOLDER, include_hidden)


@router.get(
    "/api/projects/{project}",
    response_model=ProjectDetail,
    status_code=status.HTTP_200_OK,
    responses={status.HTTP_404_NOT_FOUND: {"model": ApiResponse}},
)
def get_project(project, include_hidden: bool = False):
    details = get_project_details(DOCAT_UPLOAD_FOLDER, project, include_hidden)

    if not details:
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"message": f"Project {project} does not exist"})

    return details


@project_router.post("/api/{project}/icon", response_model=ApiResponse, status_code=status.HTTP_200_OK)
def upload_icon(
    project: str,
    response: Response,
    file: UploadFile = File(...),
    docat_api_key: str | None = Header(None),
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    project_base_path = DOCAT_UPLOAD_FOLDER / project
    icon_path = project_base_path / "logo"

    if not project_base_path.exists():
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=f"Project {project} not found")

    mime_type_checker = magic.Magic(mime=True)
    mime_type = mime_type_checker.from_buffer(file.file.read())

    if not mime_type.startswith("image/"):
        response.status_code = status.HTTP_400_BAD_REQUEST
        return ApiResponse(message="Icon must be an image")

    has_permission, error_msg = check_permission_for_write(
        current_user, project, db, docat_api_key
    )
    
    if not has_permission:
        if current_user is None and docat_api_key is None:
            response.status_code = status.HTTP_401_UNAUTHORIZED
        else:
            response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message=error_msg)

    if icon_path.is_file():
        os.remove(icon_path)

    file.file.seek(0)
    with icon_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    get_system_stats.cache_clear()
    get_dir_size.cache_clear()

    return ApiResponse(message="Icon successfully uploaded")


@project_router.post("/api/{project}/{version}/hide", response_model=ApiResponse, status_code=status.HTTP_200_OK)
def hide_version(
    project: str,
    version: str,
    response: Response,
    docat_api_key: str | None = Header(None),
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    project_base_path = DOCAT_UPLOAD_FOLDER / project
    version_path = project_base_path / version
    hidden_file = version_path / ".hidden"

    if not project_base_path.exists():
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=f"Project {project} not found")

    if not version_path.exists():
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=f"Version {version} not found")

    if hidden_file.exists():
        response.status_code = status.HTTP_400_BAD_REQUEST
        return ApiResponse(message=f"Version {version} is already hidden")

    has_permission, error_msg = check_permission_for_write(
        current_user, project, db, docat_api_key
    )
    
    if not has_permission:
        if current_user is None and docat_api_key is None:
            response.status_code = status.HTTP_401_UNAUTHORIZED
        else:
            response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message=error_msg)

    with open(hidden_file, "w") as f:
        f.close()

    return ApiResponse(message=f"Version {version} is now hidden")


@project_router.post("/api/{project}/{version}/show", response_model=ApiResponse, status_code=status.HTTP_200_OK)
def show_version(
    project: str,
    version: str,
    response: Response,
    docat_api_key: str | None = Header(None),
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    project_base_path = DOCAT_UPLOAD_FOLDER / project
    version_path = project_base_path / version
    hidden_file = version_path / ".hidden"

    if not project_base_path.exists():
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=f"Project {project} not found")

    if not version_path.exists():
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=f"Version {version} not found")

    if not hidden_file.exists():
        response.status_code = status.HTTP_400_BAD_REQUEST
        return ApiResponse(message=f"Version {version} is not hidden")

    has_permission, error_msg = check_permission_for_write(
        current_user, project, db, docat_api_key
    )
    
    if not has_permission:
        if current_user is None and docat_api_key is None:
            response.status_code = status.HTTP_401_UNAUTHORIZED
        else:
            response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message=error_msg)

    os.remove(hidden_file)

    return ApiResponse(message=f"Version {version} is now shown")


@project_router.post("/api/{project}/{version}", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
def upload(
    project: str,
    version: str,
    response: Response,
    file: UploadFile = File(...),
    docat_api_key: str | None = Header(None),
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    if is_forbidden_project_name(project):
        response.status_code = status.HTTP_400_BAD_REQUEST
        return UploadResponse(
            success=False,
            message=f'Project name "{project}" is forbidden, as it conflicts with pages in docat web.'
        )

    if file.filename is None:
        response.status_code = status.HTTP_400_BAD_REQUEST
        return UploadResponse(
            success=False,
            error_type=UploadErrorType.SERVER_ERROR,
            message="No file provided for upload"
        )

    project_base_path = DOCAT_UPLOAD_FOLDER / project
    base_path = project_base_path / version
    original_version_exists = base_path.exists() and not base_path.is_symlink()

    if base_path.is_symlink():
        response.status_code = status.HTTP_409_CONFLICT
        return UploadResponse(
            success=False,
            message="Cannot overwrite existing tag with new version."
        )

    if project_base_path.exists():
        has_permission, error_msg = check_permission_for_write(
            current_user, project, db, docat_api_key
        )
        
        if not has_permission:
            if current_user is None and docat_api_key is None:
                response.status_code = status.HTTP_401_UNAUTHORIZED
            else:
                response.status_code = status.HTTP_403_FORBIDDEN
            return UploadResponse(
                success=False,
                message=error_msg
            )
    else:
        if current_user is None:
            response.status_code = status.HTTP_401_UNAUTHORIZED
            return UploadResponse(
                success=False,
                message="Authentication required to create new projects"
            )
        
        if current_user.role not in [Role.ADMIN, Role.EDITOR]:
            response.status_code = status.HTTP_403_FORBIDDEN
            return UploadResponse(
                success=False,
                message="Insufficient permissions to create new projects"
            )

    try:
        file_bytes = file.file.read()
    except Exception as e:
        logger.exception("Failed to read uploaded file")
        response.status_code = status.HTTP_400_BAD_REQUEST
        return UploadResponse(
            success=False,
            error_type=UploadErrorType.SERVER_ERROR,
            message="Failed to read uploaded file",
            details=str(e)
        )

    if file.filename.endswith('.zip'):
        validation_result = validate_zip_file(file_bytes)
        if not validation_result.valid:
            response.status_code = status.HTTP_400_BAD_REQUEST
            return UploadResponse(
                success=False,
                error_type=validation_result.error_type,
                message=validation_result.error_message or "Validation failed",
                details=validation_result.details
            )

    temp_dir = None
    try:
        with tempfile.TemporaryDirectory(prefix="docat_upload_") as temp_dir:
            temp_path = Path(temp_dir)
            extraction_temp = temp_path / "extracted"
            
            if file.filename.endswith('.zip'):
                extraction_result = extract_archive_safely(file_bytes, extraction_temp)
                if not extraction_result.valid:
                    response.status_code = status.HTTP_400_BAD_REQUEST
                    return UploadResponse(
                        success=False,
                        error_type=extraction_result.error_type,
                        message=extraction_result.error_message or "Extraction failed",
                        details=extraction_result.details
                    )
                
                index_html_found = (extraction_temp / "index.html").exists()
                
                if not original_version_exists:
                    project_base_path.mkdir(parents=True, exist_ok=True)
                
                final_temp = temp_path / "final"
                shutil.copytree(extraction_temp, final_temp)
                
                if original_version_exists:
                    backup_path = temp_path / "backup"
                    try:
                        shutil.move(str(base_path), str(backup_path))
                    except Exception as e:
                        logger.error(f"Failed to backup existing version: {e}")
                        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
                        return UploadResponse(
                            success=False,
                            error_type=UploadErrorType.SERVER_ERROR,
                            message="Failed to update existing version",
                            details=str(e)
                        )
                    
                    try:
                        shutil.move(str(final_temp), str(base_path))
                    except Exception as e:
                        logger.error(f"Failed to move new version into place: {e}")
                        try:
                            shutil.move(str(backup_path), str(base_path))
                        except Exception as restore_error:
                            logger.error(f"CRITICAL: Failed to restore backup: {restore_error}")
                        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
                        return UploadResponse(
                            success=False,
                            error_type=UploadErrorType.SERVER_ERROR,
                            message="Failed to complete upload",
                            details=str(e)
                        )
                else:
                    try:
                        shutil.move(str(final_temp), str(base_path))
                    except Exception as e:
                        logger.error(f"Failed to move new version into place: {e}")
                        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
                        return UploadResponse(
                            success=False,
                            error_type=UploadErrorType.SERVER_ERROR,
                            message="Failed to complete upload",
                            details=str(e)
                        )
            else:
                if not original_version_exists:
                    project_base_path.mkdir(parents=True, exist_ok=True)
                
                if original_version_exists:
                    try:
                        remove_docs(project, version, DOCAT_UPLOAD_FOLDER)
                    except Exception as e:
                        logger.exception("Failed to remove existing version")
                        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
                        return UploadResponse(
                            success=False,
                            error_type=UploadErrorType.SERVER_ERROR,
                            message="Failed to update existing version",
                            details=str(e)
                        )
                
                base_path.mkdir(parents=True, exist_ok=True)
                target_file = base_path / str(file.filename)
                with target_file.open("wb") as buffer:
                    buffer.write(file_bytes)
                
                index_html_found = (base_path / "index.html").exists()

    except Exception as e:
        logger.exception("Failed to complete upload")
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return UploadResponse(
            success=False,
            error_type=UploadErrorType.SERVER_ERROR,
            message="Upload failed due to server error",
            details=str(e)
        )

    get_system_stats.cache_clear()
    get_dir_size.cache_clear()

    if not index_html_found:
        return UploadResponse(
            success=True,
            error_type=UploadErrorType.NO_INDEX_HTML,
            message="Documentation uploaded successfully, but no index.html found at root of archive."
        )

    return UploadResponse(
        success=True,
        message="Documentation uploaded successfully"
    )


@project_router.put("/api/{project}/{version}/tags/{new_tag}", response_model=ApiResponse, status_code=status.HTTP_201_CREATED)
def tag(
    project: str,
    version: str,
    new_tag: str,
    response: Response,
    docat_api_key: str | None = Header(None),
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    destination = DOCAT_UPLOAD_FOLDER / project / new_tag
    source = DOCAT_UPLOAD_FOLDER / project / version

    if not source.exists():
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=f"Version {version} not found")

    has_permission, error_msg = check_permission_for_write(
        current_user, project, db, docat_api_key
    )
    
    if not has_permission:
        if current_user is None and docat_api_key is None:
            response.status_code = status.HTTP_401_UNAUTHORIZED
        else:
            response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message=error_msg)

    if not create_symlink(version, destination):
        response.status_code = status.HTTP_409_CONFLICT
        return ApiResponse(message=f"Tag {new_tag} would overwrite an existing version!")

    return ApiResponse(message=f"Tag {new_tag} -> {version} successfully created")


@project_router.get(
    "/api/{project}/claim",
    response_model=ClaimResponse,
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_409_CONFLICT: {"model": ApiResponse}},
)
def claim(
    project: str,
    response: Response,
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    if current_user is None:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"message": "Authentication required to claim projects"}
        )
    
    if current_user.role not in [Role.ADMIN, Role.EDITOR]:
        response.status_code = status.HTTP_403_FORBIDDEN
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"message": "Insufficient permissions to claim projects"}
        )

    Project = Query()
    table = db.table("claims")
    result = table.search(Project.name == project)
    if result:
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"message": f"Project {project} is already claimed!"})

    token = secrets.token_hex(16)
    salt = os.urandom(32)
    token_hash = calculate_token(token, salt)
    table.insert({
        "name": project, 
        "token": token_hash, 
        "salt": salt.hex(),
        "claimed_by": current_user.username,
        "claimed_at": datetime.now().isoformat(),
    })

    return ClaimResponse(message=f"Project {project} successfully claimed", token=token)


@project_router.put("/api/{project}/rename/{new_project_name}", response_model=ApiResponse, status_code=status.HTTP_200_OK)
def rename(
    project: str,
    new_project_name: str,
    response: Response,
    docat_api_key: str = Header(None),
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    if is_forbidden_project_name(new_project_name):
        response.status_code = status.HTTP_400_BAD_REQUEST
        return ApiResponse(message=f'New project name "{new_project_name}" is forbidden, as it conflicts with pages in docat web.')

    project_base_path = DOCAT_UPLOAD_FOLDER / project
    new_project_base_path = DOCAT_UPLOAD_FOLDER / new_project_name

    if not project_base_path.exists():
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=f"Project {project} not found")

    if new_project_base_path.exists():
        response.status_code = status.HTTP_409_CONFLICT
        return ApiResponse(message=f"New project name {new_project_name} already in use")

    has_permission, error_msg = check_permission_for_write(
        current_user, project, db, docat_api_key
    )
    
    if not has_permission:
        if current_user is None and docat_api_key is None:
            response.status_code = status.HTTP_401_UNAUTHORIZED
        else:
            response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message=error_msg)

    Project = Query()
    claims_table = db.table("claims")
    claims_table.update({"name": new_project_name}, Project.name == project)

    os.rename(project_base_path, new_project_base_path)

    response.status_code = status.HTTP_200_OK
    return ApiResponse(message=f"Successfully renamed project {project} to {new_project_name}")


@project_router.delete("/api/{project}/{version}", response_model=ApiResponse, status_code=status.HTTP_200_OK)
def delete(
    project: str,
    version: str,
    response: Response,
    docat_api_key: str = Header(None),
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    has_permission, error_msg = check_permission_for_write(
        current_user, project, db, docat_api_key
    )
    
    if not has_permission:
        if current_user is None and docat_api_key is None:
            response.status_code = status.HTTP_401_UNAUTHORIZED
        else:
            response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message=error_msg)

    message = remove_docs(project, version, DOCAT_UPLOAD_FOLDER)
    if message:
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=message)

    get_system_stats.cache_clear()
    get_dir_size.cache_clear()

    return ApiResponse(message=f"Successfully deleted version '{version}'")


@project_router.get(
    "/api/{project}/{version}/files",
    response_model=FileListResponse,
    status_code=status.HTTP_200_OK,
    responses={status.HTTP_404_NOT_FOUND: {"model": ApiResponse}},
)
def get_version_files(project: str, version: str):
    project_base_path = DOCAT_UPLOAD_FOLDER / project
    version_path = project_base_path / version

    if not project_base_path.exists():
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"message": f"Project {project} not found"}
        )

    if not version_path.exists():
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"message": f"Version {version} not found"}
        )

    return get_file_list(version_path)


@router.get(
    "/api/{project}/compare/{version_old}/{version_new}",
    response_model=CompareResponse,
    status_code=status.HTTP_200_OK,
    responses={status.HTTP_404_NOT_FOUND: {"model": ApiResponse}},
)
def compare_two_versions(project: str, version_old: str, version_new: str):
    project_base_path = DOCAT_UPLOAD_FOLDER / project
    version_old_path = project_base_path / version_old
    version_new_path = project_base_path / version_new

    if not project_base_path.exists():
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"message": f"Project {project} not found"}
        )

    if not version_old_path.exists():
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"message": f"Version {version_old} not found"}
        )

    if not version_new_path.exists():
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"message": f"Version {version_new} not found"}
        )

    files_added, files_removed, files_modified, files_unchanged = compare_versions(
        version_old_path, version_new_path, version_old, version_new
    )

    return CompareResponse(
        version_old=version_old,
        version_new=version_new,
        files_added=files_added,
        files_removed=files_removed,
        files_modified=files_modified,
        files_unchanged=files_unchanged,
    )


@router.get(
    "/api/{project}/{version}/file/{file_path:path}",
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ApiResponse},
        status.HTTP_400_BAD_REQUEST: {"model": ApiResponse}
    },
)
def get_file_content(project: str, version: str, file_path: str):
    project_base_path = DOCAT_UPLOAD_FOLDER / project
    version_path = project_base_path / version

    if not project_base_path.exists():
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"message": f"Project {project} not found"}
        )

    if not version_path.exists():
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"message": f"Version {version} not found"}
        )

    full_file_path = sanitize_path(version_path, file_path)
    if full_file_path is None:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"message": "Invalid file path"}
        )

    if not full_file_path.exists():
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"message": f"File {file_path} not found"}
        )

    if is_binary_file(full_file_path):
        stat = full_file_path.stat()
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "type": "binary",
                "path": file_path,
                "size": stat.st_size,
                "last_modified": stat.st_mtime,
            },
        )
    else:
        lines = read_text_file(full_file_path)
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "type": "text",
                "path": file_path,
                "content": lines,
            },
        )


@router.post("/api/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    user_data: UserCreate,
    response: Response,
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    """Register a new user. Only admins can create users with non-visitor roles."""
    UserQuery = Query()
    users_table = db.table("users")
    
    existing_user = users_table.search(UserQuery.username == user_data.username)
    if existing_user:
        response.status_code = status.HTTP_409_CONFLICT
        return UserResponse(message=f"Username '{user_data.username}' already exists")
    
    if user_data.role != Role.VISITOR:
        if current_user is None or current_user.role != Role.ADMIN:
            response.status_code = status.HTTP_403_FORBIDDEN
            return UserResponse(message="Only admins can create users with elevated roles")
    
    password = user_data.password
    salt = os.urandom(32)
    password_hash = calculate_token(password, salt)
    
    users_table.insert({
        "username": user_data.username,
        "password": password_hash,
        "salt": salt.hex(),
        "role": user_data.role.value,
        "created_at": datetime.now().isoformat(),
    })
    
    return UserResponse(
        message=f"User '{user_data.username}' created successfully",
        user=User(
            username=user_data.username,
            role=user_data.role,
            created_at=datetime.now(),
        ),
    )


@router.post("/api/auth/login", response_model=UserResponse, status_code=status.HTTP_200_OK)
def login(
    login_data: UserLogin,
    response: Response,
    db: TinyDB = Depends(get_db),
):
    """Login with username and password, returns a Bearer token."""
    UserQuery = Query()
    users_table = db.table("users")
    
    user_record = users_table.search(UserQuery.username == login_data.username)
    if not user_record:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return UserResponse(message="Invalid username or password")
    
    user_data = user_record[0]
    password_hash = calculate_token(login_data.password, bytes.fromhex(user_data["salt"]))
    
    if user_data["password"] != password_hash:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return UserResponse(message="Invalid username or password")
    
    token = secrets.token_hex(32)
    expires_at = datetime.now() + timedelta(days=7)
    
    tokens_table = db.table("user_tokens")
    tokens_table.insert({
        "username": login_data.username,
        "token": token,
        "created_at": datetime.now().isoformat(),
        "expires_at": expires_at.isoformat(),
    })
    
    return UserResponse(
        message="Login successful",
        user=User(
            username=user_data["username"],
            role=Role(user_data["role"]),
            created_at=datetime.fromisoformat(user_data["created_at"]) if user_data.get("created_at") else None,
        ),
        token=token,
    )


@router.get("/api/auth/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_current_user_info(
    response: Response,
    current_user: User | None = Depends(get_current_user),
):
    """Get the current authenticated user's information."""
    if current_user is None:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return UserResponse(message="Not authenticated")
    
    return UserResponse(
        message="Success",
        user=current_user,
    )


@router.get("/api/users", response_model=list[User], status_code=status.HTTP_200_OK)
def get_all_users(
    response: Response,
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    """Get all users (admin only)."""
    if current_user is None:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return []
    
    if current_user.role != Role.ADMIN:
        response.status_code = status.HTTP_403_FORBIDDEN
        return []
    
    users_table = db.table("users")
    users = []
    for user_data in users_table.all():
        users.append(User(
            username=user_data["username"],
            role=Role(user_data["role"]),
            created_at=datetime.fromisoformat(user_data["created_at"]) if user_data.get("created_at") else None,
        ))
    return users


@router.post("/api/shares", response_model=ShareResponse, status_code=status.HTTP_201_CREATED)
def create_share(
    share_data: ShareCreate,
    response: Response,
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    """Create a share link for a project/version (admin and editor only)."""
    if current_user is None:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return ShareResponse(message="Authentication required")
    
    if current_user.role not in [Role.ADMIN, Role.EDITOR]:
        response.status_code = status.HTTP_403_FORBIDDEN
        return ShareResponse(message="Insufficient permissions to create share links")
    
    project_base_path = DOCAT_UPLOAD_FOLDER / share_data.project
    if not project_base_path.exists():
        response.status_code = status.HTTP_404_NOT_FOUND
        return ShareResponse(message=f"Project '{share_data.project}' not found")
    
    if share_data.version:
        version_path = project_base_path / share_data.version
        if not version_path.exists():
            response.status_code = status.HTTP_404_NOT_FOUND
            return ShareResponse(message=f"Version '{share_data.version}' not found")
    
    token = secrets.token_urlsafe(16)
    expires_at = None
    if share_data.expires_days:
        expires_at = datetime.now() + timedelta(days=share_data.expires_days)
    
    ShareQuery = Query()
    shares_table = db.table("shares")
    shares_table.insert({
        "project": share_data.project,
        "version": share_data.version,
        "token": token,
        "created_by": current_user.username,
        "created_at": datetime.now().isoformat(),
        "expires_at": expires_at.isoformat() if expires_at else None,
        "is_active": True,
    })
    
    share_url = f"/api/shares/{token}"
    
    return ShareResponse(
        message="Share link created successfully",
        share_url=share_url,
        token=token,
    )


@router.get("/api/shares/{token}", response_model=Share | ApiResponse, status_code=status.HTTP_200_OK)
def get_share(
    token: str,
    response: Response,
    db: TinyDB = Depends(get_db),
):
    """Get share information by token (public access)."""
    ShareQuery = Query()
    shares_table = db.table("shares")
    share_records = shares_table.search(ShareQuery.token == token)
    
    if not share_records:
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message="Share link not found")
    
    share_data = share_records[0]
    
    if not share_data.get("is_active", True):
        response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message="Share link is no longer active")
    
    expires_at = datetime.fromisoformat(share_data["expires_at"]) if share_data.get("expires_at") else None
    if expires_at and expires_at < datetime.now():
        response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message="Share link has expired")
    
    return Share(
        project=share_data["project"],
        version=share_data.get("version"),
        token=share_data["token"],
        created_by=share_data["created_by"],
        created_at=datetime.fromisoformat(share_data["created_at"]),
        expires_at=expires_at,
        is_active=share_data.get("is_active", True),
    )


@router.delete("/api/shares/{token}", response_model=ApiResponse, status_code=status.HTTP_200_OK)
def revoke_share(
    token: str,
    response: Response,
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    """Revoke a share link (admin or creator only)."""
    if current_user is None:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return ApiResponse(message="Authentication required")
    
    ShareQuery = Query()
    shares_table = db.table("shares")
    share_records = shares_table.search(ShareQuery.token == token)
    
    if not share_records:
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message="Share link not found")
    
    share_data = share_records[0]
    
    if current_user.role != Role.ADMIN and share_data["created_by"] != current_user.username:
        response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message="Only admin or the creator can revoke this share link")
    
    shares_table.update({"is_active": False}, ShareQuery.token == token)
    
    return ApiResponse(message="Share link revoked successfully")


@router.get("/api/shares", response_model=list[Share], status_code=status.HTTP_200_OK)
def get_all_shares(
    response: Response,
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    """Get all share links (admin only)."""
    if current_user is None:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return []
    
    if current_user.role != Role.ADMIN:
        response.status_code = status.HTTP_403_FORBIDDEN
        return []
    
    shares_table = db.table("shares")
    shares = []
    for share_data in shares_table.all():
        shares.append(Share(
            project=share_data["project"],
            version=share_data.get("version"),
            token=share_data["token"],
            created_by=share_data["created_by"],
            created_at=datetime.fromisoformat(share_data["created_at"]),
            expires_at=datetime.fromisoformat(share_data["expires_at"]) if share_data.get("expires_at") else None,
            is_active=share_data.get("is_active", True),
        ))
    return shares


@router.post("/api/permissions", response_model=ApiResponse, status_code=status.HTTP_201_CREATED)
def grant_permission(
    permission_data: PermissionCreate,
    response: Response,
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    """Grant project permission to a user (admin only)."""
    if current_user is None:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return ApiResponse(message="Authentication required")
    
    if current_user.role != Role.ADMIN:
        response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message="Only admins can grant permissions")
    
    UserQuery = Query()
    users_table = db.table("users")
    user_record = users_table.search(UserQuery.username == permission_data.username)
    
    if not user_record:
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=f"User '{permission_data.username}' not found")
    
    project_base_path = DOCAT_UPLOAD_FOLDER / permission_data.project
    if not project_base_path.exists():
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=f"Project '{permission_data.project}' not found")
    
    PermissionQuery = Query()
    permissions_table = db.table("permissions")
    existing = permissions_table.search(
        (PermissionQuery.project == permission_data.project) & 
        (PermissionQuery.user == permission_data.username)
    )
    
    if existing:
        permissions_table.update(
            {"role": permission_data.role.value},
            (PermissionQuery.project == permission_data.project) & 
            (PermissionQuery.user == permission_data.username)
        )
        return ApiResponse(message=f"Permission updated for user '{permission_data.username}' on project '{permission_data.project}'")
    
    permissions_table.insert({
        "project": permission_data.project,
        "user": permission_data.username,
        "role": permission_data.role.value,
        "granted_by": current_user.username,
        "granted_at": datetime.now().isoformat(),
    })
    
    return ApiResponse(message=f"Permission granted to user '{permission_data.username}' on project '{permission_data.project}'")


@router.delete("/api/permissions/{project}/{username}", response_model=ApiResponse, status_code=status.HTTP_200_OK)
def revoke_permission(
    project: str,
    username: str,
    response: Response,
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    """Revoke project permission from a user (admin only)."""
    if current_user is None:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return ApiResponse(message="Authentication required")
    
    if current_user.role != Role.ADMIN:
        response.status_code = status.HTTP_403_FORBIDDEN
        return ApiResponse(message="Only admins can revoke permissions")
    
    PermissionQuery = Query()
    permissions_table = db.table("permissions")
    removed = permissions_table.remove(
        (PermissionQuery.project == project) & 
        (PermissionQuery.user == username)
    )
    
    if not removed:
        response.status_code = status.HTTP_404_NOT_FOUND
        return ApiResponse(message=f"No permission found for user '{username}' on project '{project}'")
    
    return ApiResponse(message=f"Permission revoked from user '{username}' on project '{project}'")


@router.get("/api/permissions/{project}", response_model=list[dict], status_code=status.HTTP_200_OK)
def get_project_permissions(
    project: str,
    response: Response,
    db: TinyDB = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    """Get all permissions for a project (admin or project editor only)."""
    if current_user is None:
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return []
    
    if current_user.role == Role.ADMIN:
        pass
    elif current_user.role == Role.EDITOR:
        has_permission, _ = check_permission_for_write(current_user, project, db)
        if not has_permission:
            response.status_code = status.HTTP_403_FORBIDDEN
            return []
    else:
        response.status_code = status.HTTP_403_FORBIDDEN
        return []
    
    PermissionQuery = Query()
    permissions_table = db.table("permissions")
    project_permissions = permissions_table.search(PermissionQuery.project == project)
    
    return [
        {
            "user": p["user"],
            "role": p["role"],
            "granted_by": p.get("granted_by"),
            "granted_at": p.get("granted_at"),
        }
        for p in project_permissions
    ]


if os.environ.get("DOCAT_SERVE_FILES"):
    DOCAT_UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    app.mount("/doc", StaticFiles(directory=DOCAT_UPLOAD_FOLDER, html=True), name="docs")

app.include_router(router)
app.include_router(project_router)
