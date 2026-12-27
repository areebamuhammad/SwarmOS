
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


def test_simulation_terrain_returns_complete_grid(client: TestClient) -> None:
    response = client.get("/simulation/terrain")

    assert response.status_code == 200

    data = response.json()

    assert data["width"] == 20
    assert data["height"] == 20
    assert len(data["cells"]) == 400


def test_simulation_terrain_returns_expected_terrain_types(
    client: TestClient,
) -> None:
    response = client.get("/simulation/terrain")

    assert response.status_code == 200

    cells = {
        (cell["x"], cell["y"]): cell["terrain"]
        for cell in response.json()["cells"]
    }

    assert cells[(0, 0)] == 1
    assert cells[(10, 3)] == 2
    assert cells[(7, 10)] == 3
    assert cells[(12, 12)] == 4
    assert cells[(14, 4)] == 5


def test_simulation_step_advances_one_tick(client: TestClient) -> None:
    response = client.post("/simulation/step")

    assert response.status_code == 200
    assert response.json()["tick"] == 1


def test_simulation_state_reflects_latest_tick(client: TestClient) -> None:
    client.post("/simulation/step")

    response = client.get("/simulation/state")

    assert response.status_code == 200
    assert response.json()["tick"] == 1


def test_create_agent_successfully(client: TestClient) -> None:
    response = client.post(
        "/simulation/agents",
        json={
            "agent_id": "DR-001",
            "role": "drone",
            "x": 2,
            "y": 3,
        },
    )

    assert response.status_code == 201
    assert response.json()["agent_id"] == "DR-001"
    assert response.json()["role"] == "drone"
    assert response.json()["position"] == [2, 3]

    state = client.get("/simulation/state").json()
    assert len(state["agents"]) == 1


def test_create_agent_with_generated_id(client: TestClient) -> None:
    response = client.post(
        "/simulation/agents",
        json={
            "role": "rescue_robot",
            "x": 1,
            "y": 1,
        },
    )

    assert response.status_code == 201
    assert response.json()["agent_id"].startswith("AG-")


def test_create_agent_rejects_duplicate_id(client: TestClient) -> None:
    payload = {
        "agent_id": "DR-002",
        "role": "drone",
        "x": 1,
        "y": 1,
    }

    first = client.post("/simulation/agents", json=payload)
    second = client.post("/simulation/agents", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409


def test_create_agent_rejects_invalid_role(client: TestClient) -> None:
    response = client.post(
        "/simulation/agents",
        json={
            "agent_id": "AG-003",
            "role": "invalid",
            "x": 1,
            "y": 1,
        },
    )

    assert response.status_code == 422


def test_create_agent_rejects_out_of_bounds_position(
    client: TestClient,
) -> None:
    response = client.post(
        "/simulation/agents",
        json={
            "agent_id": "AG-004",
            "role": "drone",
            "x": 100,
            "y": 1,
        },
    )

    assert response.status_code == 422


def test_create_agent_rejects_occupied_cell(client: TestClient) -> None:
    first = client.post(
        "/simulation/agents",
        json={
            "agent_id": "AG-005",
            "role": "drone",
            "x": 2,
            "y": 2,
        },
    )

    second = client.post(
        "/simulation/agents",
        json={
            "agent_id": "AG-006",
            "role": "rescue_robot",
            "x": 2,
            "y": 2,
        },
    )

    assert first.status_code == 201
    assert second.status_code == 409


def test_create_task_successfully(client: TestClient) -> None:
    response = client.post(
        "/simulation/tasks",
        json={
            "task_id": "TASK-001",
            "task_type": "rescue",
            "priority": 4,
            "x": 5,
            "y": 6,
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "task_id": "TASK-001",
        "task_type": "rescue",
        "priority": 4,
        "status": "pending",
        "location": [5, 6],
    }


def test_create_task_uses_default_priority(client: TestClient) -> None:
    response = client.post(
        "/simulation/tasks",
        json={
            "task_type": "search",
            "x": 3,
            "y": 4,
        },
    )

    assert response.status_code == 201
    assert response.json()["priority"] == 2


def test_create_task_rejects_invalid_type(client: TestClient) -> None:
    response = client.post(
        "/simulation/tasks",
        json={
            "task_type": "invalid",
            "x": 1,
            "y": 1,
        },
    )

    assert response.status_code == 422


def test_create_task_rejects_invalid_priority(client: TestClient) -> None:
    response = client.post(
        "/simulation/tasks",
        json={
            "task_type": "search",
            "priority": 5,
            "x": 1,
            "y": 1,
        },
    )

    assert response.status_code == 422


def test_create_task_rejects_out_of_bounds_location(
    client: TestClient,
) -> None:
    response = client.post(
        "/simulation/tasks",
        json={
            "task_type": "search",
            "x": 100,
            "y": 1,
        },
    )

    assert response.status_code == 422


def test_create_task_rejects_duplicate_id(client: TestClient) -> None:
    payload = {
        "task_id": "TASK-DUP",
        "task_type": "search",
        "x": 1,
        "y": 1,
    }

    first = client.post("/simulation/tasks", json=payload)
    second = client.post("/simulation/tasks", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409


def test_simulation_start_sets_running_state(client: TestClient) -> None:
    response = client.post("/simulation/start")

    assert response.status_code == 200
    assert response.json() == {"is_running": True}

    state = client.get("/simulation/state").json()
    assert state["is_running"] is True


def test_simulation_pause_clears_running_state(client: TestClient) -> None:
    client.post("/simulation/start")

    response = client.post("/simulation/pause")

    assert response.status_code == 200
    assert response.json() == {"is_running": False}

    state = client.get("/simulation/state").json()
    assert state["is_running"] is False


def test_simulation_reset_clears_agents_tasks_and_tick(
    client: TestClient,
) -> None:
    client.post(
        "/simulation/agents",
        json={
            "agent_id": "RESET-AGENT",
            "role": "drone",
            "x": 1,
            "y": 1,
        },
    )
    client.post(
        "/simulation/tasks",
        json={
            "task_id": "RESET-TASK",
            "task_type": "search",
            "x": 3,
            "y": 3,
        },
    )
    client.post("/simulation/step")
    client.post("/simulation/start")

    response = client.post("/simulation/reset")

    assert response.status_code == 200

    data = response.json()
    assert data["tick"] == 0
    assert data["is_running"] is False
    assert data["agents"] == []
    assert data["tasks"] == []


def test_simulation_reset_preserves_terrain(client: TestClient) -> None:
    engine = client.app.state.simulation_engine
    engine.world.set_terrain(2, 3, 2)

    response = client.post("/simulation/reset")

    assert response.status_code == 200
    assert engine.world.get_terrain(2, 3).value == 2


def test_simulation_metrics_returns_baseline_for_empty_simulation(
    client: TestClient,
) -> None:
    response = client.get("/simulation/metrics")

    assert response.status_code == 200

    data = response.json()
    assert data["started_task_count"] == 0
    assert data["unstarted_task_count"] == 0
    assert data["mean_response_time_started"] is None
    assert data["mean_response_time_censored"] is None
    assert data["total_task_count"] == 0
    assert data["completed_task_count"] == 0
    assert data["completion_rate"] is None
    assert data["priority_weighted_completion_rate"] is None
    assert data["priority_weighted_on_time_completion_rate"] is None
    assert data["tasks_without_deadline"] == 0
    assert data["total_energy_spent"] == 0.0
    assert data["energy_per_completed_task"] is None
    assert data["agent_fairness_jain"] is None
    assert data["allocated_task_count"] == 0
    assert data["current_allocation_rate"] is None
    assert data["messages_delivered"] == 0
    assert data["packet_loss_count"] == 0
    assert data["messages_per_completed_task"] is None


def test_simulation_metrics_reflects_steps_and_resets(
    client: TestClient,
) -> None:
    client.post(
        "/simulation/agents",
        json={
            "agent_id": "METRIC-DRONE",
            "role": "drone",
            "x": 1,
            "y": 1,
        },
    )
    client.post(
        "/simulation/tasks",
        json={
            "task_id": "METRIC-TASK",
            "task_type": "search",
            "priority": 3,
            "x": 2,
            "y": 1,
        },
    )

    # First tick starts the message-driven proposal round.
    client.post("/simulation/step")

    # Second tick advances communication and allows assignment.
    client.post("/simulation/step")

    response = client.get("/simulation/metrics")
    assert response.status_code == 200

    data = response.json()
    assert data["total_task_count"] == 1
    assert data["allocated_task_count"] == 1
    assert data["current_allocation_rate"] == pytest.approx(1.0)
    assert data["total_energy_spent"] == pytest.approx(1.0)
    assert data["messages_delivered"] == 0
    assert data["packet_loss_count"] == 0
    assert data["messages_per_completed_task"] is None

    client.post("/simulation/reset")

    reset_data = client.get("/simulation/metrics").json()
    assert reset_data["total_task_count"] == 0
    assert reset_data["allocated_task_count"] == 0
    assert reset_data["current_allocation_rate"] is None
    assert reset_data["total_energy_spent"] == 0.0
    assert reset_data["messages_delivered"] == 0
    assert reset_data["packet_loss_count"] == 0


def test_simulation_metrics_after_task_completion(
    client: TestClient,
) -> None:
    client.post(
        "/simulation/agents",
        json={
            "agent_id": "DONE-DRONE",
            "role": "drone",
            "x": 1,
            "y": 1,
        },
    )
    client.post(
        "/simulation/tasks",
        json={
            "task_id": "DONE-TASK",
            "task_type": "search",
            "priority": 2,
            "x": 1,
            "y": 1,
        },
    )

    for _ in range(10):
        state = client.post("/simulation/step").json()
        if state["tasks"][0]["status"] == "completed":
            break

    response = client.get("/simulation/metrics")
    assert response.status_code == 200

    data = response.json()
    assert data["completed_task_count"] == 1
    assert data["completion_rate"] == pytest.approx(1.0)
    assert data["energy_per_completed_task"] is not None
    assert data["energy_per_completed_task"] >= 0.0
    assert data["agent_fairness_jain"] == pytest.approx(1.0)


def test_create_agent_cleans_up_on_registration_failure(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = client.app.state.simulation_engine
    original_register = engine.register_agent

    def fail_register(agent) -> None:
        raise ValueError("forced registration failure")

    monkeypatch.setattr(engine, "register_agent", fail_register)

    payload = {"agent_id": "ORPHAN-REG", "role": "drone", "x": 1, "y": 1}
    failed = client.post("/simulation/agents", json=payload)

    assert failed.status_code == 422
    assert len(engine.world.agents) == 0
    assert len(engine.world.grid[1, 1].agents) == 0

    monkeypatch.setattr(engine, "register_agent", original_register)
    retry = client.post("/simulation/agents", json=payload)

    assert retry.status_code == 201
    assert retry.json()["agent_id"] == "ORPHAN-REG"
    assert len(engine.world.agents) == 1
    assert len(engine.world.grid[1, 1].agents) == 1


def test_create_agent_cleans_up_on_placement_failure(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.app.agents.rescue_agent import RescueAgent

    engine = client.app.state.simulation_engine
    original_place_at = RescueAgent.place_at

    def fail_place_at(self, cell) -> None:
        raise TypeError("forced placement failure")

    monkeypatch.setattr(RescueAgent, "place_at", fail_place_at)

    payload = {"agent_id": "ORPHAN-PLACE", "role": "drone", "x": 2, "y": 2}
    failed = client.post("/simulation/agents", json=payload)

    assert failed.status_code == 422
    assert len(engine.world.agents) == 0
    assert len(engine.world.grid[2, 2].agents) == 0

    monkeypatch.setattr(RescueAgent, "place_at", original_place_at)
    retry = client.post("/simulation/agents", json=payload)

    assert retry.status_code == 201
    assert retry.json()["agent_id"] == "ORPHAN-PLACE"
    assert len(engine.world.agents) == 1
    assert len(engine.world.grid[2, 2].agents) == 1


def test_create_agent_rejects_oversized_id(client: TestClient) -> None:
    response = client.post(
        "/simulation/agents",
        json={
            "agent_id": "A" * 101,
            "role": "drone",
            "x": 1,
            "y": 1,
        },
    )

    assert response.status_code == 422


def test_create_task_rejects_oversized_id(client: TestClient) -> None:
    response = client.post(
        "/simulation/tasks",
        json={
            "task_id": "T" * 101,
            "task_type": "search",
            "x": 1,
            "y": 1,
        },
    )

    assert response.status_code == 422


def test_create_task_enforces_max_tasks_limit(client: TestClient) -> None:
    from backend.app.api.simulation import MAX_TASKS
    from backend.app.coordination.task import Task, TaskType

    engine = client.app.state.simulation_engine
    for index in range(MAX_TASKS - 1):
        engine.register_task(
            Task(
                task_type=TaskType.SEARCH,
                location=(0, 0),
                task_id=f"SEED-{index}",
            )
        )

    # Normal creation still works below the limit.
    last_allowed = client.post(
        "/simulation/tasks",
        json={
            "task_id": "LAST-ALLOWED",
            "task_type": "search",
            "x": 1,
            "y": 1,
        },
    )
    assert last_allowed.status_code == 201
    assert len(engine.task_manager.list_tasks()) == MAX_TASKS

    # Rejects when MAX_TASKS already exist and leaves count unchanged.
    rejected = client.post(
        "/simulation/tasks",
        json={
            "task_id": "OVER-LIMIT",
            "task_type": "search",
            "x": 1,
            "y": 1,
        },
    )
    assert rejected.status_code == 409
    assert len(engine.task_manager.list_tasks()) == MAX_TASKS
