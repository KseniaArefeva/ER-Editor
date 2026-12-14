import os
import httpx
import pytest
from uuid import uuid4

BASE_URL = os.getenv(
    "API_URL", "http://127.0.0.1:8000"
)


def test_health():
    response = httpx.get(f"{BASE_URL}/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_get_projects():
    response = httpx.get(f"{BASE_URL}/projects")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


@pytest.fixture
def project_id():
    response = httpx.post(
        f"{BASE_URL}/projects",
        json={
            "name": f"Test-{uuid4()}",
            "description": "Integration test"
        }
    )
    assert response.status_code == 201
    pid = response.json()["id"]
    try:
        yield pid
    finally:
        httpx.delete(f"{BASE_URL}/projects/{pid}")


def test_create_project(project_id):
    response = httpx.get(
        f"{BASE_URL}/projects/{project_id}"
    )
    assert response.status_code == 200
    assert response.json()["id"] == project_id


def test_update_project(project_id):
    response = httpx.put(
        f"{BASE_URL}/projects/{project_id}",
        json={
            "name": "Updated project",
            "description": "Integration test"
        }
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Updated project"


def test_delete_project(project_id):
    response = httpx.delete(
        f"{BASE_URL}/projects/{project_id}"
    )
    assert response.status_code == 200
    response = httpx.get(
        f"{BASE_URL}/projects/{project_id}"
    )
    assert response.status_code == 404
