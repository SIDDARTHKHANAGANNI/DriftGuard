from fastapi.testclient import TestClient


def test_register_login_me():
    from tests.conftest import client

    # register
    r = client.post(\"/api/auth/register\", json={\"email\": \"u1@example.com\", \"password\": \"password123\", \"workspace_name\": \"W1\"})
    assert r.status_code == 200, r.text
    token = r.json()[\"access_token\"]

    # login
    r2 = client.post(\"/api/auth/login\", json={\"email\": \"u1@example.com\", \"password\": \"password123\"})
    assert r2.status_code == 200
    assert \"access_token\" in r2.json()

    # me
    r3 = client.get(\"/api/auth/me\", headers={\"Authorization\": f\"Bearer {token}\"})
    assert r3.status_code == 200
    assert r3.json()[\"email\"] == \"u1@example.com\"


def test_login_invalid():
    from tests.conftest import client
    r = client.post(\"/api/auth/login\", json={\"email\": \"nope@example.com\", \"password\": \"badpass\"})
    assert r.status_code == 401
