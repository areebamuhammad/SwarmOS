import pytest
from dataclasses import FrozenInstanceError

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.coordination.task import (
    Task,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from backend.app.simulation.engine import SimulationEngine
from backend.app.simulation.state import (
    AgentSnapshot,
    SimulationSnapshot,
    TaskSnapshot,
)
from backend.app.simulation.world import DisasterWorld


def create_engine():
    world = DisasterWorld(width=10, height=10)
    return SimulationEngine(world), world


def create_agent(world, agent_id, position=(1, 1)):
    agent = RescueAgent(
        model=world,
        agent_id=agent_id,
        role="drone",
        battery=90.0,
        health=100.0,
    )

    if position is not None:
        cell = world.grid[position]
        agent.place_at(cell)

    return agent


def create_task(task_id, location=(3, 3)):
    return Task(
        task_id=task_id,
        task_type=TaskType.RESCUE,
        location=location,
        priority=TaskPriority.HIGH,
    )


def test_empty_engine_returns_empty_snapshot():
    engine, _ = create_engine()

    snapshot = engine.get_snapshot()

    assert isinstance(snapshot, SimulationSnapshot)
    assert snapshot.tick == 0
    assert snapshot.is_running is False
    assert snapshot.agents == ()
    assert snapshot.tasks == ()


def test_snapshot_captures_registered_agent():
    engine, world = create_engine()
    agent = create_agent(world, "agent-1", (2, 4))
    engine.register_agent(agent)

    snapshot = engine.get_snapshot()

    assert len(snapshot.agents) == 1

    agent_snapshot = snapshot.agents[0]

    assert isinstance(agent_snapshot, AgentSnapshot)
    assert agent_snapshot.agent_id == "agent-1"
    assert agent_snapshot.role == "drone"
    assert agent_snapshot.status == "idle"
    assert agent_snapshot.battery == 90.0
    assert agent_snapshot.health == 100.0
    assert agent_snapshot.position == (2, 4)


def test_snapshot_handles_agent_without_position():
    engine, world = create_engine()
    agent = create_agent(world, "agent-1", position=None)
    engine.register_agent(agent)

    snapshot = engine.get_snapshot()

    assert snapshot.agents[0].position is None


def test_snapshot_captures_task_details():
    engine, _ = create_engine()
    task = create_task("task-1", (5, 6))
    engine.register_task(task)

    snapshot = engine.get_snapshot()

    assert len(snapshot.tasks) == 1

    task_snapshot = snapshot.tasks[0]

    assert isinstance(task_snapshot, TaskSnapshot)
    assert task_snapshot.task_id == "task-1"
    assert task_snapshot.task_type == "rescue"
    assert task_snapshot.priority == TaskPriority.HIGH.value
    assert task_snapshot.status == TaskStatus.PENDING.value
    assert task_snapshot.location == (5, 6)
    assert task_snapshot.assigned_agent_id is None


def test_snapshot_sorts_agents_by_id():
    engine, world = create_engine()

    engine.register_agent(
        create_agent(world, "agent-c", (1, 1))
    )
    engine.register_agent(
        create_agent(world, "agent-a", (2, 2))
    )
    engine.register_agent(
        create_agent(world, "agent-b", (3, 3))
    )

    snapshot = engine.get_snapshot()

    assert [
        agent.agent_id for agent in snapshot.agents
    ] == ["agent-a", "agent-b", "agent-c"]


def test_snapshot_sorts_tasks_by_id():
    engine, _ = create_engine()

    engine.register_task(create_task("task-c"))
    engine.register_task(create_task("task-a"))
    engine.register_task(create_task("task-b"))

    snapshot = engine.get_snapshot()

    assert [
        task.task_id for task in snapshot.tasks
    ] == ["task-a", "task-b", "task-c"]


def test_snapshot_collections_are_tuples():
    engine, world = create_engine()

    engine.register_agent(create_agent(world, "agent-1"))
    engine.register_task(create_task("task-1"))

    snapshot = engine.get_snapshot()

    assert isinstance(snapshot.agents, tuple)
    assert isinstance(snapshot.tasks, tuple)


def test_agent_snapshot_is_immutable():
    snapshot = AgentSnapshot(
        agent_id="agent-1",
        role="drone",
        status="idle",
        battery=90.0,
        health=100.0,
        position=(1, 2),
    )

    with pytest.raises(FrozenInstanceError):
        snapshot.battery = 50.0


def test_task_snapshot_is_immutable():
    snapshot = TaskSnapshot(
        task_id="task-1",
        task_type="rescue",
        priority=3,
        status="pending",
        location=(2, 3),
        assigned_agent_id=None,
    )

    with pytest.raises(FrozenInstanceError):
        snapshot.status = "completed"


def test_simulation_snapshot_is_immutable():
    snapshot = SimulationSnapshot(
        tick=0,
        is_running=False,
        agents=(),
        tasks=(),
    )

    with pytest.raises(FrozenInstanceError):
        snapshot.tick = 10


def test_snapshot_is_independent_of_later_agent_changes():
    engine, world = create_engine()
    agent = create_agent(world, "agent-1")
    engine.register_agent(agent)

    old_snapshot = engine.get_snapshot()

    agent.battery = 40.0
    agent.status = "working"

    new_snapshot = engine.get_snapshot()

    assert old_snapshot.agents[0].battery == 90.0
    assert old_snapshot.agents[0].status == "idle"

    assert new_snapshot.agents[0].battery == 40.0
    assert new_snapshot.agents[0].status == "working"


def test_snapshot_is_independent_of_later_task_changes():
    engine, _ = create_engine()
    task = create_task("task-1")
    engine.register_task(task)

    old_snapshot = engine.get_snapshot()

    task.status = TaskStatus.COMPLETED

    new_snapshot = engine.get_snapshot()

    assert old_snapshot.tasks[0].status == "pending"
    assert new_snapshot.tasks[0].status == "completed"


def test_snapshot_tick_updates_after_simulation_step():
    engine, _ = create_engine()

    engine.step()

    snapshot = engine.get_snapshot()

    assert snapshot.tick == 1


def test_snapshot_metadata_defaults_for_positional_construction():
    agent_snapshot = AgentSnapshot("a1", "drone", "idle", 100.0, 100.0, (0, 0))
    task_snapshot = TaskSnapshot("t1", "search", 2, "pending", (1, 1), None)

    assert agent_snapshot.energy_spent == 0.0
    assert task_snapshot.created_tick is None
    assert task_snapshot.deadline_tick is None
    assert task_snapshot.assigned_tick is None
    assert task_snapshot.started_tick is None
    assert task_snapshot.completed_tick is None
    assert task_snapshot.failed_tick is None
    assert task_snapshot.cancelled_tick is None
    assert task_snapshot.energy_spent == 0.0


def test_snapshot_populates_lifecycle_and_energy_after_steps():
    engine, world = create_engine()
    agent = create_agent(world, "drone-1", (0, 0))
    engine.register_agent(agent)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(1, 0),
        task_id="snap-meta",
        deadline_tick=10,
    )
    engine.register_task(task)

    engine.step()  # tick 1: assign + move (1.0)
    mid_snapshot = engine.get_snapshot()

    assert mid_snapshot.agents[0].energy_spent == pytest.approx(1.0)
    assert mid_snapshot.tasks[0].created_tick == 0
    assert mid_snapshot.tasks[0].deadline_tick == 10
    assert mid_snapshot.tasks[0].assigned_tick == 1
    assert mid_snapshot.tasks[0].started_tick is None
    assert mid_snapshot.tasks[0].energy_spent == pytest.approx(1.0)

    engine.step()  # tick 2: start + work (0.5)
    later_snapshot = engine.get_snapshot()

    assert mid_snapshot.tasks[0].started_tick is None
    assert mid_snapshot.tasks[0].energy_spent == pytest.approx(1.0)
    assert later_snapshot.tasks[0].started_tick == 2
    assert later_snapshot.tasks[0].energy_spent == pytest.approx(1.5)
    assert later_snapshot.agents[0].energy_spent == pytest.approx(1.5)

    with pytest.raises(FrozenInstanceError):
        later_snapshot.agents[0].energy_spent = 99.0
    with pytest.raises(FrozenInstanceError):
        later_snapshot.tasks[0].energy_spent = 99.0
