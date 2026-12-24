import pytest

from backend.app.coordination.task import (
    Task,
    TaskPriority,
    TaskStatus,
    TaskType,
)


@pytest.fixture
def task():
    return Task(
        task_type=TaskType.RESCUE,
        location=(3, 4),
        priority=TaskPriority.HIGH,
    )


def test_task_creation(task):
    assert task.task_type == TaskType.RESCUE
    assert task.location == (3, 4)
    assert task.priority == TaskPriority.HIGH
    assert task.status == TaskStatus.PENDING
    assert task.assigned_agent_id is None


def test_task_generates_unique_ids():
    first = Task(TaskType.SEARCH, (1, 1))
    second = Task(TaskType.SEARCH, (1, 1))

    assert first.task_id != second.task_id


def test_custom_task_id():
    task = Task(TaskType.SEARCH, (1, 1), task_id="MISSION-001")

    assert task.task_id == "MISSION-001"


@pytest.mark.parametrize("invalid_type", ["rescue", "invalid", 1, None])
def test_invalid_task_type_rejected(invalid_type):
    with pytest.raises(ValueError):
        Task(invalid_type, (1, 1))


@pytest.mark.parametrize("invalid_priority", [1, "high", None, 5])
def test_invalid_priority_rejected(invalid_priority):
    with pytest.raises(ValueError):
        Task(TaskType.RESCUE, (1, 1), priority=invalid_priority)


@pytest.mark.parametrize(
    "invalid_location",
    [
        (1,),
        (1, 2, 3),
        (-1, 2),
        (1, -2),
        (1.5, 2),
        (True, 2),
        "1,2",
        [1, 2],
        None,
    ],
)
def test_invalid_location_rejected(invalid_location):
    with pytest.raises(ValueError):
        Task(TaskType.RESCUE, invalid_location)


@pytest.mark.parametrize("invalid_id", ["", "   ", 123, None])
def test_invalid_custom_id_rejected_when_explicit(invalid_id):
    if invalid_id is None:
        # None means generate an ID automatically.
        task = Task(TaskType.SEARCH, (1, 1), task_id=None)
        assert task.task_id
    else:
        with pytest.raises(ValueError):
            Task(TaskType.SEARCH, (1, 1), task_id=invalid_id)


def test_task_assignment(task):
    task.assign("DR-001")

    assert task.assigned_agent_id == "DR-001"
    assert task.status == TaskStatus.ASSIGNED


def test_empty_agent_id_rejected(task):
    with pytest.raises(ValueError):
        task.assign("   ")

    assert task.status == TaskStatus.PENDING


def test_assigned_task_cannot_be_assigned_again(task):
    task.assign("DR-001")

    with pytest.raises(ValueError):
        task.assign("DR-002")

    assert task.assigned_agent_id == "DR-001"


def test_task_start_and_completion(task):
    task.assign("RR-001")
    task.start()
    assert task.status == TaskStatus.IN_PROGRESS

    task.complete()
    assert task.status == TaskStatus.COMPLETED


def test_task_cannot_start_before_assignment(task):
    with pytest.raises(ValueError):
        task.start()


def test_task_cannot_complete_before_start(task):
    task.assign("RR-001")

    with pytest.raises(ValueError):
        task.complete()


def test_task_failure(task):
    task.fail()

    assert task.status == TaskStatus.FAILED


def test_assigned_task_can_fail(task):
    task.assign("RR-001")
    task.fail()

    assert task.status == TaskStatus.FAILED


def test_task_cancellation(task):
    task.cancel()

    assert task.status == TaskStatus.CANCELLED


def test_completed_task_cannot_be_failed(task):
    task.assign("RR-001")
    task.start()
    task.complete()

    with pytest.raises(ValueError):
        task.fail()


def test_completed_task_cannot_be_cancelled(task):
    task.assign("RR-001")
    task.start()
    task.complete()

    with pytest.raises(ValueError):
        task.cancel()


def test_cancelled_task_cannot_be_assigned(task):
    task.cancel()

    with pytest.raises(ValueError):
        task.assign("RR-001")


def test_failed_task_cannot_be_completed(task):
    task.fail()

    with pytest.raises(ValueError):
        task.complete()


def test_task_metadata_defaults(task):
    assert task.created_tick is None
    assert task.deadline_tick is None
    assert task.assigned_tick is None
    assert task.started_tick is None
    assert task.completed_tick is None
    assert task.failed_tick is None
    assert task.cancelled_tick is None
    assert task.energy_spent == 0.0


@pytest.mark.parametrize("invalid_tick", [-1, True, False, 1.5, "1"])
def test_invalid_created_and_deadline_tick_rejected(invalid_tick):
    with pytest.raises(ValueError):
        Task(TaskType.SEARCH, (1, 1), created_tick=invalid_tick)

    with pytest.raises(ValueError):
        Task(TaskType.SEARCH, (1, 1), deadline_tick=invalid_tick)


def test_deadline_before_created_tick_rejected():
    with pytest.raises(ValueError):
        Task(TaskType.SEARCH, (1, 1), created_tick=10, deadline_tick=9)


def test_lifecycle_timestamps_recorded():
    task = Task(
        TaskType.RESCUE,
        (2, 3),
        created_tick=0,
        deadline_tick=20,
    )
    task.assign("RR-001", tick=2)
    task.start(tick=5)
    task.complete(tick=10)

    assert task.created_tick == 0
    assert task.deadline_tick == 20
    assert task.assigned_tick == 2
    assert task.started_tick == 5
    assert task.completed_tick == 10


def test_fail_and_cancel_record_timestamps():
    failed = Task(TaskType.SEARCH, (0, 0), created_tick=1)
    failed.fail(tick=4)
    assert failed.failed_tick == 4

    cancelled = Task(TaskType.SEARCH, (0, 0), created_tick=1)
    cancelled.cancel(tick=6)
    assert cancelled.cancelled_tick == 6


@pytest.mark.parametrize("invalid_tick", [-1, True, 2.5])
def test_transition_rejects_invalid_tick(task, invalid_tick):
    with pytest.raises(ValueError):
        task.assign("RR-001", tick=invalid_tick)
    assert task.status == TaskStatus.PENDING


def test_release_clears_assignment_ticks_and_preserves_metadata():
    task = Task(
        TaskType.RESCUE,
        (1, 2),
        created_tick=1,
        deadline_tick=15,
    )
    task.assign("RR-001", tick=3)
    task.start(tick=5)
    task.energy_spent = 3.5

    task.release("RR-001", tick=7)

    assert task.status == TaskStatus.PENDING
    assert task.assigned_agent_id is None
    assert task.assigned_tick is None
    assert task.started_tick is None
    assert task.created_tick == 1
    assert task.deadline_tick == 15
    assert task.energy_spent == 3.5


def test_reassignment_preserves_cumulative_energy_spent():
    task = Task(TaskType.SEARCH, (1, 1), created_tick=0)
    task.assign("DR-001", tick=1)
    task.energy_spent += 2.0
    task.release("DR-001", tick=3)

    task.assign("DR-002", tick=4)
    task.energy_spent += 1.5

    assert task.assigned_agent_id == "DR-002"
    assert task.assigned_tick == 4
    assert task.energy_spent == pytest.approx(3.5)


@pytest.mark.parametrize("invalid_tick", [-1, True, 2.5])
def test_release_rejects_invalid_tick_without_mutation(task, invalid_tick):
    task.assign("RR-001", tick=2)
    task.start(tick=4)

    with pytest.raises(ValueError):
        task.release("RR-001", tick=invalid_tick)

    assert task.status == TaskStatus.IN_PROGRESS
    assert task.assigned_agent_id == "RR-001"
    assert task.assigned_tick == 2
    assert task.started_tick == 4


@pytest.mark.parametrize("invalid_tick", [-1, True, 2.5])
def test_start_rejects_invalid_tick_without_mutation(task, invalid_tick):
    task.assign("RR-001", tick=2)

    with pytest.raises(ValueError):
        task.start(tick=invalid_tick)

    assert task.status == TaskStatus.ASSIGNED
    assert task.started_tick is None


@pytest.mark.parametrize("invalid_tick", [-1, True, 2.5])
def test_complete_rejects_invalid_tick_without_mutation(task, invalid_tick):
    task.assign("RR-001", tick=2)
    task.start(tick=4)

    with pytest.raises(ValueError):
        task.complete(tick=invalid_tick)

    assert task.status == TaskStatus.IN_PROGRESS
    assert task.completed_tick is None
