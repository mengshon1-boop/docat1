"""Tests for Role-Based Access Control (RBAC) functionality."""
import io
import zipfile
from datetime import datetime, timedelta
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from tinydb import Query, TinyDB

import docat.app as docat
from docat.models import Role
from docat.app import init_admin_user


@pytest.fixture
def client_with_users():
    """Create a test client with admin, editor, and visitor users."""
    docat.db = TinyDB(docat.DOCAT_DB_PATH)
    init_admin_user(docat.db)
    
    UserQuery = Query()
    users_table = docat.db.table("users")
    
    from docat.utils import calculate_token
    import os
    
    salt_editor = os.urandom(32)
    password_hash_editor = calculate_token("editor123", salt_editor)
    users_table.insert({
        "username": "editor",
        "password": password_hash_editor,
        "salt": salt_editor.hex(),
        "role": Role.EDITOR.value,
        "created_at": datetime.now().isoformat(),
    })
    
    salt_visitor = os.urandom(32)
    password_hash_visitor = calculate_token("visitor123", salt_visitor)
    users_table.insert({
        "username": "visitor",
        "password": password_hash_visitor,
        "salt": salt_visitor.hex(),
        "role": Role.VISITOR.value,
        "created_at": datetime.now().isoformat(),
    })
    
    client = TestClient(docat.app)
    
    admin_response = client.post("/api/auth/login", json={
        "username": "admin",
        "password": "admin"
    })
    admin_token = admin_response.json().get("token")
    
    editor_response = client.post("/api/auth/login", json={
        "username": "editor",
        "password": "editor123"
    })
    editor_token = editor_response.json().get("token")
    
    visitor_response = client.post("/api/auth/login", json={
        "username": "visitor",
        "password": "visitor123"
    })
    visitor_token = visitor_response.json().get("token")
    
    yield client, admin_token, editor_token, visitor_token
    
    if hasattr(docat, 'db'):
        del docat.db


def create_test_zip() -> BytesIO:
    """Create a test zip file with an index.html."""
    zip_buffer = BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as zf:
        zf.writestr("index.html", "<html><body>Test</body></html>")
    zip_buffer.seek(0)
    return zip_buffer


class TestUploadPermissions:
    """Tests for upload permissions with RBAC."""

    def test_anonymous_cannot_create_new_project(self, client_with_users):
        """Test that anonymous users cannot create new projects."""
        client, _, _, _ = client_with_users
        zip_file = create_test_zip()
        
        response = client.post(
            "/api/anonymous-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")}
        )
        
        assert response.status_code == 401
        assert "Authentication" in response.json()["message"]

    def test_visitor_cannot_create_new_project(self, client_with_users):
        """Test that visitors cannot create new projects."""
        client, _, _, visitor_token = client_with_users
        zip_file = create_test_zip()
        
        response = client.post(
            "/api/visitor-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {visitor_token}"}
        )
        
        assert response.status_code == 403

    def test_admin_can_create_new_project(self, client_with_users):
        """Test that admins can create new projects."""
        client, admin_token, _, _ = client_with_users
        zip_file = create_test_zip()
        
        response = client.post(
            "/api/admin-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        assert response.status_code == 201

    def test_editor_can_create_new_project(self, client_with_users):
        """Test that editors can create new projects."""
        client, _, editor_token, _ = client_with_users
        zip_file = create_test_zip()
        
        response = client.post(
            "/api/editor-new-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {editor_token}"}
        )
        
        assert response.status_code == 201

    def test_editor_cannot_modify_others_project_without_permission(self, client_with_users):
        """Test that editors cannot modify projects they don't have permission for."""
        client, admin_token, editor_token, _ = client_with_users
        
        zip_file = create_test_zip()
        admin_upload = client.post(
            "/api/admin-owned-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert admin_upload.status_code == 201
        
        zip_file2 = create_test_zip()
        editor_response = client.post(
            "/api/admin-owned-project/2.0.0",
            files={"file": ("test.zip", zip_file2, "application/zip")},
            headers={"Authorization": f"Bearer {editor_token}"}
        )
        
        assert editor_response.status_code == 403


class TestDeletePermissions:
    """Tests for delete permissions with RBAC."""

    def test_anonymous_cannot_delete_version(self, client_with_users):
        """Test that anonymous users cannot delete versions."""
        client, admin_token, _, _ = client_with_users
        
        zip_file = create_test_zip()
        client.post(
            "/api/delete-test-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        response = client.delete("/api/delete-test-project/1.0.0")
        
        assert response.status_code == 401

    def test_admin_can_delete_version(self, client_with_users):
        """Test that admins can delete versions."""
        client, admin_token, _, _ = client_with_users
        
        zip_file = create_test_zip()
        client.post(
            "/api/admin-delete-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        response = client.delete(
            "/api/admin-delete-project/1.0.0",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        assert response.status_code == 200


class TestTagPermissions:
    """Tests for tag creation permissions with RBAC."""

    def test_anonymous_cannot_create_tag(self, client_with_users):
        """Test that anonymous users cannot create tags."""
        client, admin_token, _, _ = client_with_users
        
        zip_file = create_test_zip()
        client.post(
            "/api/tag-test-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        response = client.put("/api/tag-test-project/1.0.0/tags/latest")
        
        assert response.status_code == 401

    def test_admin_can_create_tag(self, client_with_users):
        """Test that admins can create tags."""
        client, admin_token, _, _ = client_with_users
        
        zip_file = create_test_zip()
        client.post(
            "/api/admin-tag-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        response = client.put(
            "/api/admin-tag-project/1.0.0/tags/latest",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        assert response.status_code == 201


class TestHideShowPermissions:
    """Tests for hide/show permissions with RBAC."""

    def test_anonymous_cannot_hide_version(self, client_with_users):
        """Test that anonymous users cannot hide versions."""
        client, admin_token, _, _ = client_with_users
        
        zip_file = create_test_zip()
        client.post(
            "/api/hide-test-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        response = client.post("/api/hide-test-project/1.0.0/hide")
        
        assert response.status_code == 401

    def test_admin_can_hide_and_show_version(self, client_with_users):
        """Test that admins can hide and show versions."""
        client, admin_token, _, _ = client_with_users
        
        zip_file = create_test_zip()
        client.post(
            "/api/admin-hide-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        hide_response = client.post(
            "/api/admin-hide-project/1.0.0/hide",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert hide_response.status_code == 200
        
        show_response = client.post(
            "/api/admin-hide-project/1.0.0/show",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert show_response.status_code == 200


class TestRenamePermissions:
    """Tests for rename permissions with RBAC."""

    def test_anonymous_cannot_rename_project(self, client_with_users):
        """Test that anonymous users cannot rename projects."""
        client, admin_token, _, _ = client_with_users
        
        zip_file = create_test_zip()
        client.post(
            "/api/rename-test-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        response = client.put("/api/rename-test-project/rename/new-name")
        
        assert response.status_code == 401


class TestClaimPermissions:
    """Tests for claim permissions with RBAC."""

    def test_anonymous_cannot_claim_project(self, client_with_users):
        """Test that anonymous users cannot claim projects."""
        client, _, _, _ = client_with_users
        
        response = client.get("/api/unclaimed-project/claim")
        
        assert response.status_code == 401

    def test_visitor_cannot_claim_project(self, client_with_users):
        """Test that visitors cannot claim projects."""
        client, _, _, visitor_token = client_with_users
        
        response = client.get(
            "/api/visitor-claim-project/claim",
            headers={"Authorization": f"Bearer {visitor_token}"}
        )
        
        assert response.status_code == 403

    def test_editor_can_claim_project(self, client_with_users):
        """Test that editors can claim projects."""
        client, _, editor_token, _ = client_with_users
        
        response = client.get(
            "/api/editor-claim-project/claim",
            headers={"Authorization": f"Bearer {editor_token}"}
        )
        
        assert response.status_code == 201
        assert "token" in response.json()


class TestLegacyTokenCompatibility:
    """Tests for legacy Docat-Api-Key compatibility."""

    def test_legacy_token_works_for_upload(self, client_with_users):
        """Test that legacy Docat-Api-Key still works for modifying projects."""
        client, admin_token, _, _ = client_with_users
        
        claim_response = client.get(
            "/api/legacy-test-project/claim",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert claim_response.status_code == 201
        legacy_token = claim_response.json()["token"]
        
        zip_file = create_test_zip()
        upload_response = client.post(
            "/api/legacy-test-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert upload_response.status_code == 201
        
        zip_file2 = create_test_zip()
        update_response = client.post(
            "/api/legacy-test-project/1.0.0",
            files={"file": ("test.zip", zip_file2, "application/zip")},
            headers={"Docat-Api-Key": legacy_token}
        )
        
        assert update_response.status_code == 201

    def test_bearer_token_takes_priority_over_legacy(self, client_with_users):
        """Test that Bearer token takes priority over Docat-Api-Key when both are provided."""
        client, admin_token, editor_token, _ = client_with_users
        
        claim_response = client.get(
            "/api/priority-test-project/claim",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert claim_response.status_code == 201
        legacy_token = claim_response.json()["token"]
        
        zip_file = create_test_zip()
        upload_response = client.post(
            "/api/priority-test-project/1.0.0",
            files={"file": ("test.zip", zip_file, "application/zip")},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert upload_response.status_code == 201
        
        zip_file2 = create_test_zip()
        response = client.post(
            "/api/priority-test-project/2.0.0",
            files={"file": ("test.zip", zip_file2, "application/zip")},
            headers={
                "Authorization": f"Bearer {editor_token}",
                "Docat-Api-Key": legacy_token
            }
        )
        
        assert response.status_code == 403


class TestViewPermissions:
    """Tests for view permissions (should be accessible to everyone)."""

    def test_anonymous_can_view_projects(self, client_with_users):
        """Test that anonymous users can view projects list."""
        client, _, _, _ = client_with_users
        
        response = client.get("/api/projects")
        
        assert response.status_code == 200

    def test_anonymous_can_view_stats(self, client_with_users):
        """Test that anonymous users can view stats."""
        client, _, _, _ = client_with_users
        
        response = client.get("/api/stats")
        
        assert response.status_code == 200


class TestUserManagementPermissions:
    """Tests for user management permissions."""

    def test_anonymous_cannot_get_users(self, client_with_users):
        """Test that anonymous users cannot get users list."""
        client, _, _, _ = client_with_users
        
        response = client.get("/api/users")
        
        assert response.status_code == 401

    def test_visitor_cannot_get_users(self, client_with_users):
        """Test that visitors cannot get users list."""
        client, _, _, visitor_token = client_with_users
        
        response = client.get(
            "/api/users",
            headers={"Authorization": f"Bearer {visitor_token}"}
        )
        
        assert response.status_code == 403

    def test_admin_can_get_users(self, client_with_users):
        """Test that admins can get users list."""
        client, admin_token, _, _ = client_with_users
        
        response = client.get(
            "/api/users",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        
        assert response.status_code == 200
        assert len(response.json()) >= 3
