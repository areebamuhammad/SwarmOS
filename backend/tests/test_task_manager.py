import pytest

from backend.app.coordination.task import (
    Task,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from backend.app.coordination.task_manager import TaskManager


@pytest.fixture
def manager():
    return TaskManager()


@pytest.fixture
def task():
    return Task(
        task_type=TaskType.RESCUE,
        location=(3, 4),
        priority=TaskPriority.HIGH,
        task_id="TASK-001",
    )


def test_register_task(manager, task):
    manager.register_task(task)

    assert manager.get_task("TASK-001") is task


def test_duplicate_task_id_rejected(manager):
    first = Task(TaskType.SEARCH, (1, 1), task_id="TASK-001")
    second = Task(TaskType.RESCUE, (2, 2), task_id="TASK-001")

    manager.register_task(first)

    with pytest.raises(ValueError):
        manager.register_task(second)


def test_non_task_object_rejected(manager):
    with pytest.raises(TypeError):
        manager.register_task("not a task")


def test_get_unknown_task_returns_none(manager):
    assert manager.get_task("UNKNOWN") is None


def test_get_task_with_invalid_id_returns_none(manager):
    assert manager.get_task("   ") is None
    assert manager.get_task(None) is None


def test_list_all_tasks(manager):
    first = Task(TaskType.SEARCH, (1, 1))
    second = Task(TaskType.RESCUE, (2, 2))

    manager.register_task(first)
    manager.register_task(second)

    assert len(manager.list_tasks()) == 2


def test_list_tasks_by_status(manager):
    first = Task(TaskType.SEARCH, (1, 1))
    second = Task(TaskType.RESCUE, (2, 2))

    manager.register_task(first)
    manager.register_task(second)

    manager.assign_task(second.task_id, "DR-001")

    pending = manager.list_tasks(TaskStatus.PENDING)
    assigned = manager.list_tasks(TaskStatus.ASSIGNED)

    assert pending == [first]
    assert assigned == [second]


def test_invalid_status_filter_rejected(manager):
    with pytest.raises(ValueError):
        manager.list_tasks("invalid")


def test_get_agent_tasks(manager):
    first = Task(TaskType.SEARCH, (1, 1))
    second = Task(TaskType.RESCUE, (2, 2))

    manager.register_task(first)
    manager.register_task(second)

    manager.assign_task(first.task_id, "DR-001")
    manager.assign_task(second.task_id, "DR-002")

    assert manager.get_agent_tasks("DR-001") == [first]


def test_invalid_agent_id_returns_empty_list(manager):
    assert manager.get_agent_tasks("") == []
    assert manager.get_agent_tasks(None) == []


def test_assign_task(manager, task):
    manager.register_task(task)

    assigned = manager.assign_task("TASK-001", "RR-001")

    assert assigned is task
    assert task.assigned_agent_id == "RR-001"
    assert task.status == TaskStatus.ASSIGNED


def test_assign_unknown_task_rejected(manager):
    with pytest.raises(ValueError):
        manager.assign_task("UNKNOWN", "RR-001")


def test_assign_empty_agent_id_rejected(manager, task):
    manager.register_task(task)

    with pytest.raises(ValueError):
        manager.assign_task("TASK-001", "   ")

    assert task.status == TaskStatus.PENDING


def test_agent_cannot_receive_two_active_tasks(manager):
    first = Task(TaskType.SEARCH, (1, 1))
    second = Task(TaskType.RESCUE, (2, 2))

    manager.register_task(first)
    manager.register_task(second)

    manager.assign_task(first.task_id, "RR-001")

    with pytest.raises(ValueError):
        manager.assign_task(second.task_id, "RR-001")

    assert second.status == TaskStatus.PENDING


def test_agent_can_receive_new_task_after_completion(manager):
    first = Task(TaskType.SEARCH, (1, 1))
    second = Task(TaskType.RESCUE, (2, 2))

    manager.register_task(first)
    manager.register_task(second)

    manager.assign_task(first.task_id, "RR-001")
    first.start()
    first.complete()

    manager.assign_task(second.task_id, "RR-001")

    assert second.assigned_agent_id == "RR-001"


def test_release_assigned_task(manager, task):
    manager.register_task(task)
    manager.assign_task(task.task_id, "RR-001")

    released = manager.release_agent_tasks("RR-001")

    assert released == [task]
    assert task.status == TaskStatus.PENDING
    assert task.assigned_agent_id is None


def test_release_in_progress_task(manager, task):
    manager.register_task(task)
    manager.assign_task(task.task_id, "RR-001")
    task.start()

    released = manager.release_agent_tasks("RR-001")

    assert released == [task]
    assert task.status == TaskStatus.PENDING
    assert task.assigned_agent_id is None


def test_release_does_not_affect_other_agents(manager):
    first = Task(TaskType.SEARCH, (1, 1))
    second = Task(TaskType.RESCUE, (2, 2))

    manager.register_task(first)
    manager.register_task(second)

    manager.assign_task(first.task_id, "RR-001")
    manager.assign_task(second.task_id, "RR-002")

    released = manager.release_agent_tasks("RR-001")

    assert released == [first]
    assert second.status == TaskStatus.ASSIGNED
    assert second.assigned_agent_id == "RR-002"


def test_release_invalid_agent_id_rejected(manager):
    with pytest.raises(ValueError):
        manager.release_agent_tasks("   ")


def test_release_unknown_agent_returns_empty_list(manager):
    assert manager.release_agent_tasks("UNKNOWN") == []


def test_completed_task_is_not_released(manager, task):
    manager.register_task(task)
    manager.assign_task(task.task_id, "RR-001")
    task.start()
    task.complete()

    released = manager.release_agent_tasks("RR-001")

    assert released == []
    assert task.status == TaskStatus.COMPLETED


def test_assign_task_forwards_tick(manager, task):
    manager.register_task(task)
    manager.assign_task(task.task_id, "RR-001", tick=5)

    assert task.status == TaskStatus.ASSIGNED
    assert task.assigned_agent_id == "RR-001"
    assert task.assigned_tick == 5


def test_assign_task_without_tick_leaves_assigned_tick_none(manager, task):
    manager.register_task(task)
    manager.assign_task(task.task_id, "RR-001")

    assert task.status == TaskStatus.ASSIGNED
    assert task.assigned_tick is None


@pytest.mark.parametrize("invalid_tick", [-1, True, 1.5])
def test_assign_task_rejects_invalid_tick_without_mutation(
    manager,
    task,
    invalid_tick,
):
    manager.register_task(task)

    with pytest.raises(ValueError):
        manager.assign_task(task.task_id, "RR-001", tick=invalid_tick)

    assert task.status == TaskStatus.PENDING
    assert task.assigned_agent_id is None
    assert task.assigned_tick is None


def test_release_agent_tasks_forwards_tick_and_preserves_metadata(manager):
    task = Task(
        TaskType.RESCUE,
        (2, 2),
        task_id="TASK-META",
        created_tick=1,
        deadline_tick=20,
    )
    manager.register_task(task)
    manager.assign_task(task.task_id, "RR-001", tick=3)
    task.start(tick=5)
    task.energy_spent = 4.0

    released = manager.release_agent_tasks("RR-001", tick=7)

    assert released == [task]
    assert task.status == TaskStatus.PENDING
    assert task.assigned_agent_id is None
    assert task.assigned_tick is None
    assert task.started_tick is None
    assert task.created_tick == 1
    assert task.deadline_tick == 20
    assert task.energy_spent == pytest.approx(4.0)


@pytest.mark.parametrize("invalid_tick", [-1, True, 1.5])
def test_release_agent_tasks_rejects_invalid_tick_with_no_releasable_tasks(
    manager,
    invalid_tick,
):
    with pytest.raises(ValueError):
        manager.release_agent_tasks("UNKNOWN", tick=invalid_tick)


@pytest.mark.parametrize("invalid_tick", [-1, True, 1.5])
def test_release_agent_tasks_rejects_invalid_tick_with_multiple_tasks(
    manager,
    invalid_tick,
):
    first = Task(TaskType.SEARCH, (1, 1), task_id="T1")
    second = Task(TaskType.RESCUE, (2, 2), task_id="T2")
    manager.register_task(first)
    manager.register_task(second)

    # Set up two active tasks assigned to the same agent directly to test
    # atomic upfront validation before iterating over tasks.
    first.assign("RR-001", tick=1)
    second.assign("RR-001", tick=2)

    with pytest.raises(ValueError):
        manager.release_agent_tasks("RR-001", tick=invalid_tick)

    assert first.status == TaskStatus.ASSIGNED
    assert first.assigned_agent_id == "RR-001"
    assert first.assigned_tick == 1
    assert second.status == TaskStatus.ASSIGNED
    assert second.assigned_agent_id == "RR-001"
    assert second.assigned_tick == 2
