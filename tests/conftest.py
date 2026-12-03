import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Settings(tmp_path))) as client:
        yield client


@pytest.fixture
def database(client):
    return client.app.state.db
