"""Tests for authentication, authorization and sharing features."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from tinydb import TinyDB

import docat.app as docat
from docat.models import Role
from docat.utils import create_symlink


@pytest.fixture
def client_with_admin():
    """Create a test client with a default admin user."""
    docat.db = TinyDB(docat.DOCAT_DB_PATH)
    
    # Create admin user
    from docat.app import init_admin_user
    init_admin_user(docat.db)
    
    # Login as admin
    client = TestClient(docat.app)
    response = client.post("/api/auth/login", json={
        "username": "admin",
        "password": "admin"
    })
    token = response.json().get("token")
    
    yield client, token
    
    if hasattr(docat, 'db'):
        del docat.db


class TestUserRegistration:
    """Tests for user registration."""

    def test_register_visitor_user(self, client: TestClient):
        """Test that anyone can register a visitor user."""
        response = client.post("/api/auth/register", json={
            "username": "testuser",
            "password": "testpass",
            "role": "visitor"
        })
        
        assert response.status_code == 201
        data = response.json()
        assert "successfully" in data["message"].lower()

    def test_register_duplicate_username(self, client: TestClient):
        """Test that duplicate usernames are rejected."""
        client.post("/api/auth/register", json={
            "username": "testuser",
            "password": "testpass",
            "role": "visitor"
        })
        
        response = client.post("/api/auth/register", json={
            "username": "testuser",
            "password": "anotherpass",
            "role": "visitor"
        })
        
        assert response.status_code == 409

    def test_register_editor_without_admin(self, client: TestClient):
        """Test that non-admin users cannot create editor users."""
        response = client.post("/api/auth/register", json={
            "username": "editoruser",
            "password": "testpass",
            "role": "editor"
        })
        
        assert response.status_code == 403

    def test_register_admin_without_admin(self, client: TestClient):
        """Test that non-admin users cannot create admin users."""
        response = client.post("/api/auth/register", json={
            "username": "newadmin",
            "password": "testpass",
            "role": "admin"
        })
        
        assert response.status_code == 403


class TestUserLogin:
    """Tests for user login."""

    def test_login_with_valid_credentials(self, client_with_admin):
        """Test successful login with valid credentials."""
        client, token = client_with_admin
        
        assert token is not None

    def test_login_with_invalid_password(self, client: TestClient, client_with_admin):
        """Test login with invalid password."""
        client, _ = client_with_admin
        
        response = client.post("/api/auth/login", json={
            "username": "admin",
            "password": "wrongpassword"
        })
        
        assert response.status_code == 401

    def test_login_with_nonexistent_user(self, client: TestClient):
        """Test login with nonexistent user."""
        response = client.post("/api/auth/login", json={
            "username": "nonexistent",
            "password": "testpass"
        })
        
        assert response.status_code == 401

    def test_get_current_user(self, client_with_admin):
        """Test getting current user info."""
        client, token = client_with_admin
        
        response = client.get("/api/auth/me", headers={
            "Authorization": f"Bearer {token}"
        })
        
        assert response.status_code == 200
        data = response.json()
        assert data["user"]["username"] == "admin"
        assert data["user"]["role"] == "admin"

    def test_get_current_user_without_token(self, client: TestClient):
        """Test getting current user without token."""
        response = client.get("/api/auth/me")
        
        assert response.status_code == 401


class TestRoleBasedAccess:
    """Tests for role-based access control."""

    def test_admin_can_get_all_users(self, client_with_admin):
        """Test that admin can get all users."""
        client, token = client_with_admin
        
        response = client.get("/api/users", headers={
            "Authorization": f"Bearer {token}"
        })
        
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    def test_visitor_cannot_get_all_users(self, client: TestClient):
        """Test that visitor cannot get all users."""
        client.post("/api/auth/register", json={
            "username": "visitor",
            "password": "testpass",
            "role": "visitor"
        })
        
        login_response = client.post("/api/auth/login", json={
            "username": "visitor",
            "password": "testpass"
        })
        token = login_response.json().get("token")
        
        response = client.get("/api/users", headers={
            "Authorization": f"Bearer {token}"
        })
        
        assert response.status_code == 403


class TestSharing:
    """Tests for document sharing functionality."""

    def test_create_share_link(self, client_with_admin, temp_project_version):
        """Test creating a share link."""
        client, token = client_with_admin
        
        # Create a test project
        temp_project_version("test-project", "1.0.0")
        
        response = client.post("/api/shares", headers={
            "Authorization": f"Bearer {token}"
        }, json={
            "project": "test-project",
            "version": "1.0.0"
        })
        
        assert response.status_code == 201
        data = response.json()
        assert "share_url" in data
        assert "token" in data

    def test_get_share_info(self, client_with_admin, temp_project_version):
        """Test getting share information."""
        client, token = client_with_admin
        
        # Create a test project
        temp_project_version("test-project", "1.0.0")
        
        # Create a share link
        create_response = client.post("/api/shares", headers={
            "Authorization": f"Bearer {token}"
        }, json={
            "project": "test-project",
            "version": "1.0.0"
        })
        share_token = create_response.json().get("token")
        
        # Get share info (public access)
        response = client.get(f"/api/shares/{share_token}")
        
        assert response.status_code == 200
        data = response.json()
        assert data["project"] == "test-project"
        assert data["version"] == "1.0.0"

    def test_revoke_share_link(self, client_with_admin, temp_project_version):
        """Test revoking a share link."""
        client, token = client_with_admin
        
        # Create a test project
        temp_project_version("test-project", "1.0.0")
        
        # Create a share link
        create_response = client.post("/api/shares", headers={
            "Authorization": f"Bearer {token}"
        }, json={
            "project": "test-project",
            "version": "1.0.0"
        })
        share_token = create_response.json().get("token")
        
        # Revoke the share link
        revoke_response = client.delete(f"/api/shares/{share_token}", headers={
            "Authorization": f"Bearer {token}"
        })
        
        assert revoke_response.status_code == 200
        
        # Try to access revoked share
        get_response = client.get(f"/api/shares/{share_token}")
        assert get_response.status_code == 403

    def test_create_share_without_auth(self, client: TestClient, temp_project_version):
        """Test that unauthorized users cannot create share links."""
        # Create a test project
        temp_project_version("test-project", "1.0.0")
        
        response = client.post("/api/shares", json={
            "project": "test-project",
            "version": "1.0.0"
        })
        
        assert response.status_code == 401


class TestPermissions:
    """Tests for project permissions."""

    def test_grant_permission(self, client_with_admin, temp_project_version):
        """Test granting project permission."""
        client, token = client_with_admin
        
        # Create a test project
        temp_project_version("test-project", "1.0.0")
        
        # Create a user
        client.post("/api/auth/register", json={
            "username": "testuser",
            "password": "testpass",
            "role": "visitor"
        })
        
        # Grant permission
        response = client.post("/api/permissions", headers={
            "Authorization": f"Bearer {token}"
        }, json={
            "project": "test-project",
            "username": "testuser",
            "role": "editor"
        })
        
        assert response.status_code == 201

    def test_get_project_permissions(self, client_with_admin, temp_project_version):
        """Test getting project permissions."""
        client, token = client_with_admin
        
        # Create a test project
        temp_project_version("test-project", "1.0.0")
        
        # Create a user
        client.post("/api/auth/register", json={
            "username": "testuser",
            "password": "testpass",
            "role": "visitor"
        })
        
        # Grant permission
        client.post("/api/permissions", headers={
            "Authorization": f"Bearer {token}"
        }, json={
            "project": "test-project",
            "username": "testuser",
            "role": "editor"
        })
        
        # Get permissions
        response = client.get("/api/permissions/test-project", headers={
            "Authorization": f"Bearer {token}"
        })
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["user"] == "testuser"
        assert data[0]["role"] == "editor"

    def test_revoke_permission(self, client_with_admin, temp_project_version):
        """Test revoking project permission."""
        client, token = client_with_admin
        
        # Create a test project
        temp_project_version("test-project", "1.0.0")
        
        # Create a user
        client.post("/api/auth/register", json={
            "username": "testuser",
            "password": "testpass",
            "role": "visitor"
        })
        
        # Grant permission
        client.post("/api/permissions", headers={
            "Authorization": f"Bearer {token}"
        }, json={
            "project": "test-project",
            "username": "testuser",
            "role": "editor"
        })
        
        # Revoke permission
        revoke_response = client.delete("/api/permissions/test-project/testuser", headers={
            "Authorization": f"Bearer {token}"
        })
        
        assert revoke_response.status_code == 200
        
        # Verify permission is revoked
        get_response = client.get("/api/permissions/test-project", headers={
            "Authorization": f"Bearer {token}"
        })
        assert len(get_response.json()) == 0
