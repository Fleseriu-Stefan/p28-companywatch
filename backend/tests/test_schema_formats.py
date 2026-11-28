from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.main import create_app


def test_schema_review_routes_are_documented():
    with TestClient(create_app(MagicMock())) as client:
        paths = client.get("/openapi.json").json()["paths"]
    assert "get" in paths["/api/v1/curator/schema-reviews"]
    assert "get" in paths["/api/v1/curator/versions/{version_id}/schema"]
    assert "put" in paths["/api/v1/curator/schema-reviews/{version_id}/mapping"]
    assert "post" in paths["/api/v1/curator/schema-reviews/{version_id}/approve"]
