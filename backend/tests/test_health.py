from fastapi.testclient import TestClient

from backend.app.main import app

client = TestClient(app)


def test_healthz_v1():
    r = client.get("/v1/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "mock_mode": True}


def test_healthz_alias():
    assert client.get("/healthz").status_code == 200


def test_unknown_route_uses_contract_error_format():
    r = client.get("/v1/does-not-exist")
    assert r.status_code == 404
    body = r.json()
    assert body["error"]["code"] == "not_found"
    assert "message" in body["error"] and "details" in body["error"]