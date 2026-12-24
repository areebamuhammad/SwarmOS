from backend.app.agents.rescue_agent import RescueAgent
from backend.app.coordination.task import Task, TaskType


# Canonical role-to-task compatibility rules shared across allocators.
TASK_ROLE_REQUIREMENTS: dict[TaskType, str] = {
    TaskType.SEARCH: "drone",
    TaskType.RESCUE: "rescue_robot",
    TaskType.SUPPLY_DELIVERY: "supply_unit",
}


def is_role_compatible(agent: RescueAgent, task: Task) -> bool:
    """Return True if the agent's role can execute the given task."""
    return agent.role == TASK_ROLE_REQUIREMENTS.get(task.task_type)


def agent_task_sort_key(
    path_length: int,
    battery: float,
    agent_id: str,
) -> tuple[int, float, str]:
    """Deterministic agent ranking key: shortest path, higher battery, agent_id."""
    return (path_length, -battery, agent_id)


def task_priority_sort_key(task: Task) -> tuple[int, str]:
    """Deterministic task ordering key: higher priority, task_id."""
    return (-int(task.priority), task.task_id)
