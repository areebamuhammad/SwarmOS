
import pytest

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.simulation.world import DisasterWorld


@pytest.fixture
def world() -> DisasterWorld:
    return DisasterWorld(width=10, height=10)


def test_agent_initializes_with_default_values(world):
    agent = RescueAgent(
        model=world,
        agent_id="DR-001",
        role="drone",
    )

    assert agent.agent_id == "DR-001"
    assert agent.role == "drone"
    assert agent.battery == 100.0
    assert agent.health == 100.0
    assert agent.status == "idle"
    assert agent.cell is None


@pytest.mark.parametrize(
    "role",
    ["drone", "rescue_robot", "supply_unit"],
)
def test_agent_accepts_all_valid_roles(world, role):
    agent = RescueAgent(
        model=world,
        agent_id="AG-001",
        role=role,
    )

    assert agent.role == role


@pytest.mark.parametrize("agent_id", ["", "   "])
def test_agent_rejects_empty_id(world, agent_id):
    with pytest.raises(ValueError, match="non-empty"):
        RescueAgent(
            model=world,
            agent_id=agent_id,
            role="drone",
        )


def test_agent_rejects_invalid_role(world):
    with pytest.raises(ValueError, match="Invalid agent role"):
        RescueAgent(
            model=world,
            agent_id="AG-002",
            role="invalid",
        )


@pytest.mark.parametrize(
    "battery",
    [-1, 101, float("nan"), float("inf"), True],
)
def test_agent_rejects_invalid_battery(world, battery):
    with pytest.raises(ValueError):
        RescueAgent(
            model=world,
            agent_id="AG-003",
            role="drone",
            battery=battery,
        )


@pytest.mark.parametrize(
    "health",
    [-1, 101, float("nan"), float("inf"), True],
)
def test_agent_rejects_invalid_health(world, health):
    with pytest.raises(ValueError):
        RescueAgent(
            model=world,
            agent_id="AG-004",
            role="rescue_robot",
            health=health,
        )


def test_agent_can_be_placed_in_grid(world):
    agent = RescueAgent(
        model=world,
        agent_id="DR-005",
        role="drone",
    )

    cell = world.grid.select_random_empty_cell()
    agent.place_at(cell)

    assert agent.cell is cell
    assert agent in cell.agents


def test_two_agents_cannot_occupy_same_cell(world):
    first_agent = RescueAgent(
        model=world,
        agent_id="DR-006",
        role="drone",
    )

    second_agent = RescueAgent(
        model=world,
        agent_id="RR-006",
        role="rescue_robot",
    )

    cell = world.grid.select_random_empty_cell()
    first_agent.place_at(cell)

    with pytest.raises(Exception, match="Cell is full"):
        second_agent.place_at(cell)

    assert first_agent.cell is cell
    assert second_agent.cell is None
    assert first_agent in cell.agents
    assert second_agent not in cell.agents


def test_agent_rejects_duplicate_project_id(world):
    RescueAgent(
        model=world,
        agent_id="DR-DUP",
        role="drone",
    )

    with pytest.raises(ValueError, match="already exists"):
        RescueAgent(
            model=world,
            agent_id="DR-DUP",
            role="rescue_robot",
        )

    assert len(world.agents) == 1


def test_agent_rejects_duplicate_id_after_trimming_whitespace(world):
    RescueAgent(
        model=world,
        agent_id="DR-007",
        role="drone",
    )

    with pytest.raises(ValueError, match="already exists"):
        RescueAgent(
            model=world,
            agent_id=" DR-007 ",
            role="rescue_robot",
        )

    assert len(world.agents) == 1
