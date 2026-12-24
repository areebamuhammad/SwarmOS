
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AgentSnapshot:
    """Immutable snapshot of an agent's observable state."""

    agent_id: str
    role: str
    status: str
    battery: float
    health: float
    position: tuple[int, int] | None
    energy_spent: float = 0.0


@dataclass(frozen=True, slots=True)
class TaskSnapshot:
    """Immutable snapshot of a task's observable state."""

    task_id: str
    task_type: str
    priority: int
    status: str
    location: tuple[int, int]
    assigned_agent_id: str | None
    created_tick: int | None = None
    deadline_tick: int | None = None
    assigned_tick: int | None = None
    started_tick: int | None = None
    completed_tick: int | None = None
    failed_tick: int | None = None
    cancelled_tick: int | None = None
    energy_spent: float = 0.0


@dataclass(frozen=True, slots=True)
class SimulationSnapshot:
    """Immutable snapshot of the complete simulation state."""

    tick: int
    is_running: bool
    agents: tuple[AgentSnapshot, ...]
    tasks: tuple[TaskSnapshot, ...]
