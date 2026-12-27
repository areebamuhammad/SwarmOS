
from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from typing import Protocol

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.algorithms.movement import move_agent
from backend.app.algorithms.pathfinding import find_path
from backend.app.coordination.centralized import CentralizedAllocator
from backend.app.coordination.task import Task, TaskStatus, TaskType
from backend.app.coordination.task_manager import TaskManager
from backend.app.simulation.state import (
    AgentSnapshot,
    SimulationSnapshot,
    TaskSnapshot,
)
from backend.app.simulation.world import DisasterWorld


class TaskAllocator(Protocol):
    """Protocol for task allocators compatible with SimulationEngine."""

    def allocate(
        self,
        agents: list[RescueAgent],
    ) -> list[tuple[str, str]]:
        ...


class CommunicationLifecycle(Protocol):
    """Protocol for managing live communication resources."""

    def register_agent(self, agent_id: str) -> None:
        ...

    def reset(self) -> None:
        ...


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
        allocator_factory: (
            Callable[[TaskManager], TaskAllocator] | None
        ) = None,
        communication_lifecycle: (
            CommunicationLifecycle | None
        ) = None,
    ) -> None:
        if not isinstance(world, DisasterWorld):
            raise TypeError("world must be a DisasterWorld instance.")

        if task_manager is not None and not isinstance(
            task_manager, TaskManager
        ):
            raise TypeError("task_manager must be a TaskManager instance.")

        if config is not None and not isinstance(config, SimulationConfig):
            raise TypeError("config must be a SimulationConfig instance.")

        if allocator_factory is not None and not callable(allocator_factory):
            raise TypeError("allocator_factory must be callable or None.")

        if communication_lifecycle is not None and (
            not callable(
                getattr(communication_lifecycle, "register_agent", None)
            )
            or not callable(
                getattr(communication_lifecycle, "reset", None)
            )
        ):
            raise TypeError(
                "communication_lifecycle must provide "
                "register_agent() and reset()."
            )

        self.world = world
        self.task_manager = (
            task_manager if task_manager is not None else TaskManager()
        )
        self.config = config if config is not None else SimulationConfig()

        self.current_tick = 0
        self.is_running = False

        self._agents: dict[str, RescueAgent] = {}
        self._task_work_remaining: dict[str, int] = {}
        self._agent_energy_spent: dict[str, float] = {}

        self._allocator_factory = allocator_factory
        self._communication_lifecycle = communication_lifecycle

        self._allocator = (
            allocator_factory(self.task_manager)
            if allocator_factory is not None
            else CentralizedAllocator(self.task_manager)
        )

    def start(self) -> None:
        """Mark the simulation as running."""

        self.is_running = True

    def pause(self) -> None:
        """Pause simulation playback."""

        self.is_running = False

    def reset(self) -> None:
        """Remove agents and tasks while preserving world terrain."""

        for agent in list(self._agents.values()):
            agent.remove()

        self._agents.clear()
        self._task_work_remaining.clear()
        self._agent_energy_spent.clear()

        if self._communication_lifecycle is not None:
            self._communication_lifecycle.reset()

        self.task_manager = TaskManager()

        self._allocator = (
            self._allocator_factory(self.task_manager)
            if self._allocator_factory is not None
            else CentralizedAllocator(self.task_manager)
        )

        self.current_tick = 0
        self.is_running = False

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

        if self._communication_lifecycle is not None:
            self._communication_lifecycle.register_agent(agent.agent_id)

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

        if task.created_tick is None:
            task.created_tick = self.current_tick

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
            agent.agent_id,
            tick=self.current_tick,
        )

        for task in released_tasks:
            self._task_work_remaining.pop(task.task_id, None)

    def _consume_battery(
        self,
        agent: RescueAgent,
        task: Task,
        cost: float,
    ) -> float:
        """Deduct battery and record actual energy consumed."""

        before = agent.battery
        after = max(0.0, before - cost)
        delta = before - after

        agent.battery = after

        self._agent_energy_spent[agent.agent_id] = (
            self._agent_energy_spent.get(agent.agent_id, 0.0) + delta
        )

        task.energy_spent += delta

        return delta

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

                self._consume_battery(
                    agent,
                    task,
                    self.config.movement_battery_cost,
                )

                agent.status = "moving"
                return

            task.start(tick=self.current_tick)
            agent.status = "working"

            self._task_work_remaining[task.task_id] = (
                self._work_ticks_for_task(task)
            )

        if task.status == TaskStatus.IN_PROGRESS:
            if agent.battery < self.config.working_battery_cost:
                self._disable_agent(agent)
                return

            agent.status = "working"

            self._consume_battery(
                agent,
                task,
                self.config.working_battery_cost,
            )

            remaining = self._task_work_remaining.get(
                task.task_id,
                self._work_ticks_for_task(task),
            )

            remaining -= 1
            self._task_work_remaining[task.task_id] = remaining

            if remaining == 0:
                task.complete(tick=self.current_tick)
                agent.status = "idle"
                self._task_work_remaining.pop(task.task_id, None)

    def step(self) -> None:
        """Advance the simulation by exactly one tick."""

        self.current_tick += 1

        for task_id, _ in self._allocator.allocate(self.list_agents()):
            assigned_task = self.task_manager.get_task(task_id)

            if (
                assigned_task is not None
                and assigned_task.assigned_tick is None
            ):
                assigned_task.assigned_tick = self.current_tick

        for agent in sorted(
            self._agents.values(),
            key=lambda item: item.agent_id,
        ):
            self._process_agent(agent)

    def get_snapshot(self) -> SimulationSnapshot:
        """Return an immutable snapshot of the current simulation state."""

        agents = tuple(
            AgentSnapshot(
                agent_id=agent.agent_id,
                role=agent.role,
                status=agent.status,
                battery=agent.battery,
                health=agent.health,
                position=(
                    agent.cell.coordinate
                    if agent.cell is not None
                    else None
                ),
                energy_spent=self._agent_energy_spent.get(
                    agent.agent_id,
                    0.0,
                ),
            )
            for agent in sorted(
                self._agents.values(),
                key=lambda item: item.agent_id,
            )
        )

        tasks = tuple(
            TaskSnapshot(
                task_id=task.task_id,
                task_type=task.task_type.value,
                priority=task.priority.value,
                status=task.status.value,
                location=task.location,
                assigned_agent_id=task.assigned_agent_id,
                created_tick=task.created_tick,
                deadline_tick=task.deadline_tick,
                assigned_tick=task.assigned_tick,
                started_tick=task.started_tick,
                completed_tick=task.completed_tick,
                failed_tick=task.failed_tick,
                cancelled_tick=task.cancelled_tick,
                energy_spent=task.energy_spent,
            )
            for task in sorted(
                self.task_manager.list_tasks(),
                key=lambda item: item.task_id,
            )
        )

        return SimulationSnapshot(
            tick=self.current_tick,
            is_running=self.is_running,
            agents=agents,
            tasks=tasks,
        )
