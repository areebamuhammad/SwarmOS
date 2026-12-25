from dataclasses import dataclass, field
from enum import Enum
from math import isfinite

from backend.app.agents.rescue_agent import AgentRole, RescueAgent
from backend.app.analytics.metrics import SimulationMetrics, compute_metrics
from backend.app.communication.message_bus import MessageBus
from backend.app.communication.network import CommunicationNetwork
from backend.app.coordination.centralized import CentralizedAllocator
from backend.app.coordination.decentralized import DecentralizedAllocator
from backend.app.coordination.message_driven_adapter import (
    MessageDrivenAllocatorAdapter,
)
from backend.app.coordination.task import Task, TaskPriority, TaskStatus, TaskType
from backend.app.coordination.task_manager import TaskManager
from backend.app.simulation.engine import SimulationConfig, SimulationEngine
from backend.app.simulation.state import SimulationSnapshot
from backend.app.simulation.world import DisasterWorld, TerrainType


VALID_AGENT_ROLES: frozenset[str] = frozenset({
    "drone",
    "rescue_robot",
    "supply_unit",
})

TERMINAL_TASK_STATUSES: frozenset[str] = frozenset({
    TaskStatus.COMPLETED.value,
    TaskStatus.FAILED.value,
    TaskStatus.CANCELLED.value,
})


def _validate_non_empty_str(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _validate_non_negative_int(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer.")
    return value


def _validate_positive_int(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _validate_coordinate(
    coord: tuple[int, int],
    name: str,
) -> tuple[int, int]:
    if (
        not isinstance(coord, tuple)
        or len(coord) != 2
        or any(
            isinstance(v, bool) or not isinstance(v, int) or v < 0
            for v in coord
        )
    ):
        raise ValueError(f"{name} must contain two non-negative integers.")
    return coord


def _validate_bounded_float(
    value: float,
    name: str,
    low: float,
    high: float,
) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
        or not (low <= value <= high)
    ):
        raise ValueError(f"{name} must be a finite number between {low} and {high}.")
    return float(value)


class AllocationStrategy(str, Enum):
    """Allocation strategies evaluated by ExperimentRunner.

    Note: DECENTRALIZED uses proposal-based decentralized allocation and
    MESSAGE_DRIVEN uses message-passing rounds over CommunicationNetwork and
    MessageBus. Neither claims full decentralized consensus.
    """

    CENTRALIZED = "centralized"
    DECENTRALIZED = "decentralized"
    MESSAGE_DRIVEN = "message_driven"


@dataclass(frozen=True, slots=True)
class AgentSpec:
    """Declarative specification for a RescueAgent in an experiment scenario."""

    agent_id: str
    role: AgentRole
    position: tuple[int, int]
    battery: float = 100.0
    health: float = 100.0

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "agent_id",
            _validate_non_empty_str(self.agent_id, "agent_id"),
        )
        if not isinstance(self.role, str) or self.role not in VALID_AGENT_ROLES:
            raise ValueError(f"Invalid agent role: '{self.role}'.")
        _validate_coordinate(self.position, "position")
        object.__setattr__(
            self,
            "battery",
            _validate_bounded_float(self.battery, "battery", 0.0, 100.0),
        )
        object.__setattr__(
            self,
            "health",
            _validate_bounded_float(self.health, "health", 0.0, 100.0),
        )


@dataclass(frozen=True, slots=True)
class TaskSpec:
    """Declarative specification for a Task in an experiment scenario."""

    task_id: str
    task_type: TaskType
    location: tuple[int, int]
    priority: TaskPriority = TaskPriority.MEDIUM
    created_tick: int = 0
    deadline_tick: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "task_id",
            _validate_non_empty_str(self.task_id, "task_id"),
        )
        if not isinstance(self.task_type, TaskType):
            raise ValueError("task_type must be a TaskType instance.")
        if not isinstance(self.priority, TaskPriority):
            raise ValueError("priority must be a TaskPriority instance.")
        _validate_coordinate(self.location, "location")
        _validate_non_negative_int(self.created_tick, "created_tick")
        if self.deadline_tick is not None:
            _validate_non_negative_int(self.deadline_tick, "deadline_tick")
            if self.deadline_tick < self.created_tick:
                raise ValueError(
                    "deadline_tick must be greater than or equal to created_tick."
                )


@dataclass(frozen=True, slots=True)
class NetworkSpec:
    """Latency and reliability parameters for message-driven evaluation."""

    latency: float = 1.0
    reliability: float = 1.0

    def __post_init__(self) -> None:
        if (
            isinstance(self.latency, bool)
            or not isinstance(self.latency, (int, float))
            or not isfinite(self.latency)
            or self.latency < 0
        ):
            raise ValueError("latency must be a finite non-negative number.")
        object.__setattr__(self, "latency", float(self.latency))
        object.__setattr__(
            self,
            "reliability",
            _validate_bounded_float(self.reliability, "reliability", 0.0, 1.0),
        )


@dataclass(frozen=True, slots=True)
class ExperimentScenario:
    """Immutable, reproducible scenario configuration for evaluation trials."""

    name: str
    world_width: int = 20
    world_height: int = 20
    world_seed: int = 42
    network_seed: int = 42
    max_ticks: int = 100
    agents: tuple[AgentSpec, ...] = ()
    tasks: tuple[TaskSpec, ...] = ()
    terrain: tuple[tuple[int, int, TerrainType], ...] = ()
    network: NetworkSpec = field(default_factory=NetworkSpec)
    simulation_config: SimulationConfig = field(
        default_factory=SimulationConfig
    )

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "name",
            _validate_non_empty_str(self.name, "name"),
        )
        _validate_positive_int(self.world_width, "world_width")
        _validate_positive_int(self.world_height, "world_height")
        _validate_positive_int(self.max_ticks, "max_ticks")

        for seed_name, seed_value in (
            ("world_seed", self.world_seed),
            ("network_seed", self.network_seed),
        ):
            if isinstance(seed_value, bool) or not isinstance(seed_value, int):
                raise ValueError(f"{seed_name} must be an integer.")

        if not isinstance(self.network, NetworkSpec):
            raise TypeError("network must be a NetworkSpec instance.")
        if not isinstance(self.simulation_config, SimulationConfig):
            raise TypeError(
                "simulation_config must be a SimulationConfig instance."
            )

        if not isinstance(self.agents, tuple):
            raise TypeError("agents must be a tuple of AgentSpec instances.")
        if not isinstance(self.tasks, tuple):
            raise TypeError("tasks must be a tuple of TaskSpec instances.")
        if not isinstance(self.terrain, tuple):
            raise TypeError(
                "terrain must be a tuple of (x, y, TerrainType) tuples."
            )

        agent_ids: set[str] = set()
        agent_positions: set[tuple[int, int]] = set()
        for agent in self.agents:
            if not isinstance(agent, AgentSpec):
                raise TypeError("All agents must be AgentSpec instances.")
            if agent.agent_id in agent_ids:
                raise ValueError(f"Duplicate agent_id: '{agent.agent_id}'.")
            x, y = agent.position
            if not (0 <= x < self.world_width and 0 <= y < self.world_height):
                raise ValueError(
                    f"Agent '{agent.agent_id}' position {agent.position} "
                    "is outside the world."
                )
            if agent.position in agent_positions:
                raise ValueError(
                    f"Duplicate starting position {agent.position}."
                )
            agent_ids.add(agent.agent_id)
            agent_positions.add(agent.position)

        task_ids: set[str] = set()
        for task in self.tasks:
            if not isinstance(task, TaskSpec):
                raise TypeError("All tasks must be TaskSpec instances.")
            if task.task_id in task_ids:
                raise ValueError(f"Duplicate task_id: '{task.task_id}'.")
            x, y = task.location
            if not (0 <= x < self.world_width and 0 <= y < self.world_height):
                raise ValueError(
                    f"Task '{task.task_id}' location {task.location} "
                    "is outside the world."
                )
            task_ids.add(task.task_id)

        for entry in self.terrain:
            if not isinstance(entry, tuple) or len(entry) != 3:
                raise ValueError(
                    "Each terrain entry must be a (x, y, TerrainType) tuple."
                )
            x, y, terrain_type = entry
            _validate_coordinate((x, y), "terrain coordinate")
            if not (0 <= x < self.world_width and 0 <= y < self.world_height):
                raise ValueError(
                    f"Terrain coordinate ({x}, {y}) is outside the world."
                )
            if not isinstance(terrain_type, TerrainType):
                raise ValueError("Terrain type must be a TerrainType instance.")


@dataclass(frozen=True, slots=True)
class TrialResult:
    """Immutable outcome of a single evaluation trial."""

    scenario_name: str
    strategy: AllocationStrategy
    world_seed: int
    network_seed: int
    ticks_executed: int
    all_tasks_terminal: bool
    reached_max_ticks: bool
    final_snapshot: SimulationSnapshot
    metrics: SimulationMetrics


def _build_full_mesh_network(
    agent_ids: tuple[str, ...],
    network_spec: NetworkSpec,
) -> CommunicationNetwork:
    """Register agents and connect every unique pair with configured links."""
    network = CommunicationNetwork()
    for agent_id in agent_ids:
        network.add_agent(agent_id)

    for i, agent_a in enumerate(agent_ids):
        for agent_b in agent_ids[i + 1 :]:
            network.add_link(
                agent_a,
                agent_b,
                latency=network_spec.latency,
                reliability=network_spec.reliability,
            )

    return network


class ExperimentRunner:
    """Runs reproducible evaluation trials using SimulationEngine."""

    def run_trial(
        self,
        scenario: ExperimentScenario,
        strategy: AllocationStrategy,
    ) -> TrialResult:
        """Execute one isolated trial for a scenario and allocation strategy."""
        if not isinstance(scenario, ExperimentScenario):
            raise TypeError("scenario must be an ExperimentScenario instance.")
        if not isinstance(strategy, AllocationStrategy):
            raise ValueError(
                f"Invalid allocation strategy: {strategy!r}."
            )

        world = DisasterWorld(
            width=scenario.world_width,
            height=scenario.world_height,
            rng=scenario.world_seed,
        )
        for x, y, terrain_type in scenario.terrain:
            world.set_terrain(x, y, terrain_type)

        task_manager = TaskManager()
        message_bus: MessageBus | None = None

        if strategy == AllocationStrategy.MESSAGE_DRIVEN:
            agent_ids = tuple(spec.agent_id for spec in scenario.agents)
            network = _build_full_mesh_network(agent_ids, scenario.network)
            message_bus = MessageBus(
                network=network,
                seed=scenario.network_seed,
            )

            def allocator_factory(tm: TaskManager):
                return MessageDrivenAllocatorAdapter(tm, message_bus)

        elif strategy == AllocationStrategy.CENTRALIZED:
            def allocator_factory(tm: TaskManager):
                return CentralizedAllocator(tm)

        else:
            def allocator_factory(tm: TaskManager):
                return DecentralizedAllocator(tm)

        engine = SimulationEngine(
            world=world,
            task_manager=task_manager,
            config=scenario.simulation_config,
            allocator_factory=allocator_factory,
        )

        for spec in scenario.agents:
            agent = RescueAgent(
                model=world,
                agent_id=spec.agent_id,
                role=spec.role,
                battery=spec.battery,
                health=spec.health,
            )
            agent.place_at(world.grid[spec.position])
            engine.register_agent(agent)

        for spec in scenario.tasks:
            task = Task(
                task_type=spec.task_type,
                location=spec.location,
                priority=spec.priority,
                task_id=spec.task_id,
                created_tick=spec.created_tick,
                deadline_tick=spec.deadline_tick,
            )
            engine.register_task(task)

        engine.start()

        all_tasks_terminal = all(
            task.status.value in TERMINAL_TASK_STATUSES
            for task in task_manager.list_tasks()
        )

        while not all_tasks_terminal and engine.current_tick < scenario.max_ticks:
            engine.step()
            all_tasks_terminal = all(
                task.status.value in TERMINAL_TASK_STATUSES
                for task in task_manager.list_tasks()
            )

        engine.pause()

        final_snapshot = engine.get_snapshot()
        ticks_executed = engine.current_tick
        reached_max_ticks = ticks_executed == scenario.max_ticks

        if message_bus is not None:
            metrics = compute_metrics(
                final_snapshot,
                messages_delivered=message_bus.delivered_count,
                packet_loss_count=message_bus.packet_loss_count,
            )
        else:
            metrics = compute_metrics(final_snapshot)

        return TrialResult(
            scenario_name=scenario.name,
            strategy=strategy,
            world_seed=scenario.world_seed,
            network_seed=scenario.network_seed,
            ticks_executed=ticks_executed,
            all_tasks_terminal=all_tasks_terminal,
            reached_max_ticks=reached_max_ticks,
            final_snapshot=final_snapshot,
            metrics=metrics,
        )

    def run_scenario(
        self,
        scenario: ExperimentScenario,
        strategies: tuple[AllocationStrategy, ...] = (
            AllocationStrategy.CENTRALIZED,
            AllocationStrategy.DECENTRALIZED,
            AllocationStrategy.MESSAGE_DRIVEN,
        ),
    ) -> list[TrialResult]:
        """Run a scenario across the requested allocation strategies."""
        if not isinstance(scenario, ExperimentScenario):
            raise TypeError("scenario must be an ExperimentScenario instance.")

        if not isinstance(strategies, (tuple, list)):
            raise TypeError("strategies must be a tuple or list.")

        seen: set[AllocationStrategy] = set()
        validated_strategies: list[AllocationStrategy] = []
        for strategy in strategies:
            if not isinstance(strategy, AllocationStrategy):
                raise ValueError(
                    f"Invalid allocation strategy: {strategy!r}."
                )
            if strategy in seen:
                raise ValueError(
                    f"Duplicate allocation strategy: '{strategy.value}'."
                )
            seen.add(strategy)
            validated_strategies.append(strategy)

        return [
            self.run_trial(scenario, strategy)
            for strategy in validated_strategies
        ]
