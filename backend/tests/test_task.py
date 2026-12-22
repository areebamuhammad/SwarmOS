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