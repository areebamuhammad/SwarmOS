from dataclasses import dataclass

from backend.app.coordination.task import TaskStatus
from backend.app.simulation.state import SimulationSnapshot


def _validate_optional_count(value: int | None, name: str) -> int | None:
    """Validate an optional non-negative integer count (rejecting bool)."""
    if value is None:
        return None

    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer.")

    return value


@dataclass(frozen=True, slots=True)
class SimulationMetrics:
    """Immutable evaluation metrics derived from a SimulationSnapshot."""

    # Response time (started_tick - created_tick; censored for unstarted).
    started_task_count: int
    unstarted_task_count: int
    mean_response_time_started: float | None
    mean_response_time_censored: float | None

    # Completion performance.
    total_task_count: int
    completed_task_count: int
    completion_rate: float | None
    priority_weighted_completion_rate: float | None

    # On-time performance (tasks with explicit deadline_tick only).
    priority_weighted_on_time_completion_rate: float | None
    tasks_without_deadline: int

    # Energy efficiency.
    total_energy_spent: float
    energy_per_completed_task: float | None

    # Agent fairness (Jain's Fairness Index over completed-work counts per agent;
    # reflects completed-work distribution, not historical assignment attempts).
    agent_fairness_jain: float | None

    # Current allocation state (based on current ownership or completed status;
    # does NOT measure historical allocation attempts or reassignments).
    allocated_task_count: int
    current_allocation_rate: float | None

    # Optional communication overhead.
    messages_delivered: int | None = None
    packet_loss_count: int | None = None
    messages_per_completed_task: float | None = None


def compute_metrics(
    snapshot: SimulationSnapshot,
    messages_delivered: int | None = None,
    packet_loss_count: int | None = None,
) -> SimulationMetrics:
    """Compute evaluation metrics purely from a SimulationSnapshot."""
    if not isinstance(snapshot, SimulationSnapshot):
        raise TypeError("snapshot must be a SimulationSnapshot instance.")

    messages_delivered = _validate_optional_count(
        messages_delivered,
        "messages_delivered",
    )
    packet_loss_count = _validate_optional_count(
        packet_loss_count,
        "packet_loss_count",
    )

    completed_status = TaskStatus.COMPLETED.value
    tasks = snapshot.tasks
    agents = snapshot.agents

    total_task_count = len(tasks)
    completed_tasks = [t for t in tasks if t.status == completed_status]
    completed_task_count = len(completed_tasks)

    # Response time.
    started_response_times: list[int] = []
    censored_response_times: list[int] = []
    unstarted_task_count = 0

    for task in tasks:
        if task.created_tick is None:
            continue
        if task.started_tick is None:
            unstarted_task_count += 1
            censored_response_times.append(
                max(0, snapshot.tick - task.created_tick)
            )
        else:
            dt = task.started_tick - task.created_tick
            started_response_times.append(dt)
            censored_response_times.append(dt)

    started_task_count = len(started_response_times)
    mean_response_time_started = (
        sum(started_response_times) / started_task_count
        if started_task_count > 0
        else None
    )
    mean_response_time_censored = (
        sum(censored_response_times) / len(censored_response_times)
        if censored_response_times
        else None
    )

    # Completion rates.
    completion_rate = (
        completed_task_count / total_task_count
        if total_task_count > 0
        else None
    )

    total_priority_weight = sum(int(t.priority) for t in tasks)
    completed_priority_weight = sum(
        int(t.priority) for t in completed_tasks
    )
    priority_weighted_completion_rate = (
        completed_priority_weight / total_priority_weight
        if total_priority_weight > 0
        else None
    )

    # On-time completion rate (tasks with explicit deadline_tick only).
    deadline_tasks = [t for t in tasks if t.deadline_tick is not None]
    tasks_without_deadline = total_task_count - len(deadline_tasks)
    deadline_weight_total = sum(int(t.priority) for t in deadline_tasks)
    on_time_weight = sum(
        int(t.priority)
        for t in deadline_tasks
        if (
            t.status == completed_status
            and t.completed_tick is not None
            and t.completed_tick <= t.deadline_tick
        )
    )
    priority_weighted_on_time_completion_rate = (
        on_time_weight / deadline_weight_total
        if deadline_weight_total > 0
        else None
    )

    # Energy efficiency.
    total_energy_spent = sum(agent.energy_spent for agent in agents)
    energy_per_completed_task = (
        total_energy_spent / completed_task_count
        if completed_task_count > 0
        else None
    )

    # Jain's Fairness Index over completed-work counts per agent.
    # Reflects completed-work distribution, not historical assignment attempts.
    agent_count = len(agents)
    if agent_count > 0 and completed_task_count > 0:
        completed_counts_by_agent = {agent.agent_id: 0 for agent in agents}
        for task in completed_tasks:
            if task.assigned_agent_id not in completed_counts_by_agent:
                raise ValueError(
                    "Completed task "
                    f"'{task.task_id}' references unknown agent "
                    f"'{task.assigned_agent_id}'."
                )
            completed_counts_by_agent[task.assigned_agent_id] += 1

        counts = list(completed_counts_by_agent.values())
        sum_counts = sum(counts)
        sum_sq = sum(c * c for c in counts)
        agent_fairness_jain = (
            (sum_counts * sum_counts) / (agent_count * sum_sq)
            if sum_sq > 0
            else None
        )
    else:
        agent_fairness_jain = None

    # Current allocation state (current ownership or completed status;
    # not historical allocation_success_rate).
    allocated_task_count = sum(
        1
        for t in tasks
        if t.assigned_agent_id is not None or t.status == completed_status
    )
    current_allocation_rate = (
        allocated_task_count / total_task_count
        if total_task_count > 0
        else None
    )

    # Optional communication overhead.
    messages_per_completed_task = (
        messages_delivered / completed_task_count
        if messages_delivered is not None and completed_task_count > 0
        else None
    )

    return SimulationMetrics(
        started_task_count=started_task_count,
        unstarted_task_count=unstarted_task_count,
        mean_response_time_started=mean_response_time_started,
        mean_response_time_censored=mean_response_time_censored,
        total_task_count=total_task_count,
        completed_task_count=completed_task_count,
        completion_rate=completion_rate,
        priority_weighted_completion_rate=priority_weighted_completion_rate,
        priority_weighted_on_time_completion_rate=(
            priority_weighted_on_time_completion_rate
        ),
        tasks_without_deadline=tasks_without_deadline,
        total_energy_spent=total_energy_spent,
        energy_per_completed_task=energy_per_completed_task,
        agent_fairness_jain=agent_fairness_jain,
        allocated_task_count=allocated_task_count,
        current_allocation_rate=current_allocation_rate,
        messages_delivered=messages_delivered,
        packet_loss_count=packet_loss_count,
        messages_per_completed_task=messages_per_completed_task,
    )
