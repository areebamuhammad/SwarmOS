import pytest

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.coordination.centralized import CentralizedAllocator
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
    return CentralizedAllocator(manager)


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
        CentralizedAllocator("invalid")


def test_allocator_requires_agent_list(manager):
    with pytest.raises(TypeError):
        manager_allocator = CentralizedAllocator(manager)
        manager_allocator.allocate("invalid")


def test_allocator_rejects_invalid_agent_entries(manager):
    allocator = CentralizedAllocator(manager)

    with pytest.raises(TypeError):
        allocator.allocate(["invalid"])


def test_search_task_assigned_to_drone(world, manager, allocator):
    drone = create_agent(world, "DR-001", "drone")
    robot = create_agent(
        world, "RR-001", "rescue_robot", position=(1, 0)
    )

    task = create_task(
        manager, "TASK-001", TaskType.SEARCH, (2, 2)
    )

    assignments = allocator.allocate([drone, robot])

    assert assignments == [("TASK-001", "DR-001")]
    assert task.assigned_agent_id == "DR-001"
    assert drone.status == "assigned"


def test_rescue_task_assigned_to_rescue_robot(
    world, manager, allocator
):
    robot = create_agent(world, "RR-001", "rescue_robot")

    task = create_task(
        manager, "TASK-002", TaskType.RESCUE, (3, 3)
    )

    assignments = allocator.allocate([robot])

    assert assignments == [("TASK-002", "RR-001")]
    assert task.status == TaskStatus.ASSIGNED


def test_supply_task_assigned_to_supply_unit(
    world, manager, allocator
):
    supply = create_agent(world, "SU-001", "supply_unit")

    task = create_task(
        manager, "TASK-003", TaskType.SUPPLY_DELIVERY, (2, 2)
    )

    assignments = allocator.allocate([supply])

    assert assignments == [("TASK-003", "SU-001")]


def test_incompatible_agent_is_not_assigned(
    world, manager, allocator
):
    robot = create_agent(world, "RR-001", "rescue_robot")

    task = create_task(
        manager, "TASK-004", TaskType.SEARCH, (2, 2)
    )

    assignments = allocator.allocate([robot])

    assert assignments == []
    assert task.status == TaskStatus.PENDING


def test_shortest_path_is_preferred(
    world, manager, allocator
):
    first = create_agent(
        world, "DR-001", "drone", position=(0, 0)
    )
    second = create_agent(
        world, "DR-002", "drone", position=(4, 4)
    )

    create_task(
        manager, "TASK-005", TaskType.SEARCH, (4, 3)
    )

    assignments = allocator.allocate([first, second])

    assert assignments == [("TASK-005", "DR-002")]


def test_higher_battery_breaks_distance_tie(
    world, manager, allocator
):
    first = create_agent(
        world, "DR-001", "drone", position=(0, 0), battery=60
    )
    second = create_agent(
        world, "DR-002", "drone", position=(0, 1), battery=90
    )

    create_task(
        manager, "TASK-006", TaskType.SEARCH, (3, 3)
    )

    assignments = allocator.allocate([first, second])

    assert assignments == [("TASK-006", "DR-002")]


def test_agent_id_breaks_complete_tie(
    world, manager, allocator
):
    first = create_agent(
        world, "DR-002", "drone", position=(0, 0), battery=80
    )
    second = create_agent(
        world, "DR-001", "drone", position=(0, 1), battery=80
    )

    create_task(
        manager, "TASK-007", TaskType.SEARCH, (3, 3)
    )

    assignments = allocator.allocate([first, second])

    assert assignments == [("TASK-007", "DR-001")]


def test_high_priority_task_is_assigned_first(
    world, manager, allocator
):
    drone = create_agent(world, "DR-001", "drone")

    low = create_task(
        manager,
        "TASK-LOW",
        TaskType.SEARCH,
        (1, 1),
        TaskPriority.LOW,
    )

    critical = create_task(
        manager,
        "TASK-CRITICAL",
        TaskType.SEARCH,
        (2, 2),
        TaskPriority.CRITICAL,
    )

    assignments = allocator.allocate([drone])

    assert assignments == [("TASK-CRITICAL", "DR-001")]
    assert critical.status == TaskStatus.ASSIGNED
    assert low.status == TaskStatus.PENDING


def test_agent_receives_only_one_task(
    world, manager, allocator
):
    drone = create_agent(world, "DR-001", "drone")

    first = create_task(
        manager, "TASK-008", TaskType.SEARCH, (1, 1)
    )
    second = create_task(
        manager, "TASK-009", TaskType.SEARCH, (2, 2)
    )

    assignments = allocator.allocate([drone])

    assert len(assignments) == 1
    assert first.status == TaskStatus.ASSIGNED
    assert second.status == TaskStatus.PENDING


def test_zero_battery_agent_is_rejected(
    world, manager, allocator
):
    drone = create_agent(
        world, "DR-001", "drone", battery=0
    )

    task = create_task(
        manager, "TASK-010", TaskType.SEARCH, (2, 2)
    )

    assignments = allocator.allocate([drone])

    assert assignments == []
    assert task.status == TaskStatus.PENDING


def test_unplaced_agent_is_rejected(
    world, manager, allocator
):
    drone = RescueAgent(
        model=world,
        agent_id="DR-001",
        role="drone",
    )

    task = create_task(
        manager, "TASK-011", TaskType.SEARCH, (2, 2)
    )

    assignments = allocator.allocate([drone])

    assert assignments == []
    assert task.status == TaskStatus.PENDING

def test_unreachable_task_remains_pending(
    world, manager, allocator
):
    robot = create_agent(
        world, "RR-001", "rescue_robot", position=(0, 2)
    )

    for y in range(world.height):
        world.set_terrain(2, y, TerrainType.OBSTACLE)

    task = create_task(
        manager,
        "TASK-012",
        TaskType.RESCUE,
        (4, 2),
    )

    assignments = allocator.allocate([robot])

    assert assignments == []
    assert task.status == TaskStatus.PENDING
