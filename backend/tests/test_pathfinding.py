
import pytest

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.algorithms.pathfinding import find_path
from backend.app.simulation.world import DisasterWorld, TerrainType


@pytest.fixture
def world():
    return DisasterWorld(width=5, height=5)


def create_agent(world, agent_id="RR-001", role="rescue_robot", position=(0, 0)):
    agent = RescueAgent(
        model=world,
        agent_id=agent_id,
        role=role,
    )
    agent.place_at(world.grid[position])
    return agent


def test_astar_finds_shortest_path_on_open_grid(world):
    agent = create_agent(world)
    goal = world.grid[(4, 4)]

    path = find_path(agent, goal)

    assert path is not None
    assert len(path) == 8
    assert path[-1] is goal


def test_path_excludes_start_and_includes_goal(world):
    agent = create_agent(world)
    start = agent.cell
    goal = world.grid[(2, 0)]

    path = find_path(agent, goal)

    assert path is not None
    assert start not in path
    assert path[-1] is goal


def test_path_avoids_obstacle(world):
    agent = create_agent(world, position=(1, 2))
    goal = world.grid[(3, 2)]

    world.set_terrain(2, 2, TerrainType.OBSTACLE)

    path = find_path(agent, goal)

    assert path is not None
    assert world.grid[(2, 2)] not in path
    assert len(path) == 4


def test_ground_agent_avoids_water(world):
    agent = create_agent(world, position=(1, 2))
    goal = world.grid[(3, 2)]

    world.set_terrain(2, 2, TerrainType.WATER)

    path = find_path(agent, goal)

    assert path is not None
    assert world.grid[(2, 2)] not in path


def test_drone_can_cross_water(world):
    agent = create_agent(world, role="drone", position=(1, 2))
    goal = world.grid[(3, 2)]

    world.set_terrain(2, 2, TerrainType.WATER)

    path = find_path(agent, goal)

    assert path is not None
    assert len(path) == 2
    assert path[0] is world.grid[(2, 2)]


def test_path_avoids_occupied_cells(world):
    agent = create_agent(world, position=(1, 2))

    blocker = create_agent(
        world,
        agent_id="RR-002",
        position=(2, 2),
    )

    goal = world.grid[(3, 2)]

    path = find_path(agent, goal)

    assert path is not None
    assert blocker.cell not in path


def test_no_path_when_entire_column_is_blocked(world):
    agent = create_agent(world, position=(1, 2))
    goal = world.grid[(3, 2)]

    for y in range(world.height):
        world.set_terrain(2, y, TerrainType.OBSTACLE)

    assert find_path(agent, goal) is None


def test_unplaced_agent_returns_none(world):
    agent = RescueAgent(
        model=world,
        agent_id="RR-003",
        role="rescue_robot",
    )

    goal = world.grid[(3, 3)]

    assert find_path(agent, goal) is None


def test_agent_already_at_goal_returns_empty_path(world):
    agent = create_agent(world)

    assert find_path(agent, agent.cell) == []


def test_foreign_world_goal_is_rejected():
    first_world = DisasterWorld(width=5, height=5)
    second_world = DisasterWorld(width=5, height=5)

    agent = create_agent(first_world)
    foreign_goal = second_world.grid[(3, 3)]

    assert find_path(agent, foreign_goal) is None


def test_occupied_goal_is_rejected(world):
    agent = create_agent(world)

    blocker = create_agent(
        world,
        agent_id="RR-004",
        position=(3, 3),
    )

    assert find_path(agent, blocker.cell) is None


def test_invalid_goal_is_rejected(world):
    agent = create_agent(world)

    assert find_path(agent, "invalid") is None
