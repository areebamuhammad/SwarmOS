import pytest

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.communication.message_bus import MessageBus
from backend.app.communication.network import CommunicationNetwork
from backend.app.coordination.message_driven_adapter import (
    MessageDrivenAllocatorAdapter,
)
from backend.app.coordination.task import (
    Task,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from backend.app.coordination.task_manager import TaskManager
from backend.app.simulation.engine import SimulationConfig, SimulationEngine
from backend.app.simulation.world import DisasterWorld


def create_setup(seed: int = 42):
    world = DisasterWorld(width=6, height=6, rng=seed)
    manager = TaskManager()

    drone1 = RescueAgent(model=world, agent_id="DR-101", role="drone")
    drone1.place_at(world.grid[(0, 0)])

    drone2 = RescueAgent(model=world, agent_id="DR-102", role="drone")
    drone2.place_at(world.grid[(1, 0)])

    network = CommunicationNetwork()
    network.add_agent("DR-101")
    network.add_agent("DR-102")
    network.add_link("DR-101", "DR-102", latency=1.0, reliability=1.0)

    bus = MessageBus(network, seed=seed)
    adapter = MessageDrivenAllocatorAdapter(manager, bus)

    return world, manager, [drone1, drone2], network, bus, adapter


def test_adapter_constructor_validation():
    network = CommunicationNetwork()
    bus = MessageBus(network)
    manager = TaskManager()

    with pytest.raises(TypeError):
        MessageDrivenAllocatorAdapter("invalid", bus)

    with pytest.raises(TypeError):
        MessageDrivenAllocatorAdapter(manager, "invalid")


def test_adapter_skips_round_without_pending_tasks_or_idle_agents():
    _, manager, agents, _, bus, adapter = create_setup()

    # No pending tasks.
    assert adapter.allocate(agents) == []
    assert adapter.is_round_active is False
    assert bus.pending_deliveries == 0

    # Pending task exists, but no eligible idle agents.
    manager.register_task(
        Task(TaskType.SEARCH, (3, 3), task_id="T-NO-IDLE")
    )
    for agent in agents:
        agent.status = "working"

    assert adapter.allocate(agents) == []
    assert adapter.is_round_active is False
    assert bus.pending_deliveries == 0


def test_adapter_completes_round_and_returns_only_new_assignments():
    _, manager, agents, _, bus, adapter = create_setup()
    task = Task(
        TaskType.SEARCH,
        (4, 4),
        priority=TaskPriority.HIGH,
        task_id="T-ADAPT-1",
    )
    manager.register_task(task)

    # Call 1: start round (schedules proposals, no assignment yet).
    assert adapter.allocate(agents) == []
    assert adapter.is_round_active is True

    # Call 2: deliver proposals & schedule acceptances.
    assert adapter.allocate(agents) == []
    assert adapter.is_round_active is True

    # Call 3: deliver acceptances & finalize assignment.
    assignments = adapter.allocate(agents)
    assert assignments == [("T-ADAPT-1", "DR-102")]
    assert adapter.is_round_active is False
    assert len(bus.delivery_log) > 0

    # Subsequent call must not return the already-assigned task again.
    assert adapter.allocate(agents) == []


def test_adapter_supports_multiple_rounds_with_cumulative_comm_counters():
    world, manager, agents, network, bus, adapter = create_setup()

    # Add a third agent connected over a lossy (0.0 reliability) link so
    # packet loss occurs deterministically in both rounds while DR-101 <-> DR-102
    # remains reliable for task assignment.
    drone3 = RescueAgent(model=world, agent_id="DR-103", role="drone")
    drone3.place_at(world.grid[(0, 5)])
    agents.append(drone3)
    network.add_agent("DR-103")
    network.add_link("DR-101", "DR-103", latency=1.0, reliability=0.0)

    first = Task(TaskType.SEARCH, (2, 0), task_id="T-R1")
    manager.register_task(first)

    # Round 1
    assert adapter.allocate(agents) == []
    assert adapter.allocate(agents) == []
    round1_assignments = adapter.allocate(agents)
    assert len(round1_assignments) == 1
    first_round_deliveries = len(bus.delivery_log)
    first_round_losses = bus.packet_loss_count
    assert first_round_deliveries > 0
    assert first_round_losses > 0

    # Round 2 with a new pending task and the remaining idle agent.
    second = Task(TaskType.SEARCH, (3, 0), task_id="T-R2")
    manager.register_task(second)

    assert adapter.allocate(agents) == []
    assert adapter.allocate(agents) == []
    round2_assignments = adapter.allocate(agents)
    assert len(round2_assignments) == 1
    assert round2_assignments[0][0] == "T-R2"
    assert len(bus.delivery_log) > first_round_deliveries
    assert bus.packet_loss_count > first_round_losses


def test_adapter_integrates_with_simulation_engine_and_reset():
    world = DisasterWorld(width=6, height=6, rng=42)
    network = CommunicationNetwork()
    network.add_agent("DR-101")
    network.add_agent("DR-102")
    network.add_link("DR-101", "DR-102", latency=1.0, reliability=1.0)
    bus = MessageBus(network, seed=42)

    created_adapters: list[MessageDrivenAllocatorAdapter] = []

    def factory(manager: TaskManager) -> MessageDrivenAllocatorAdapter:
        adapter = MessageDrivenAllocatorAdapter(manager, bus)
        created_adapters.append(adapter)
        return adapter

    config = SimulationConfig(search_work_ticks=1)
    engine = SimulationEngine(
        world,
        config=config,
        allocator_factory=factory,
    )

    drone1 = RescueAgent(model=world, agent_id="DR-101", role="drone")
    drone1.place_at(world.grid[(0, 0)])
    drone2 = RescueAgent(model=world, agent_id="DR-102", role="drone")
    drone2.place_at(world.grid[(1, 0)])
    engine.register_agent(drone1)
    engine.register_agent(drone2)

    task = Task(TaskType.SEARCH, (1, 0), task_id="T-ENG-1")
    engine.register_task(task)

    # Tick 1: start round
    engine.step()
    assert task.assigned_tick is None

    # Tick 2: deliver proposals
    engine.step()
    assert task.assigned_tick is None

    # Tick 3: finalize assignment; DR-102 is already at (1, 0) so completes.
    engine.step()
    assert task.assigned_agent_id == "DR-102"
    assert task.assigned_tick == 3
    assert task.status == TaskStatus.COMPLETED
    assert task.completed_tick == 3

    # Reset must invoke factory with the new TaskManager.
    old_manager = engine.task_manager
    engine.reset()
    assert len(created_adapters) == 2
    assert created_adapters[1].task_manager is engine.task_manager
    assert created_adapters[1].task_manager is not old_manager
