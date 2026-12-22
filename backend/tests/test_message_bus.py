import pytest

from backend.app.communication.message import (
    CommunicationMessage,
    MessageType,
)
from backend.app.communication.message_bus import MessageBus
from backend.app.communication.network import CommunicationNetwork


@pytest.fixture
def setup_bus():
    network = CommunicationNetwork()

    network.add_agent("drone_01")
    network.add_agent("drone_02")
    network.add_agent("robot_01")

    network.add_link("drone_01", "robot_01")
    network.add_link("drone_01", "drone_02")

    bus = MessageBus(network)

    return network, bus


def create_message(sender="drone_01", receiver="robot_01"):
    return CommunicationMessage(
        sender_id=sender,
        receiver_id=receiver,
        message_type=MessageType.STATUS_UPDATE,
        payload={"status": "moving"},
    )


def test_message_bus_requires_valid_network():
    with pytest.raises(TypeError):
        MessageBus("invalid")


def test_message_bus_sends_direct_message(setup_bus):
    _, bus = setup_bus

    message = create_message()

    assert bus.send(message) is True
    assert bus.pending_count("robot_01") == 1


def test_message_bus_delivers_message_to_receiver(setup_bus):
    _, bus = setup_bus

    message = create_message()
    bus.send(message)

    received = bus.receive("robot_01")

    assert len(received) == 1
    assert received[0] is message


def test_message_bus_clears_queue_after_receive(setup_bus):
    _, bus = setup_bus

    bus.send(create_message())
    bus.receive("robot_01")

    assert bus.pending_count("robot_01") == 0


def test_message_bus_rejects_disconnected_delivery(setup_bus):
    network, bus = setup_bus

    network.set_link_status("drone_01", "robot_01", False)

    assert bus.send(create_message()) is False
    assert bus.pending_count("robot_01") == 0


def test_message_bus_rejects_unknown_sender(setup_bus):
    _, bus = setup_bus

    message = create_message(sender="unknown_agent")

    with pytest.raises(ValueError):
        bus.send(message)


def test_message_bus_rejects_unknown_receiver(setup_bus):
    _, bus = setup_bus

    message = create_message(receiver="unknown_agent")

    with pytest.raises(ValueError):
        bus.send(message)


def test_message_bus_rejects_invalid_message():
    network = CommunicationNetwork()
    bus = MessageBus(network)

    with pytest.raises(TypeError):
        bus.send("not a message")


def test_message_bus_broadcasts_to_connected_neighbors(setup_bus):
    _, bus = setup_bus

    message = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.EMERGENCY_ALERT,
        payload={"alert": "flood"},
    )

    assert bus.send(message) is True

    assert bus.pending_count("drone_02") == 1
    assert bus.pending_count("robot_01") == 1


def test_message_bus_broadcast_delivers_same_message(setup_bus):
    _, bus = setup_bus

    message = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.EMERGENCY_ALERT,
    )

    bus.broadcast(message)

    drone_messages = bus.receive("drone_02")
    robot_messages = bus.receive("robot_01")

    assert drone_messages[0] is message
    assert robot_messages[0] is message


def test_message_bus_broadcast_skips_disconnected_neighbors(setup_bus):
    network, bus = setup_bus

    network.set_link_status("drone_01", "robot_01", False)

    message = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.EMERGENCY_ALERT,
    )

    bus.broadcast(message)

    assert bus.pending_count("drone_02") == 1
    assert bus.pending_count("robot_01") == 0


def test_message_bus_rejects_duplicate_delivery(setup_bus):
    _, bus = setup_bus

    message = create_message()

    assert bus.send(message) is True
    assert bus.send(message) is False

    assert bus.pending_count("robot_01") == 1


def test_message_bus_rejects_duplicate_broadcast(setup_bus):
    _, bus = setup_bus

    message = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.EMERGENCY_ALERT,
    )

    assert bus.broadcast(message) is True
    assert bus.broadcast(message) is False

    assert bus.pending_count("robot_01") == 1
    assert bus.pending_count("drone_02") == 1


def test_message_bus_rejects_receive_from_unknown_agent(setup_bus):
    _, bus = setup_bus

    with pytest.raises(ValueError):
        bus.receive("unknown_agent")


def test_message_bus_rejects_pending_count_for_unknown_agent(setup_bus):
    _, bus = setup_bus

    with pytest.raises(ValueError):
        bus.pending_count("unknown_agent")


def test_message_bus_tracks_delivery_log(setup_bus):
    _, bus = setup_bus

    message = create_message()
    bus.send(message)

    assert len(bus.delivery_log) == 1
    assert bus.delivery_log[0] is message


def test_message_bus_exposes_delivery_log_as_tuple(setup_bus):
    _, bus = setup_bus

    assert isinstance(bus.delivery_log, tuple)


def test_message_bus_does_not_broadcast_without_neighbors():
    network = CommunicationNetwork()
    network.add_agent("drone_01")

    bus = MessageBus(network)

    message = CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.EMERGENCY_ALERT,
    )

    assert bus.broadcast(message) is False