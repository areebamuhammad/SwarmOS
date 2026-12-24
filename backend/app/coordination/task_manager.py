from backend.app.coordination.task import (
    Task,
    TaskStatus,
    validate_tick,
)


class TaskManager:
    """Central registry and assignment manager for SwarmOS tasks."""

    def __init__(self) -> None:
        self._tasks: dict[str, Task] = {}

    def register_task(self, task: Task) -> None:
        """Register a new task while preventing duplicate IDs."""

        if not isinstance(task, Task):
            raise TypeError("Only valid Task objects can be registered.")

        if task.task_id in self._tasks:
            raise ValueError(
                f"Task ID '{task.task_id}' is already registered."
            )

        self._tasks[task.task_id] = task

    def get_task(self, task_id: str) -> Task | None:
        """Retrieve a task by its unique ID."""

        if not isinstance(task_id, str) or not task_id.strip():
            return None

        return self._tasks.get(task_id.strip())

    def list_tasks(
        self,
        status: TaskStatus | None = None,
    ) -> list[Task]:
        """Return all tasks, optionally filtered by status."""

        if status is not None and not isinstance(status, TaskStatus):
            raise ValueError("Invalid task status filter.")

        tasks = list(self._tasks.values())

        if status is not None:
            tasks = [
                task for task in tasks
                if task.status == status
            ]

        return tasks

    def get_agent_tasks(self, agent_id: str) -> list[Task]:
        """Return all tasks assigned to a specific agent."""

        if not isinstance(agent_id, str) or not agent_id.strip():
            return []

        agent_id = agent_id.strip()

        return [
            task for task in self._tasks.values()
            if task.assigned_agent_id == agent_id
        ]

    def assign_task(
        self,
        task_id: str,
        agent_id: str,
        tick: int | None = None,
    ) -> Task:
        """Assign a pending task to an agent without double-booking."""

        task = self.get_task(task_id)

        if task is None:
            raise ValueError("Task does not exist.")

        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")

        agent_id = agent_id.strip()
        tick = validate_tick(tick, "tick")

        active_statuses = {
            TaskStatus.ASSIGNED,
            TaskStatus.IN_PROGRESS,
        }

        for existing_task in self._tasks.values():
            if (
                existing_task.assigned_agent_id == agent_id
                and existing_task.status in active_statuses
            ):
                raise ValueError(
                    f"Agent '{agent_id}' already has an active task."
                )

        task.assign(agent_id, tick=tick)
        return task

    def release_agent_tasks(
        self,
        agent_id: str,
        tick: int | None = None,
    ) -> list[Task]:
        """Release unfinished tasks when an agent becomes unavailable."""

        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")

        agent_id = agent_id.strip()
        tick = validate_tick(tick, "tick")

        releasable_statuses = {
            TaskStatus.ASSIGNED,
            TaskStatus.IN_PROGRESS,
        }

        released_tasks = []

        for task in self._tasks.values():
            if (
                task.assigned_agent_id == agent_id
                and task.status in releasable_statuses
            ):
                task.release(agent_id, tick=tick)
                released_tasks.append(task)

        return released_tasks