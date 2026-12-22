from enum import Enum
from uuid import uuid4


class TaskType(str, Enum):
    """Types of disaster-response tasks."""

    SEARCH = "search"
    RESCUE = "rescue"
    SUPPLY_DELIVERY = "supply_delivery"


class TaskPriority(int, Enum):
    """Urgency levels for disaster-response tasks."""

    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


class TaskStatus(str, Enum):
    """Lifecycle states of a task."""

    PENDING = "pending"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Task:
    """A validated task in the SwarmOS disaster-response simulation."""

    def __init__(
        self,
        task_type: TaskType,
        location: tuple[int, int],
        priority: TaskPriority = TaskPriority.MEDIUM,
        task_id: str | None = None,
    ) -> None:

        if not isinstance(task_type, TaskType):
            raise ValueError("Invalid task type.")

        if not isinstance(priority, TaskPriority):
            raise ValueError("Invalid task priority.")

        if (
            not isinstance(location, tuple)
            or len(location) != 2
            or any(
                isinstance(value, bool) or not isinstance(value, int)
                for value in location
            )
            or any(value < 0 for value in location)
        ):
            raise ValueError(
                "Location must contain two non-negative integers."
            )

        if task_id is None:
            task_id = str(uuid4())

        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Task ID must be a non-empty string.")

        self.task_id = task_id.strip()
        self.task_type = task_type
        self.location = location
        self.priority = priority
        self.status = TaskStatus.PENDING
        self.assigned_agent_id: str | None = None

    def assign(self, agent_id: str) -> None:
        """Assign a pending task to an agent."""

        if self.status != TaskStatus.PENDING:
            raise ValueError("Only pending tasks can be assigned.")

        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")

        self.assigned_agent_id = agent_id.strip()
        self.status = TaskStatus.ASSIGNED

    def start(self) -> None:
        """Mark an assigned task as in progress."""

        if self.status != TaskStatus.ASSIGNED:
            raise ValueError("Only assigned tasks can be started.")

        self.status = TaskStatus.IN_PROGRESS

    def complete(self) -> None:
        """Mark an active task as completed."""

        if self.status != TaskStatus.IN_PROGRESS:
            raise ValueError("Only in-progress tasks can be completed.")

        self.status = TaskStatus.COMPLETED

    def fail(self) -> None:
        """Mark an unfinished task as failed."""

        if self.status not in (
            TaskStatus.PENDING,
            TaskStatus.ASSIGNED,
            TaskStatus.IN_PROGRESS,
        ):
            raise ValueError("This task cannot be failed.")

        self.status = TaskStatus.FAILED

    def cancel(self) -> None:
        """Cancel an unfinished task."""

        if self.status not in (
            TaskStatus.PENDING,
            TaskStatus.ASSIGNED,
            TaskStatus.IN_PROGRESS,
        ):
            raise ValueError("This task cannot be cancelled.")

        self.status = TaskStatus.CANCELLED

    def release(self, agent_id: str) -> None:
        """Return an agent's unfinished task to the pending queue."""

        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")

        agent_id = agent_id.strip()

        if self.assigned_agent_id != agent_id:
            raise ValueError("This task is not assigned to this agent.")

        if self.status not in (
            TaskStatus.ASSIGNED,
            TaskStatus.IN_PROGRESS,
        ):
            raise ValueError("Only active assignments can be released.")

        self.assigned_agent_id = None
        self.status = TaskStatus.PENDING