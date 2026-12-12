from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_home_page_for_visitors():
    response = client.get("/")
    assert response.status_code == 200
    assert "tahminlig" in response.text
    assert 'href="/login"' in response.text
    assert 'href="/register"' in response.text


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
