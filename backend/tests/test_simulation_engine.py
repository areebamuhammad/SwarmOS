
import pytest

from backend.app.coordination.task_manager import TaskManager
from backend.app.simulation.engine import SimulationConfig, SimulationEngine
from backend.app.simulation.world import DisasterWorld
from backend.app.coordination.task import Task, TaskType


def test_default_config_values():
    config = SimulationConfig()

    assert config.movement_battery_cost == 1.0
    assert config.working_battery_cost == 0.5
    assert config.search_work_ticks == 3
    assert config.rescue_work_ticks == 5
    assert config.supply_delivery_work_ticks == 3


def test_custom_config_values():
    config = SimulationConfig(
        movement_battery_cost=2.0,
        working_battery_cost=1.5,
        search_work_ticks=4,
        rescue_work_ticks=6,
        supply_delivery_work_ticks=2,
    )

    assert config.movement_battery_cost == 2.0
    assert config.working_battery_cost == 1.5
    assert config.search_work_ticks == 4
    assert config.rescue_work_ticks == 6
    assert config.supply_delivery_work_ticks == 2


@pytest.mark.parametrize(
    "field,value",
    [
        ("movement_battery_cost", -1),
        ("movement_battery_cost", float("inf")),
        ("movement_battery_cost", float("nan")),
        ("working_battery_cost", -1),
        ("working_battery_cost", float("inf")),
        ("working_battery_cost", float("nan")),
    ],
)
def test_config_rejects_invalid_battery_costs(field, value):
    with pytest.raises(ValueError):
        SimulationConfig(**{field: value})


@pytest.mark.parametrize(
    "field,value",
    [
        ("search_work_ticks", 0),
        ("search_work_ticks", -1),
        ("search_work_ticks", 1.5),
        ("search_work_ticks", True),
        ("rescue_work_ticks", 0),
        ("rescue_work_ticks", -1),
        ("rescue_work_ticks", 1.5),
        ("supply_delivery_work_ticks", 0),
        ("supply_delivery_work_ticks", -1),
    ],
)
def test_config_rejects_invalid_work_ticks(field, value):
    with pytest.raises(ValueError):
        SimulationConfig(**{field: value})


def test_config_is_immutable():
    config = SimulationConfig()

    with pytest.raises(AttributeError):
        config.search_work_ticks = 10


def test_engine_initializes_with_defaults():
    world = DisasterWorld()

    engine = SimulationEngine(world)

    assert engine.world is world
    assert isinstance(engine.task_manager, TaskManager)
    assert isinstance(engine.config, SimulationConfig)
    assert engine.current_tick == 0
    assert engine.is_running is False


def test_engine_accepts_custom_task_manager():
    world = DisasterWorld()
    task_manager = TaskManager()

    engine = SimulationEngine(world, task_manager=task_manager)

    assert engine.task_manager is task_manager


def test_engine_accepts_custom_config():
    world = DisasterWorld()
    config = SimulationConfig(search_work_ticks=8)

    engine = SimulationEngine(world, config=config)

    assert engine.config is config
    assert engine.config.search_work_ticks == 8


def test_engine_rejects_invalid_world():
    with pytest.raises(TypeError):
        SimulationEngine(world="invalid")


def test_engine_rejects_invalid_task_manager():
    with pytest.raises(TypeError):
        SimulationEngine(DisasterWorld(), task_manager="invalid")


def test_engine_rejects_invalid_config():
    with pytest.raises(TypeError):
        SimulationEngine(DisasterWorld(), config="invalid")

from backend.app.agents.rescue_agent import RescueAgent


def create_agent(world, agent_id="drone-1", role="drone"):
    return RescueAgent(
        model=world,
        agent_id=agent_id,
        role=role,
    )


def test_engine_registers_agent():
    world = DisasterWorld()
    engine = SimulationEngine(world)
    agent = create_agent(world)

    engine.register_agent(agent)

    assert engine.get_agent("drone-1") is agent


def test_engine_rejects_invalid_agent_type():
    engine = SimulationEngine(DisasterWorld())

    with pytest.raises(TypeError):
        engine.register_agent("invalid")


def test_engine_rejects_agent_from_another_world():
    world = DisasterWorld()
    another_world = DisasterWorld()

    engine = SimulationEngine(world)
    agent = create_agent(another_world)

    with pytest.raises(ValueError):
        engine.register_agent(agent)


def test_engine_rejects_duplicate_registration():
    world = DisasterWorld()
    engine = SimulationEngine(world)
    agent = create_agent(world)

    engine.register_agent(agent)

    with pytest.raises(ValueError):
        engine.register_agent(agent)


def test_engine_lists_registered_agents():
    world = DisasterWorld()
    engine = SimulationEngine(world)

    first = create_agent(world, "drone-1")
    second = create_agent(world, "drone-2")

    engine.register_agent(first)
    engine.register_agent(second)

    assert engine.list_agents() == [first, second]


def test_engine_returns_empty_agent_list_initially():
    engine = SimulationEngine(DisasterWorld())

    assert engine.list_agents() == []


def test_engine_list_agents_returns_copy():
    world = DisasterWorld()
    engine = SimulationEngine(world)
    agent = create_agent(world)

    engine.register_agent(agent)

    agents = engine.list_agents()
    agents.clear()

    assert engine.list_agents() == [agent]


def test_engine_retrieves_agent_with_whitespace():
    world = DisasterWorld()
    engine = SimulationEngine(world)
    agent = create_agent(world)

    engine.register_agent(agent)

    assert engine.get_agent(" drone-1 ") is agent


@pytest.mark.parametrize(
    "agent_id",
    ["", "   ", None, 123],
)
def test_engine_rejects_invalid_agent_lookup(agent_id):
    engine = SimulationEngine(DisasterWorld())

    with pytest.raises(ValueError):
        engine.get_agent(agent_id)


def test_engine_rejects_unknown_agent_lookup():
    engine = SimulationEngine(DisasterWorld())

    with pytest.raises(ValueError):
        engine.get_agent("unknown-agent")
def create_task(task_id="task-1", location=(5, 5)):
    return Task(
        task_type=TaskType.SEARCH,
        location=location,
        task_id=task_id,
    )


def test_engine_registers_task():
    engine = SimulationEngine(DisasterWorld())
    task = create_task(location=(1, 1))

    engine.register_task(task)

    assert engine.task_manager.get_task(task.task_id) is task


def test_engine_rejects_invalid_task_type():
    engine = SimulationEngine(DisasterWorld())

    with pytest.raises(TypeError):
        engine.register_task("invalid")


@pytest.mark.parametrize(
    "location",
    [
        (20, 5),
        (5, 20),
        (25, 25),
    ],
)
def test_engine_rejects_task_outside_world(location):
    engine = SimulationEngine(DisasterWorld())
    task = create_task(location=location)

    with pytest.raises(ValueError):
        engine.register_task(task)


@pytest.mark.parametrize(
    "location",
    [
        (0, 0),
        (19, 19),
    ],
)
def test_engine_accepts_task_at_world_boundaries(location):
    engine = SimulationEngine(DisasterWorld())
    task = create_task(location=location)

    engine.register_task(task)

    assert engine.task_manager.get_task(task.task_id) is task


def test_engine_rejects_duplicate_task_registration():
    engine = SimulationEngine(DisasterWorld())

    first_task = create_task(task_id="duplicate-task")
    second_task = create_task(task_id="duplicate-task")

    engine.register_task(first_task)

    with pytest.raises(ValueError):
        engine.register_task(second_task)
from backend.app.coordination.task import TaskStatus


def test_step_allocates_task_and_moves_agent_one_cell():
    world = DisasterWorld(width=5, height=5)
    engine = SimulationEngine(world)

    agent = create_agent(
        world,
        agent_id="drone-1",
        role="drone",
    )
    agent.place_at(world.grid[(0, 0)])
    engine.register_agent(agent)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(2, 0),
        task_id="search-1",
    )
    engine.register_task(task)

    engine.step()

    assert engine.current_tick == 1
    assert task.status == TaskStatus.ASSIGNED
    assert task.assigned_agent_id == "drone-1"
    assert agent.cell is world.grid[(1, 0)]
    assert agent.status == "moving"
def test_agent_completes_search_task_after_required_work_ticks():
    world = DisasterWorld(width=5, height=5)
    config = SimulationConfig(search_work_ticks=2)
    engine = SimulationEngine(world, config=config)

    agent = create_agent(
        world,
        agent_id="drone-1",
        role="drone",
    )
    agent.place_at(world.grid[(0, 0)])
    engine.register_agent(agent)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(1, 0),
        task_id="search-complete-1",
    )
    engine.register_task(task)

    engine.step()

    assert agent.cell is world.grid[(1, 0)]
    assert task.status == TaskStatus.ASSIGNED
    assert agent.status == "moving"

    engine.step()

    assert task.status == TaskStatus.IN_PROGRESS
    assert agent.status == "working"

    engine.step()

    assert task.status == TaskStatus.COMPLETED
    assert agent.status == "idle"
    assert agent.battery == pytest.approx(98.0)
def test_agent_is_disabled_and_task_released_when_battery_is_insufficient():
    world = DisasterWorld(width=5, height=5)
    config = SimulationConfig(movement_battery_cost=1.0)
    engine = SimulationEngine(world, config=config)

    agent = create_agent(
        world,
        agent_id="drone-1",
        role="drone",
    )
    agent.battery = 0.5
    agent.place_at(world.grid[(0, 0)])
    engine.register_agent(agent)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(2, 0),
        task_id="battery-test-1",
    )
    engine.register_task(task)

    engine.step()

    assert agent.status == "disabled"
    assert agent.battery == 0.5
    assert task.status == TaskStatus.PENDING
    assert task.assigned_agent_id is None
def test_agent_starts_task_immediately_when_already_at_destination():
    world = DisasterWorld(width=5, height=5)
    config = SimulationConfig(search_work_ticks=1)
    engine = SimulationEngine(world, config=config)

    agent = create_agent(
        world,
        agent_id="drone-1",
        role="drone",
    )
    agent.place_at(world.grid[(2, 2)])
    engine.register_agent(agent)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(2, 2),
        task_id="search-same-location",
    )
    engine.register_task(task)

    engine.step()

    assert task.status == TaskStatus.COMPLETED
    assert agent.status == "idle"
    assert agent.cell is world.grid[(2, 2)]
def test_agent_is_disabled_when_battery_is_insufficient_for_work():
    world = DisasterWorld(width=5, height=5)
    config = SimulationConfig(
        movement_battery_cost=1.0,
        working_battery_cost=1.0,
        search_work_ticks=2,
    )
    engine = SimulationEngine(world, config=config)

    agent = create_agent(
        world,
        agent_id="drone-1",
        role="drone",
    )
    agent.battery = 1.5
    agent.place_at(world.grid[(0, 0)])
    engine.register_agent(agent)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(1, 0),
        task_id="working-battery-test",
    )
    engine.register_task(task)

    engine.step()

    assert agent.battery == pytest.approx(0.5)
    assert task.status == TaskStatus.ASSIGNED

    engine.step()

    assert agent.status == "disabled"
    assert agent.battery == pytest.approx(0.5)
    assert task.status == TaskStatus.PENDING
    assert task.assigned_agent_id is None
def test_engine_start_and_pause():
    engine = SimulationEngine(DisasterWorld())

    engine.start()

    assert engine.is_running is True

    engine.pause()

    assert engine.is_running is False


def test_engine_reset_clears_simulation_state_and_preserves_terrain():
    world = DisasterWorld(width=5, height=5)
    world.set_terrain(2, 3, 2)

    engine = SimulationEngine(world)

    agent = create_agent(world)
    agent.place_at(world.grid[(0, 0)])
    engine.register_agent(agent)

    task = create_task(location=(1, 1))
    engine.register_task(task)

    engine.current_tick = 10
    engine.is_running = True

    engine.reset()

    assert engine.current_tick == 0
    assert engine.is_running is False
    assert engine.list_agents() == []
    assert engine.task_manager.list_tasks() == []
    assert world.get_terrain(2, 3).value == 2
    assert world.width == 5
    assert world.height == 5
    assert len(world.agents) == 0
    assert engine._agent_energy_spent == {}


def test_engine_records_task_lifecycle_timestamps_and_energy():
    world = DisasterWorld(width=5, height=5)
    config = SimulationConfig(
        movement_battery_cost=1.0,
        working_battery_cost=0.5,
        search_work_ticks=2,
    )
    engine = SimulationEngine(world, config=config)

    agent = create_agent(world, agent_id="drone-1", role="drone")
    agent.place_at(world.grid[(0, 0)])
    engine.register_agent(agent)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(1, 0),
        task_id="meta-task-1",
    )
    engine.register_task(task)
    assert task.created_tick == 0

    engine.step()  # tick 1: assign + move
    assert task.assigned_tick == 1
    assert task.started_tick is None
    assert task.energy_spent == pytest.approx(1.0)
    assert engine._agent_energy_spent["drone-1"] == pytest.approx(1.0)

    engine.step()  # tick 2: start + work tick 1
    assert task.started_tick == 2
    assert task.completed_tick is None
    assert task.energy_spent == pytest.approx(1.5)

    engine.step()  # tick 3: work tick 2 + complete
    assert task.completed_tick == 3
    assert task.energy_spent == pytest.approx(2.0)
    assert engine._agent_energy_spent["drone-1"] == pytest.approx(2.0)


def test_engine_preserves_explicit_created_tick():
    engine = SimulationEngine(DisasterWorld(width=5, height=5))
    engine.current_tick = 5
    task = Task(
        task_type=TaskType.SEARCH,
        location=(1, 1),
        task_id="explicit-created",
        created_tick=2,
    )
    engine.register_task(task)
    assert task.created_tick == 2


def test_engine_insufficient_battery_does_not_record_energy():
    world = DisasterWorld(width=5, height=5)
    config = SimulationConfig(movement_battery_cost=1.0)
    engine = SimulationEngine(world, config=config)

    agent = create_agent(world, agent_id="drone-1", role="drone")
    agent.battery = 0.5
    agent.place_at(world.grid[(0, 0)])
    engine.register_agent(agent)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(2, 0),
        task_id="no-energy-test",
    )
    engine.register_task(task)

    engine.step()

    assert agent.status == "disabled"
    assert task.assigned_tick is None
    assert task.started_tick is None
    assert task.energy_spent == 0.0
    assert engine._agent_energy_spent.get("drone-1", 0.0) == 0.0


def test_engine_reassignment_preserves_cumulative_task_energy():
    world = DisasterWorld(width=5, height=5)
    config = SimulationConfig(
        movement_battery_cost=1.0,
        working_battery_cost=1.0,
        search_work_ticks=2,
    )
    engine = SimulationEngine(world, config=config)

    first = create_agent(world, agent_id="drone-1", role="drone")
    first.battery = 1.5
    first.place_at(world.grid[(0, 0)])
    engine.register_agent(first)

    second = create_agent(world, agent_id="drone-2", role="drone")
    second.battery = 10.0
    second.place_at(world.grid[(4, 1)])
    engine.register_agent(second)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(2, 0),
        task_id="reassign-energy",
    )
    engine.register_task(task)

    engine.step()  # tick 1: drone-1 moves to (1,0), spends 1.0 (0.5 left)
    assert task.assigned_agent_id == "drone-1"
    assert task.energy_spent == pytest.approx(1.0)

    engine.step()  # tick 2: drone-1 fails movement cost and releases task
    assert first.status == "disabled"
    assert task.status == TaskStatus.PENDING
    assert task.assigned_tick is None
    assert task.energy_spent == pytest.approx(1.0)

    engine.step()  # tick 3: drone-2 picks up task and moves toward (2,0)
    assert task.assigned_agent_id == "drone-2"
    assert task.assigned_tick == 3
    assert task.energy_spent == pytest.approx(2.0)
    assert engine._agent_energy_spent["drone-1"] == pytest.approx(1.0)
    assert engine._agent_energy_spent["drone-2"] == pytest.approx(1.0)


def test_engine_uses_injected_allocator_factory_and_rebinds_on_reset():
    seen_managers = []
    calls = []

    class RecordingAllocator:
        def __init__(self, manager: TaskManager) -> None:
            self.manager = manager

        def allocate(self, agents):
            calls.append((self.manager, len(agents)))
            return []

    def factory(manager: TaskManager) -> RecordingAllocator:
        seen_managers.append(manager)
        return RecordingAllocator(manager)

    world = DisasterWorld(width=5, height=5)
    initial_manager = TaskManager()
    engine = SimulationEngine(
        world,
        task_manager=initial_manager,
        allocator_factory=factory,
    )

    assert seen_managers == [initial_manager]

    engine.step()
    assert calls == [(initial_manager, 0)]

    engine.reset()

    assert len(seen_managers) == 2
    assert seen_managers[1] is engine.task_manager
    assert seen_managers[1] is not initial_manager

    engine.step()
    assert calls[-1] == (engine.task_manager, 0)


def test_engine_rejects_non_callable_allocator_factory():
    with pytest.raises(TypeError):
        SimulationEngine(DisasterWorld(), allocator_factory="not-callable")


def test_engine_default_allocator_remains_centralized():
    world = DisasterWorld(width=5, height=5)
    engine = SimulationEngine(world)

    agent = create_agent(world, agent_id="drone-1", role="drone")
    agent.place_at(world.grid[(0, 0)])
    engine.register_agent(agent)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(2, 0),
        task_id="default-alloc-task",
    )
    engine.register_task(task)

    engine.step()

    assert task.assigned_agent_id == "drone-1"
    assert task.assigned_tick == 1
