
import pytest

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.communication.message import MessageType
from backend.app.communication.message_bus import MessageBus
from backend.app.communication.network import CommunicationNetwork
from backend.app.coordination.message_driven import MessageDrivenAllocator
from backend.app.coordination.task import (
    Task,
    TaskPriority,
    TaskType,
)
from backend.app.coordination.task_manager import TaskManager
from backend.app.simulation.world import DisasterWorld


@pytest.fixture
def setup_protocol():
    world = DisasterWorld(width=6, height=6)
    manager = TaskManager()

    drone1 = RescueAgent(
        model=world,
        agent_id="DR-101",
        role="drone",
    )
    drone1.place_at(world.grid[(0, 0)])

    drone2 = RescueAgent(
        model=world,
        agent_id="DR-102",
        role="drone",
    )
    drone2.place_at(world.grid[(1, 0)])

    network = CommunicationNetwork()
    network.add_agent("DR-101")
    network.add_agent("DR-102")
    network.add_link("DR-101", "DR-102")

    bus = MessageBus(network, seed=42)

    task = Task(
        task_type=TaskType.SEARCH,
        location=(4, 4),
        priority=TaskPriority.HIGH,
        task_id="TASK-MD-001",
    )
    manager.register_task(task)

    allocator = MessageDrivenAllocator(
        task_manager=manager,
        message_bus=bus,
    )

    return {
        "world": world,
        "manager": manager,
        "agents": [drone1, drone2],
        "network": network,
        "bus": bus,
        "task": task,
        "allocator": allocator,
    }


def test_allocator_requires_task_manager():
    network = CommunicationNetwork()
    bus = MessageBus(network)

    with pytest.raises(TypeError):
        MessageDrivenAllocator("invalid", bus)


def test_allocator_requires_message_bus():
    manager = TaskManager()

    with pytest.raises(TypeError):
        MessageDrivenAllocator(manager, "invalid")


def test_start_requires_agent_list(setup_protocol):
    allocator = setup_protocol["allocator"]

    with pytest.raises(TypeError):
        allocator.start("invalid")


def test_start_rejects_invalid_agent_entries(setup_protocol):
    allocator = setup_protocol["allocator"]

    with pytest.raises(TypeError):
        allocator.start(["invalid"])


def test_start_sends_proposals_through_message_bus(
    setup_protocol,
):
    allocator = setup_protocol["allocator"]
    bus = setup_protocol["bus"]

    allocator.start(setup_protocol["agents"])

    assert bus.pending_deliveries > 0


def test_start_does_not_immediately_assign_task(
    setup_protocol,
):
    allocator = setup_protocol["allocator"]
    task = setup_protocol["task"]

    allocator.start(setup_protocol["agents"])

    assert task.assigned_agent_id is None
    assert task.status.value == "pending"


def test_agents_must_be_registered_on_network(
    setup_protocol,
):
    allocator = setup_protocol["allocator"]
    world = setup_protocol["world"]

    unregistered_agent = RescueAgent(
        model=world,
        agent_id="DR-UNREGISTERED",
        role="drone",
    )
    unregistered_agent.place_at(world.grid[(2, 2)])

    with pytest.raises(ValueError):
        allocator.start([unregistered_agent])


def test_step_requires_start(setup_protocol):
    allocator = setup_protocol["allocator"]

    with pytest.raises(RuntimeError):
        allocator.step()


def test_step_advances_communication_tick(setup_protocol):
    allocator = setup_protocol["allocator"]
    bus = setup_protocol["bus"]

    allocator.start(setup_protocol["agents"])
    allocator.step()

    assert bus.current_tick == 1


def test_step_delivers_proposals_to_agents(setup_protocol):
    allocator = setup_protocol["allocator"]

    allocator.start(setup_protocol["agents"])
    received = allocator.step()

    assert len(received["DR-101"]) == 1
    assert len(received["DR-102"]) == 1

    assert (
        received["DR-101"][0].message_type
        == MessageType.TASK_PROPOSAL
    )
    assert (
        received["DR-102"][0].message_type
        == MessageType.TASK_PROPOSAL
    )


def test_received_proposals_have_correct_sender(
    setup_protocol,
):
    allocator = setup_protocol["allocator"]

    allocator.start(setup_protocol["agents"])
    received = allocator.step()

    assert received["DR-101"][0].sender_id == "DR-102"
    assert received["DR-102"][0].sender_id == "DR-101"


def test_received_proposals_are_stored(setup_protocol):
    allocator = setup_protocol["allocator"]

    allocator.start(setup_protocol["agents"])
    allocator.step()

    stored = allocator.received_messages

    assert len(stored["DR-101"]) == 1
    assert len(stored["DR-102"]) == 1


def test_proposal_delivery_does_not_assign_task(
    setup_protocol,
):
    allocator = setup_protocol["allocator"]
    task = setup_protocol["task"]

    allocator.start(setup_protocol["agents"])
    allocator.step()

    assert task.assigned_agent_id is None
    assert task.status.value == "pending"


def test_allocator_finishes_after_all_messages_are_received(
    setup_protocol,
):
    allocator = setup_protocol["allocator"]

    allocator.start(setup_protocol["agents"])

    assert allocator.is_finished is False

    allocator.step()

    assert allocator.is_finished is False

    allocator.step()

    assert allocator.is_finished is True


def test_start_cannot_be_called_twice(setup_protocol):
    allocator = setup_protocol["allocator"]
    agents = setup_protocol["agents"]

    allocator.start(agents)

    with pytest.raises(RuntimeError):
        allocator.start(agents)


def test_agents_accept_valid_task_proposals(setup_protocol):
    allocator = setup_protocol["allocator"]

    allocator.start(setup_protocol["agents"])
    allocator.step()

    received = allocator.step()

    assert (
        received["DR-101"][0].message_type
        == MessageType.TASK_ACCEPTANCE
    )
    assert (
        received["DR-102"][0].message_type
        == MessageType.TASK_ACCEPTANCE
    )


def test_acceptance_messages_reference_original_proposal(
    setup_protocol,
):
    allocator = setup_protocol["allocator"]

    allocator.start(setup_protocol["agents"])
    proposals = allocator.step()
    responses = allocator.step()

    for agent_id in ("DR-101", "DR-102"):
        original_proposal = proposals[
            "DR-102" if agent_id == "DR-101" else "DR-101"
        ][0]

        response = responses[agent_id][0]

        assert response.payload["proposal_id"] == (
            original_proposal.payload["proposal_id"]
        )


def test_acceptance_leads_to_task_assignment(setup_protocol):
    allocator = setup_protocol["allocator"]
    task = setup_protocol["task"]

    allocator.start(setup_protocol["agents"])
    allocator.step()
    allocator.step()

    assert task.assigned_agent_id == "DR-102"
    assert task.status.value == "assigned"


def test_proposal_response_is_sent_to_original_sender(
    setup_protocol,
):
    allocator = setup_protocol["allocator"]

    allocator.start(setup_protocol["agents"])
    allocator.step()
    responses = allocator.step()

    assert responses["DR-101"][0].receiver_id == "DR-101"
    assert responses["DR-102"][0].receiver_id == "DR-102"


def test_allocator_waits_for_response_delivery(setup_protocol):
    allocator = setup_protocol["allocator"]

    allocator.start(setup_protocol["agents"])
    allocator.step()

    assert allocator.is_finished is False

    allocator.step()

    assert allocator.is_finished is True


def test_allocator_rejects_proposal_for_assigned_task(
    setup_protocol,
):
    allocator = setup_protocol["allocator"]
    manager = setup_protocol["manager"]
    task = setup_protocol["task"]

    allocator.start(setup_protocol["agents"])

    manager.assign_task(task.task_id, "DR-101")

    allocator.step()
    responses = allocator.step()

    assert (
        responses["DR-101"][0].message_type
        == MessageType.TASK_REJECTION
    )
    assert (
        responses["DR-102"][0].message_type
        == MessageType.TASK_REJECTION
    )


def test_duplicate_proposal_does_not_generate_duplicate_response(
    setup_protocol,
):
    allocator = setup_protocol["allocator"]
    bus = setup_protocol["bus"]

    allocator.start(setup_protocol["agents"])
    bus.advance_tick()

    proposal = bus.receive("DR-102")[0]

    allocator._respond_to_proposal("DR-102", proposal)

    pending_after_first_response = bus.pending_deliveries

    allocator._respond_to_proposal("DR-102", proposal)

    assert bus.pending_deliveries == pending_after_first_response
