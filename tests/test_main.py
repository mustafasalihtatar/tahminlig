from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_home_page_for_visitors():
    response = client.get("/")
    assert response.status_code == 200
    assert "tahminlig" in response.text
    assert 'href="/login"' in response.text
    assert 'href="/register"' in response.text


def test_head_requests_match_get_without_body():
    # UptimeRobot HEAD isteği atar; GET ile aynı durum/başlıklar, gövde yok.
    for path in ("/", "/health"):
        get = client.get(path)
        head = client.head(path)
        assert head.status_code == 200
        assert head.headers["content-type"] == get.headers["content-type"]
        assert head.headers["content-length"] == get.headers["content-length"]
        assert head.content == b""


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
