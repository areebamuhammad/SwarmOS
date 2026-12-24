import pytest
from dataclasses import FrozenInstanceError

from backend.app.analytics.metrics import SimulationMetrics, compute_metrics
from backend.app.simulation.state import (
    AgentSnapshot,
    SimulationSnapshot,
    TaskSnapshot,
)


def make_agent(agent_id: str, energy_spent: float = 0.0) -> AgentSnapshot:
    return AgentSnapshot(
        agent_id=agent_id,
        role="drone",
        status="idle",
        battery=100.0 - energy_spent,
        health=100.0,
        position=(0, 0),
        energy_spent=energy_spent,
    )


def make_task(
    task_id: str,
    priority: int = 2,
    status: str = "pending",
    assigned_agent_id: str | None = None,
    created_tick: int | None = 0,
    deadline_tick: int | None = None,
    started_tick: int | None = None,
    completed_tick: int | None = None,
    energy_spent: float = 0.0,
) -> TaskSnapshot:
    return TaskSnapshot(
        task_id=task_id,
        task_type="search",
        priority=priority,
        status=status,
        location=(1, 1),
        assigned_agent_id=assigned_agent_id,
        created_tick=created_tick,
        deadline_tick=deadline_tick,
        started_tick=started_tick,
        completed_tick=completed_tick,
        energy_spent=energy_spent,
    )


def test_empty_snapshot_returns_none_rates():
    snapshot = SimulationSnapshot(tick=10, is_running=False, agents=(), tasks=())
    metrics = compute_metrics(snapshot)

    assert isinstance(metrics, SimulationMetrics)
    assert metrics.started_task_count == 0
    assert metrics.unstarted_task_count == 0
    assert metrics.mean_response_time_started is None
    assert metrics.mean_response_time_censored is None
    assert metrics.total_task_count == 0
    assert metrics.completed_task_count == 0
    assert metrics.completion_rate is None
    assert metrics.priority_weighted_completion_rate is None
    assert metrics.priority_weighted_on_time_completion_rate is None
    assert metrics.tasks_without_deadline == 0
    assert metrics.total_energy_spent == 0.0
    assert metrics.energy_per_completed_task is None
    assert metrics.agent_fairness_jain is None
    assert metrics.allocated_task_count == 0
    assert metrics.current_allocation_rate is None
    assert metrics.messages_delivered is None
    assert metrics.packet_loss_count is None
    assert metrics.messages_per_completed_task is None


def test_metrics_is_immutable():
    snapshot = SimulationSnapshot(tick=0, is_running=False, agents=(), tasks=())
    metrics = compute_metrics(snapshot)

    with pytest.raises(FrozenInstanceError):
        metrics.completed_task_count = 5


def test_response_time_started_and_censored():
    tasks = (
        make_task("t1", status="completed", assigned_agent_id="a1", created_tick=0, started_tick=2, completed_tick=5),
        make_task("t2", status="pending", created_tick=1, started_tick=None),
    )
    snapshot = SimulationSnapshot(tick=11, is_running=True, agents=(make_agent("a1"),), tasks=tasks)

    metrics = compute_metrics(snapshot)

    assert metrics.started_task_count == 1
    assert metrics.unstarted_task_count == 1
    assert metrics.mean_response_time_started == pytest.approx(2.0)
    # (2 + (11 - 1)) / 2 = 6.0
    assert metrics.mean_response_time_censored == pytest.approx(6.0)


def test_priority_weighted_completion_and_on_time_rates():
    tasks = (
        # On-time critical task (weight 4)
        make_task("t1", priority=4, status="completed", assigned_agent_id="a1", created_tick=0, deadline_tick=10, started_tick=1, completed_tick=10),
        # Late medium task (weight 2)
        make_task("t2", priority=2, status="completed", assigned_agent_id="a1", created_tick=0, deadline_tick=5, started_tick=1, completed_tick=6),
        # Unfinished high task with deadline (weight 3)
        make_task("t3", priority=3, status="pending", created_tick=0, deadline_tick=8),
        # Completed low task without deadline (weight 1)
        make_task("t4", priority=1, status="completed", assigned_agent_id="a2", created_tick=0, deadline_tick=None, started_tick=2, completed_tick=4),
    )
    agents = (make_agent("a1", energy_spent=6.0), make_agent("a2", energy_spent=3.0))
    snapshot = SimulationSnapshot(tick=12, is_running=False, agents=agents, tasks=tasks)

    metrics = compute_metrics(snapshot)

    assert metrics.total_task_count == 4
    assert metrics.completed_task_count == 3
    assert metrics.completion_rate == pytest.approx(0.75)
    # Completed weight = 4 + 2 + 1 = 7; total weight = 10
    assert metrics.priority_weighted_completion_rate == pytest.approx(0.7)
    # Deadline tasks weight = 4 + 2 + 3 = 9; on-time weight = 4
    assert metrics.priority_weighted_on_time_completion_rate == pytest.approx(4 / 9)
    assert metrics.tasks_without_deadline == 1
    assert metrics.total_energy_spent == pytest.approx(9.0)
    assert metrics.energy_per_completed_task == pytest.approx(3.0)
    assert metrics.allocated_task_count == 3
    assert metrics.current_allocation_rate == pytest.approx(0.75)


def test_zero_completed_tasks_handles_energy_and_fairness():
    agents = (make_agent("a1", energy_spent=4.0),)
    tasks = (make_task("t1", status="assigned", assigned_agent_id="a1"),)
    snapshot = SimulationSnapshot(tick=5, is_running=True, agents=agents, tasks=tasks)

    metrics = compute_metrics(snapshot, messages_delivered=10, packet_loss_count=2)

    assert metrics.total_energy_spent == pytest.approx(4.0)
    assert metrics.energy_per_completed_task is None
    assert metrics.agent_fairness_jain is None
    assert metrics.allocated_task_count == 1
    assert metrics.current_allocation_rate == pytest.approx(1.0)
    assert metrics.messages_delivered == 10
    assert metrics.packet_loss_count == 2
    assert metrics.messages_per_completed_task is None


def test_jains_fairness_equal_and_skewed():
    # Equal: 1 task each -> J = 1.0
    equal_snapshot = SimulationSnapshot(
        tick=5,
        is_running=False,
        agents=(make_agent("a1"), make_agent("a2")),
        tasks=(
            make_task("t1", status="completed", assigned_agent_id="a1", started_tick=1, completed_tick=2),
            make_task("t2", status="completed", assigned_agent_id="a2", started_tick=1, completed_tick=2),
        ),
    )
    assert compute_metrics(equal_snapshot).agent_fairness_jain == pytest.approx(1.0)

    # Skewed: [2, 0] -> J = 4 / (2 * 4) = 0.5
    skewed_snapshot = SimulationSnapshot(
        tick=5,
        is_running=False,
        agents=(make_agent("a1"), make_agent("a2")),
        tasks=(
            make_task("t1", status="completed", assigned_agent_id="a1", started_tick=1, completed_tick=2),
            make_task("t2", status="completed", assigned_agent_id="a1", started_tick=2, completed_tick=3),
        ),
    )
    assert compute_metrics(skewed_snapshot).agent_fairness_jain == pytest.approx(0.5)


def test_optional_communication_metrics_and_validation():
    snapshot = SimulationSnapshot(
        tick=5,
        is_running=False,
        agents=(make_agent("a1"),),
        tasks=(
            make_task("t1", status="completed", assigned_agent_id="a1", started_tick=1, completed_tick=3),
            make_task("t2", status="completed", assigned_agent_id="a1", started_tick=2, completed_tick=4),
        ),
    )

    metrics = compute_metrics(snapshot, messages_delivered=8, packet_loss_count=1)
    assert metrics.messages_delivered == 8
    assert metrics.packet_loss_count == 1
    assert metrics.messages_per_completed_task == pytest.approx(4.0)

    for invalid in (-1, True, False, 1.5):
        with pytest.raises(ValueError):
            compute_metrics(snapshot, messages_delivered=invalid)
        with pytest.raises(ValueError):
            compute_metrics(snapshot, packet_loss_count=invalid)


def test_task_without_created_tick_excluded_from_response_time_counts():
    snapshot = SimulationSnapshot(
        tick=10,
        is_running=False,
        agents=(make_agent("a1"),),
        tasks=(
            make_task("t-no-created", created_tick=None, started_tick=None),
        ),
    )

    metrics = compute_metrics(snapshot)

    assert metrics.started_task_count == 0
    assert metrics.unstarted_task_count == 0
    assert metrics.mean_response_time_started is None
    assert metrics.mean_response_time_censored is None


def test_completed_task_with_unknown_agent_raises_value_error():
    snapshot = SimulationSnapshot(
        tick=10,
        is_running=False,
        agents=(make_agent("a1"),),
        tasks=(
            make_task(
                "t-orphan",
                status="completed",
                assigned_agent_id="missing-agent",
                created_tick=0,
                started_tick=1,
                completed_tick=3,
            ),
        ),
    )

    with pytest.raises(ValueError, match="unknown agent"):
        compute_metrics(snapshot)
