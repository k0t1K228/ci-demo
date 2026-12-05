from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_version(monkeypatch):
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    response = client.get("/version")
    assert response.status_code == 200
    assert response.json() == {"version": "1.2.3"}


def test_hello():
    response = client.get("/hello")
    assert response.status_code == 200
    assert response.json() == {"message": "hello from ci-demo"}


def test_metrics():
    client.get("/health")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "http_requests_total" in response.text
    assert "app_info" in response.text


def test_hello_greeting(monkeypatch):
    monkeypatch.setenv("GREETING", "hi from config")
    response = client.get("/hello")
    assert response.status_code == 200
    assert response.json() == {"message": "hi from config"}
