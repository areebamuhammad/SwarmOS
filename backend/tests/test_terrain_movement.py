
import pytest

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.algorithms.movement import move_agent
from backend.app.simulation.world import DisasterWorld, TerrainType


@pytest.fixture
def world():
    return DisasterWorld(width=5, height=5)


def create_agent(world, agent_id, role, position=(2, 2)):
    agent = RescueAgent(
        model=world,
        agent_id=agent_id,
        role=role,
    )
    agent.place_at(world.grid[position])
    return agent


@pytest.mark.parametrize(
    "terrain",
    [
        TerrainType.WATER,
        TerrainType.BUILDING,
        TerrainType.OBSTACLE,
    ],
)
def test_ground_robot_cannot_enter_blocked_terrain(world, terrain):
    agent = create_agent(world, "RR-001", "rescue_robot")
    target = world.grid[(3, 2)]

    world.set_terrain(3, 2, terrain)

    assert move_agent(agent, target) is False
    assert agent.cell is world.grid[(2, 2)]


@pytest.mark.parametrize(
    "terrain",
    [
        TerrainType.ROAD,
        TerrainType.RESCUE_ZONE,
        TerrainType.SUPPLY_STATION,
    ],
)
def test_ground_robot_can_enter_allowed_terrain(world, terrain):
    agent = create_agent(world, "RR-002", "rescue_robot")
    target = world.grid[(3, 2)]

    world.set_terrain(3, 2, terrain)

    assert move_agent(agent, target) is True
    assert agent.cell is target


def test_supply_unit_cannot_enter_water(world):
    agent = create_agent(world, "SU-001", "supply_unit")
    target = world.grid[(3, 2)]

    world.set_terrain(3, 2, TerrainType.WATER)

    assert move_agent(agent, target) is False


@pytest.mark.parametrize(
    "terrain",
    list(TerrainType),
)
def test_drone_can_enter_all_terrain_types(world, terrain):
    agent = create_agent(world, "DR-001", "drone")
    target = world.grid[(3, 2)]

    world.set_terrain(3, 2, terrain)

    assert move_agent(agent, target) is True
    assert agent.cell is target


def test_agent_cannot_enter_cell_from_another_world():
    first_world = DisasterWorld(width=5, height=5)
    second_world = DisasterWorld(width=5, height=5)

    agent = create_agent(first_world, "RR-003", "rescue_robot")
    foreign_cell = second_world.grid[(3, 2)]

    assert move_agent(agent, foreign_cell) is False
    assert agent.cell is first_world.grid[(2, 2)]