
from dataclasses import dataclass
from math import isfinite

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.coordination.task import Task
from backend.app.coordination.task_manager import TaskManager
from backend.app.simulation.world import DisasterWorld


@dataclass(frozen=True, slots=True)
class SimulationConfig:
    """Validated configuration for a SwarmOS simulation."""

    movement_battery_cost: float = 1.0
    working_battery_cost: float = 0.5

    search_work_ticks: int = 3
    rescue_work_ticks: int = 5
    supply_delivery_work_ticks: int = 3

    def __post_init__(self) -> None:
        for name, value in (
            ("movement_battery_cost", self.movement_battery_cost),
            ("working_battery_cost", self.working_battery_cost),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or value < 0
            ):
                raise ValueError(
                    f"{name} must be a finite, non-negative number."
                )

        for name, value in (
            ("search_work_ticks", self.search_work_ticks),
            ("rescue_work_ticks", self.rescue_work_ticks),
            ("supply_delivery_work_ticks", self.supply_delivery_work_ticks),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value <= 0
            ):
                raise ValueError(
                    f"{name} must be a positive integer."
                )


class SimulationEngine:
    """Coordinates the state and lifecycle of a SwarmOS simulation."""

    def __init__(
        self,
        world: DisasterWorld,
        task_manager: TaskManager | None = None,
        config: SimulationConfig | None = None,
    ) -> None:
        if not isinstance(world, DisasterWorld):
            raise TypeError("world must be a DisasterWorld instance.")

        if task_manager is not None and not isinstance(
            task_manager, TaskManager
        ):
            raise TypeError("task_manager must be a TaskManager instance.")

        if config is not None and not isinstance(config, SimulationConfig):
            raise TypeError("config must be a SimulationConfig instance.")

        self.world = world
        self.task_manager = task_manager or TaskManager()
        self.config = config or SimulationConfig()

        self.current_tick = 0
        self.is_running = False

        self._agents: dict[str, RescueAgent] = {}

    def register_agent(self, agent: RescueAgent) -> None:
        """Register an existing agent with this simulation engine."""

        if not isinstance(agent, RescueAgent):
            raise TypeError("agent must be a RescueAgent instance.")

        if agent.model is not self.world:
            raise ValueError(
                "Agent must belong to this simulation's world."
            )

        if agent.agent_id in self._agents:
            raise ValueError(
                f"Agent '{agent.agent_id}' is already registered."
            )

        self._agents[agent.agent_id] = agent

    def get_agent(self, agent_id: str) -> RescueAgent:
        """Retrieve a registered agent by its ID."""

        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")

        normalized_id = agent_id.strip()

        try:
            return self._agents[normalized_id]
        except KeyError:
            raise ValueError(
                f"Agent '{normalized_id}' is not registered."
            ) from None

    def list_agents(self) -> list[RescueAgent]:
        """Return a copy of all registered agents."""

        return list(self._agents.values())

    def register_task(self, task: Task) -> None:
        """Register a task after validating its world coordinates."""

        if not isinstance(task, Task):
            raise TypeError("task must be a Task instance.")

        x, y = task.location

        if not (
            0 <= x < self.world.width
            and 0 <= y < self.world.height
        ):
            raise ValueError(
                "Task location is outside the simulation world."
            )

        self.task_manager.register_task(task)

from dataclasses import dataclass
from math import isfinite

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.algorithms.movement import move_agent
from backend.app.algorithms.pathfinding import find_path
from backend.app.coordination.centralized import CentralizedAllocator
from backend.app.coordination.task import Task, TaskStatus, TaskType
from backend.app.coordination.task_manager import TaskManager
from backend.app.simulation.world import DisasterWorld


@dataclass(frozen=True, slots=True)
class SimulationConfig:
    """Validated configuration for a SwarmOS simulation."""

    movement_battery_cost: float = 1.0
    working_battery_cost: float = 0.5

    search_work_ticks: int = 3
    rescue_work_ticks: int = 5
    supply_delivery_work_ticks: int = 3

    def __post_init__(self) -> None:
        for name, value in (
            ("movement_battery_cost", self.movement_battery_cost),
            ("working_battery_cost", self.working_battery_cost),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or value < 0
            ):
                raise ValueError(
                    f"{name} must be a finite, non-negative number."
                )

        for name, value in (
            ("search_work_ticks", self.search_work_ticks),
            ("rescue_work_ticks", self.rescue_work_ticks),
            ("supply_delivery_work_ticks", self.supply_delivery_work_ticks),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value <= 0
            ):
                raise ValueError(
                    f"{name} must be a positive integer."
                )


class SimulationEngine:
    """Coordinates the state and lifecycle of a SwarmOS simulation."""

    def __init__(
        self,
        world: DisasterWorld,
        task_manager: TaskManager | None = None,
        config: SimulationConfig | None = None,
    ) -> None:
        if not isinstance(world, DisasterWorld):
            raise TypeError("world must be a DisasterWorld instance.")

        if task_manager is not None and not isinstance(
            task_manager, TaskManager
        ):
            raise TypeError("task_manager must be a TaskManager instance.")

        if config is not None and not isinstance(config, SimulationConfig):
            raise TypeError("config must be a SimulationConfig instance.")

        self.world = world
        self.task_manager = (
            task_manager if task_manager is not None else TaskManager()
        )
        self.config = config if config is not None else SimulationConfig()

        self.current_tick = 0
        self.is_running = False

        self._agents: dict[str, RescueAgent] = {}
        self._task_work_remaining: dict[str, int] = {}

        self._allocator = CentralizedAllocator(self.task_manager)

    def register_agent(self, agent: RescueAgent) -> None:
        """Register an existing agent with this simulation engine."""

        if not isinstance(agent, RescueAgent):
            raise TypeError("agent must be a RescueAgent instance.")

        if agent.model is not self.world:
            raise ValueError(
                "Agent must belong to this simulation's world."
            )

        if agent.agent_id in self._agents:
            raise ValueError(
                f"Agent '{agent.agent_id}' is already registered."
            )

        self._agents[agent.agent_id] = agent

    def get_agent(self, agent_id: str) -> RescueAgent:
        """Retrieve a registered agent by its ID."""

        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")

        normalized_id = agent_id.strip()

        try:
            return self._agents[normalized_id]
        except KeyError:
            raise ValueError(
                f"Agent '{normalized_id}' is not registered."
            ) from None

    def list_agents(self) -> list[RescueAgent]:
        """Return a copy of all registered agents."""

        return list(self._agents.values())

    def register_task(self, task: Task) -> None:
        """Register a task after validating its world coordinates."""

        if not isinstance(task, Task):
            raise TypeError("task must be a Task instance.")

        x, y = task.location

        if not (
            0 <= x < self.world.width
            and 0 <= y < self.world.height
        ):
            raise ValueError(
                "Task location is outside the simulation world."
            )

        self.task_manager.register_task(task)

    def _work_ticks_for_task(self, task: Task) -> int:
        """Return the configured duration for a task type."""

        durations = {
            TaskType.SEARCH: self.config.search_work_ticks,
            TaskType.RESCUE: self.config.rescue_work_ticks,
            TaskType.SUPPLY_DELIVERY: (
                self.config.supply_delivery_work_ticks
            ),
        }

        return durations[task.task_type]

    def _disable_agent(self, agent: RescueAgent) -> None:
        """Disable an agent and release its unfinished tasks."""

        agent.status = "disabled"

        released_tasks = self.task_manager.release_agent_tasks(
            agent.agent_id
        )

        for task in released_tasks:
            self._task_work_remaining.pop(task.task_id, None)

    def _process_agent(self, agent: RescueAgent) -> None:
        """Advance one agent by at most one simulation action."""

        if agent.status == "disabled":
            self._disable_agent(agent)
            return

        active_tasks = [
            task
            for task in self.task_manager.get_agent_tasks(agent.agent_id)
            if task.status in (
                TaskStatus.ASSIGNED,
                TaskStatus.IN_PROGRESS,
            )
        ]

        if not active_tasks:
            return

        task = active_tasks[0]

        if agent.battery <= 0:
            self._disable_agent(agent)
            return

        goal_cell = self.world.grid[task.location]

        if task.status == TaskStatus.ASSIGNED:
            path = find_path(agent, goal_cell)

            if path is None:
                return

            if path:
                if agent.battery < self.config.movement_battery_cost:
                    self._disable_agent(agent)
                    return

                moved = move_agent(agent, path[0])

                if not moved:
                    return

                agent.battery = max(
                    0.0,
                    agent.battery - self.config.movement_battery_cost,
                )
                agent.status = "moving"

                return

            task.start()
            agent.status = "working"
            self._task_work_remaining[task.task_id] = (
                self._work_ticks_for_task(task)
            )

        if task.status == TaskStatus.IN_PROGRESS:
            if agent.battery < self.config.working_battery_cost:
                self._disable_agent(agent)
                return

            agent.status = "working"

            agent.battery = max(
                0.0,
                agent.battery - self.config.working_battery_cost,
            )

            remaining = self._task_work_remaining.get(
                task.task_id,
                self._work_ticks_for_task(task),
            )
            remaining -= 1

            self._task_work_remaining[task.task_id] = remaining

            if remaining == 0:
                task.complete()
                agent.status = "idle"
                self._task_work_remaining.pop(task.task_id, None)

    def step(self) -> None:
        """Advance the simulation by exactly one tick."""

        self.current_tick += 1

        self._allocator.allocate(self.list_agents())

        for agent in sorted(
            self._agents.values(),
            key=lambda item: item.agent_id,
        ):
            self._process_agent(agent)
