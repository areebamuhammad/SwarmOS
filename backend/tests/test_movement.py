
import pytest

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.algorithms.movement import move_agent
from backend.app.simulation.world import DisasterWorld


@pytest.fixture
def world():
    return DisasterWorld(width=5, height=5)


@pytest.fixture
def agent(world):
    rescue_agent = RescueAgent(
        model=world,
        agent_id="DR-001",
        role="drone",
    )

    rescue_agent.place_at(world.grid[(2, 2)])

    return rescue_agent


def test_agent_moves_to_connected_neighbour(agent, world):
    target_cell = world.grid[(3, 2)]

    result = move_agent(agent, target_cell)

    assert result is True
    assert agent.cell is target_cell


def test_agent_cannot_move_to_non_neighbour(agent, world):
    original_cell = agent.cell
    target_cell = world.grid[(4, 4)]

    result = move_agent(agent, target_cell)

    assert result is False
    assert agent.cell is original_cell


def test_agent_cannot_move_to_occupied_cell(agent, world):
    second_agent = RescueAgent(
        model=world,
        agent_id="DR-002",
        role="drone",
    )

    target_cell = world.grid[(3, 2)]
    second_agent.place_at(target_cell)

    result = move_agent(agent, target_cell)

    assert result is False
    assert agent.cell is world.grid[(2, 2)]
    assert second_agent.cell is target_cell


def test_unplaced_agent_cannot_move(world):
    rescue_agent = RescueAgent(
        model=world,
        agent_id="DR-003",
        role="drone",
    )

    target_cell = world.grid[(3, 2)]

    result = move_agent(rescue_agent, target_cell)

    assert result is False
    assert rescue_agent.cell is None


def test_agent_cannot_move_to_same_cell(agent):
    original_cell = agent.cell

    result = move_agent(agent, original_cell)

    assert result is False
    assert agent.cell is original_cell


def test_agent_rejects_invalid_target(agent):
    result = move_agent(agent, "invalid")

    assert result is False


def test_agent_can_move_multiple_steps(agent, world):
    first_target = world.grid[(3, 2)]
    second_target = world.grid[(3, 3)]

    assert move_agent(agent, first_target) is True
    assert move_agent(agent, second_target) is True

    assert agent.cell is second_target
