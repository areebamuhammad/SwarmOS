
import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app


@pytest.fixture
def client():
    with TestClient(create_app()) as test_client:
        yield test_client


def test_simulation_state_returns_initial_snapshot(client: TestClient) -> None:
    response = client.get("/simulation/state")

    assert response.status_code == 200

    data = response.json()

    assert data["tick"] == 0
    assert data["is_running"] is False
    assert data["agents"] == []
    assert data["tasks"] == []


def test_simulation_step_advances_one_tick(client: TestClient) -> None:
    response = client.post("/simulation/step")

    assert response.status_code == 200

    data = response.json()

    assert data["tick"] == 1
    assert data["is_running"] is False


def test_simulation_state_reflects_latest_tick(client: TestClient) -> None:
    step_response = client.post("/simulation/step")

    assert step_response.status_code == 200
    assert step_response.json()["tick"] == 1

    state_response = client.get("/simulation/state")

    assert state_response.status_code == 200
    assert state_response.json()["tick"] == 1
