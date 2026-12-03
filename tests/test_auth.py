import hashlib
import json
import socket
import threading

import httpx
import uvicorn

from backend.config import Settings
from backend.main import create_app


def test_registration_creates_student_and_hashed_session(client, database):
    response = client.post("/auth/register", json={
        "name": "  Ada Lovelace ", "email": "ADA@example.test", "password": "correct horse",
    })

    assert response.status_code == 201
    payload = response.json()
    assert payload["user"] == {"id": 1, "name": "Ada Lovelace", "email": "ada@example.test", "role": "student"}
    assert payload["access_token"]
    with database.connect() as conn:
        user = conn.execute("SELECT * FROM users").fetchone()
        session = conn.execute("SELECT * FROM sessions").fetchone()
        audit = conn.execute("SELECT action FROM audit").fetchone()

    assert user["password"].startswith("scrypt$")
    assert user["password"] != "correct horse"
    assert session["token_hash"] == hashlib.sha256(payload["access_token"].encode()).hexdigest()
    assert session["token_hash"] != payload["access_token"]
    assert session["expires"] == payload["expires_at"]
    assert audit["action"] == "register"


def test_registration_rejects_duplicate_email_case_insensitively(client, database):
    body = {"name": "Student", "email": "student@example.test", "password": "password123"}
    assert client.post("/auth/register", json=body).status_code == 201
    body["email"] = "STUDENT@example.test"
    response = client.post("/auth/register", json=body)

    assert response.status_code == 409
    assert response.json() == {"detail": {"code": "email_unavailable"}}
    with database.connect() as conn:
        assert conn.execute("SELECT count(*) FROM users").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM sessions").fetchone()[0] == 1


def test_registration_validation_is_redacted_and_role_cannot_be_selected(client, database):
    password = "short-secret"
    response = client.post("/auth/register", json={
        "name": "Student", "email": "not-an-email", "password": password,
    })
    assert response.status_code == 422
    assert password not in json.dumps(response.json())

    response = client.post("/auth/register", json={
        "name": "Admin", "email": "admin@example.test", "password": "password123", "role": "admin",
    })
    assert response.status_code == 422
    assert "admin" not in json.dumps(response.json())
    with database.connect() as conn:
        assert conn.execute("SELECT count(*) FROM users").fetchone()[0] == 0


def test_loopback_http_registration_and_duplicate_email(tmp_path):
    app = create_app(Settings(tmp_path))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        host, port = listener.getsockname()

    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        import time

        deadline = time.monotonic() + 10
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.01)
        assert server.started, "Uvicorn did not start on loopback"

        with httpx.Client(base_url=f"http://{host}:{port}", timeout=5) as http:
            body = {"name": "Loopback Student", "email": "Loopback@example.test", "password": "password123"}
            created = http.post("/auth/register", json=body)
            assert created.status_code == 201
            assert created.json()["user"]["email"] == "loopback@example.test"
            duplicate = http.post("/auth/register", json={**body, "email": "LOOPBACK@example.test"})
            assert duplicate.status_code == 409
            assert duplicate.json() == {"detail": {"code": "email_unavailable"}}
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        assert not thread.is_alive(), "Uvicorn server did not stop cleanly"
