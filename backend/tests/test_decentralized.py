import pytest

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.coordination.decentralized import DecentralizedAllocator
from backend.app.coordination.task import (
    Task,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from backend.app.coordination.task_manager import TaskManager
from backend.app.simulation.world import DisasterWorld, TerrainType


@pytest.fixture
def world():
    return DisasterWorld(width=6, height=6)


@pytest.fixture
def manager():
    return TaskManager()


@pytest.fixture
def allocator(manager):
    return DecentralizedAllocator(manager)


def create_agent(
    world,
    agent_id,
    role,
    position=(0, 0),
    battery=100,
):
    agent = RescueAgent(
        model=world,
        agent_id=agent_id,
        role=role,
        battery=battery,
    )
    agent.place_at(world.grid[position])
    return agent


def create_task(
    manager,
    task_id,
    task_type,
    location,
    priority=TaskPriority.MEDIUM,
):
    task = Task(
        task_type=task_type,
        location=location,
        priority=priority,
        task_id=task_id,
    )
    manager.register_task(task)
    return task


def test_allocator_requires_task_manager():
    with pytest.raises(TypeError):
        DecentralizedAllocator("invalid")


def test_allocator_requires_agent_list(manager):
    allocator = DecentralizedAllocator(manager)

    with pytest.raises(TypeError):
        allocator.allocate("invalid")


def test_allocator_rejects_invalid_agent_entries(allocator):
    with pytest.raises(TypeError):
        allocator.allocate(["invalid"])


def test_search_task_is_assigned_to_drone(
    world, manager, allocator
):
    drone = create_agent(world, "DR-001", "drone")

    task = create_task(
        manager, "TASK-001", TaskType.SEARCH, (3, 3)
    )

    assignments = allocator.allocate([drone])

    assert assignments == [("TASK-001", "DR-001")]
    assert task.status == TaskStatus.ASSIGNED
    assert drone.status == "assigned"


def test_rescue_task_is_assigned_to_rescue_robot(
    world, manager, allocator
):
    robot = create_agent(world, "RR-001", "rescue_robot")

    task = create_task(
        manager, "TASK-002", TaskType.RESCUE, (3, 3)
    )

    assignments = allocator.allocate([robot])

    assert assignments == [("TASK-002", "RR-001")]
    assert task.status == TaskStatus.ASSIGNED


def test_supply_task_is_assigned_to_supply_unit(
    world, manager, allocator
):
    unit = create_agent(world, "SU-001", "supply_unit")

    task = create_task(
        manager,
        "TASK-003",
        TaskType.SUPPLY_DELIVERY,
        (3, 3),
    )

    assignments = allocator.allocate([unit])

    assert assignments == [("TASK-003", "SU-001")]


def test_incompatible_agent_is_not_assigned(
    world, manager, allocator
):
    robot = create_agent(world, "RR-002", "rescue_robot")

    task = create_task(
        manager, "TASK-004", TaskType.SEARCH, (3, 3)
    )

    assignments = allocator.allocate([robot])

    assert assignments == []
    assert task.status == TaskStatus.PENDING


def test_only_one_agent_wins_a_task_conflict(
    world, manager, allocator
):
    drone1 = create_agent(
        world, "DR-002", "drone", position=(0, 0)
    )
    drone2 = create_agent(
        world, "DR-003", "drone", position=(1, 0)
    )

    create_task(
        manager, "TASK-005", TaskType.SEARCH, (4, 4)
    )

    assignments = allocator.allocate([drone1, drone2])

    assert len(assignments) == 1
    assert assignments[0][0] == "TASK-005"


def test_shortest_path_wins_task_conflict(
    world, manager, allocator
):
    far_drone = create_agent(
        world, "DR-004", "drone", position=(0, 0)
    )
    near_drone = create_agent(
        world, "DR-005", "drone", position=(3, 4)
    )

    create_task(
        manager, "TASK-006", TaskType.SEARCH, (4, 4)
    )

    assignments = allocator.allocate([far_drone, near_drone])

    assert assignments == [("TASK-006", "DR-005")]


def test_higher_battery_breaks_distance_tie(
    world, manager, allocator
):
    drone1 = create_agent(
        world, "DR-006", "drone",
        position=(0, 0), battery=60,
    )
    drone2 = create_agent(
        world, "DR-007", "drone",
        position=(0, 1), battery=90,
    )

    create_task(
        manager, "TASK-007", TaskType.SEARCH, (3, 3)
    )

    assignments = allocator.allocate([drone1, drone2])

    assert assignments == [("TASK-007", "DR-007")]


def test_agent_id_breaks_complete_tie(
    world, manager, allocator
):
    drone1 = create_agent(
        world, "DR-009", "drone", position=(0, 0)
    )
    drone2 = create_agent(
        world, "DR-008", "drone", position=(0, 1)
    )

    create_task(
        manager, "TASK-008", TaskType.SEARCH, (3, 3)
    )

    assignments = allocator.allocate([drone1, drone2])

    assert assignments == [("TASK-008", "DR-008")]


def test_agent_receives_only_one_task(
    world, manager, allocator
):
    drone = create_agent(world, "DR-010", "drone")

    create_task(
        manager, "TASK-009", TaskType.SEARCH, (2, 2)
    )
    create_task(
        manager, "TASK-010", TaskType.SEARCH, (4, 4)
    )

    assignments = allocator.allocate([drone])

    assert len(assignments) == 1
    assert drone.status == "assigned"


def test_zero_battery_agent_is_rejected(
    world, manager, allocator
):
    drone = create_agent(
        world, "DR-011", "drone", battery=0
    )

    task = create_task(
        manager, "TASK-011", TaskType.SEARCH, (3, 3)
    )

    assignments = allocator.allocate([drone])

    assert assignments == []
    assert task.status == TaskStatus.PENDING


def test_unplaced_agent_is_rejected(
    world, manager, allocator
):
    drone = RescueAgent(
        model=world,
        agent_id="DR-012",
        role="drone",
    )

    task = create_task(
        manager, "TASK-012", TaskType.SEARCH, (3, 3)
    )

    assignments = allocator.allocate([drone])

    assert assignments == []
    assert task.status == TaskStatus.PENDING


def test_unreachable_task_remains_pending(
    world, manager, allocator
):
    robot = create_agent(
        world, "RR-003", "rescue_robot", position=(0, 2)
    )

    for y in range(world.height):
        world.set_terrain(2, y, TerrainType.OBSTACLE)

    task = create_task(
        manager, "TASK-013", TaskType.RESCUE, (4, 2)
    )

    assignments = allocator.allocate([robot])

    assert assignments == []
    assert task.status == TaskStatus.PENDING


def test_allocator_does_not_move_agents(
    world, manager, allocator
):
    drone = create_agent(
        world, "DR-013", "drone", position=(0, 0)
    )
    original_position = drone.cell.coordinate

    create_task(
        manager, "TASK-014", TaskType.SEARCH, (3, 3)
    )

    allocator.allocate([drone])

    assert drone.cell.coordinate == original_position


def test_already_assigned_task_is_skipped(
    world, manager, allocator
):
    drone = create_agent(world, "DR-014", "drone")

    task = create_task(
        manager, "TASK-015", TaskType.SEARCH, (3, 3)
    )

    manager.assign_task(task.task_id, "OTHER-AGENT")

    assignments = allocator.allocate([drone])

    assert assignments == []
    assert task.status == TaskStatus.ASSIGNED


def test_allocator_does_not_mix_worlds(
    manager,
):
    world1 = DisasterWorld(width=6, height=6)
    world2 = DisasterWorld(width=6, height=6)

    drone1 = create_agent(
        world1, "DR-015", "drone"
    )
    drone2 = create_agent(
        world2, "DR-016", "drone"
    )

    create_task(
        manager, "TASK-016", TaskType.SEARCH, (3, 3)
    )

    allocator = DecentralizedAllocator(manager)

    assignments = allocator.allocate([drone1, drone2])

    assert len(assignments) == 1
    assert assignments[0][1] == "DR-015"
    assert drone2.status == "idle"


def test_legacy_string_key_role_requirements():
    from backend.app.coordination import decentralized, message_driven

    for module in (decentralized, message_driven):
        assert module.TASK_ROLE_REQUIREMENTS["search"] == "drone"
        assert module.TASK_ROLE_REQUIREMENTS["rescue"] == "rescue_robot"
        assert module.TASK_ROLE_REQUIREMENTS["supply_delivery"] == "supply_unit"
