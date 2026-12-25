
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


def create_broadcast():
    return CommunicationMessage(
        sender_id="drone_01",
        message_type=MessageType.EMERGENCY_ALERT,
        payload={"alert": "flood"},
    )


def test_message_bus_requires_valid_network():
    with pytest.raises(TypeError):
        MessageBus("invalid")


def test_message_bus_schedules_direct_message(setup_bus):
    _, bus = setup_bus

    assert bus.send(create_message()) is True
    assert bus.pending_deliveries == 1
    assert bus.pending_count("robot_01") == 0


def test_message_is_delivered_after_one_tick(setup_bus):
    _, bus = setup_bus
    message = create_message()

    bus.send(message)

    assert bus.advance_tick() == 1

    received = bus.receive("robot_01")
    assert received == [message]
    assert received[0] is message


def test_message_is_not_delivered_before_tick(setup_bus):
    _, bus = setup_bus

    bus.send(create_message())

    assert bus.receive("robot_01") == []


def test_message_queue_clears_after_receive(setup_bus):
    _, bus = setup_bus

    bus.send(create_message())
    bus.advance_tick()
    bus.receive("robot_01")

    assert bus.pending_count("robot_01") == 0


def test_disconnected_delivery_is_rejected(setup_bus):
    network, bus = setup_bus

    network.set_link_status("drone_01", "robot_01", False)

    assert bus.send(create_message()) is False
    assert bus.pending_deliveries == 0


def test_message_is_dropped_if_link_fails_before_delivery(setup_bus):
    network, bus = setup_bus

    network.get_link("drone_01", "robot_01").latency = 2
    bus.send(create_message())

    network.set_link_status("drone_01", "robot_01", False)

    assert bus.advance_tick() == 0
    assert bus.advance_tick() == 0
    assert bus.receive("robot_01") == []
    assert bus.pending_deliveries == 0


def test_message_bus_rejects_unknown_sender(setup_bus):
    _, bus = setup_bus

    with pytest.raises(ValueError):
        bus.send(create_message(sender="unknown_agent"))


def test_message_bus_rejects_unknown_receiver(setup_bus):
    _, bus = setup_bus

    with pytest.raises(ValueError):
        bus.send(create_message(receiver="unknown_agent"))


def test_message_bus_rejects_invalid_message():
    network = CommunicationNetwork()
    bus = MessageBus(network)

    with pytest.raises(TypeError):
        bus.send("not a message")


def test_broadcast_schedules_messages_for_neighbors(setup_bus):
    _, bus = setup_bus

    message = create_broadcast()

    assert bus.send(message) is True
    assert bus.pending_deliveries == 2

    assert bus.pending_count("drone_02") == 0
    assert bus.pending_count("robot_01") == 0


def test_broadcast_delivers_to_all_neighbors(setup_bus):
    _, bus = setup_bus

    message = create_broadcast()
    bus.broadcast(message)

    assert bus.advance_tick() == 2

    drone_messages = bus.receive("drone_02")
    robot_messages = bus.receive("robot_01")

    assert drone_messages == [message]
    assert robot_messages == [message]
    assert drone_messages[0] is robot_messages[0]


def test_broadcast_skips_disconnected_neighbors(setup_bus):
    network, bus = setup_bus

    network.set_link_status("drone_01", "robot_01", False)

    assert bus.broadcast(create_broadcast()) is True
    assert bus.pending_deliveries == 1

    assert bus.advance_tick() == 1
    assert bus.receive("drone_02") != []
    assert bus.receive("robot_01") == []


def test_duplicate_direct_message_is_rejected(setup_bus):
    _, bus = setup_bus
    message = create_message()

    assert bus.send(message) is True
    assert bus.send(message) is False

    assert bus.pending_deliveries == 1

    bus.advance_tick()
    assert bus.pending_count("robot_01") == 1


def test_duplicate_broadcast_is_rejected(setup_bus):
    _, bus = setup_bus
    message = create_broadcast()

    assert bus.broadcast(message) is True
    assert bus.broadcast(message) is False

    assert bus.pending_deliveries == 2


def test_broadcast_rejects_message_with_direct_receiver(setup_bus):
    _, bus = setup_bus

    with pytest.raises(ValueError):
        bus.broadcast(create_message())


def test_receive_rejects_unknown_agent(setup_bus):
    _, bus = setup_bus

    with pytest.raises(ValueError):
        bus.receive("unknown_agent")


def test_pending_count_rejects_unknown_agent(setup_bus):
    _, bus = setup_bus

    with pytest.raises(ValueError):
        bus.pending_count("unknown_agent")


def test_delivery_log_tracks_delivered_messages(setup_bus):
    _, bus = setup_bus
    message = create_message()

    bus.send(message)

    assert bus.delivery_log == ()

    bus.advance_tick()

    assert len(bus.delivery_log) == 1
    assert bus.delivery_log[0] is message


def test_delivery_log_is_a_tuple(setup_bus):
    _, bus = setup_bus

    assert isinstance(bus.delivery_log, tuple)


def test_broadcast_without_neighbors_fails():
    network = CommunicationNetwork()
    network.add_agent("drone_01")

    bus = MessageBus(network)

    assert bus.broadcast(create_broadcast()) is False


def test_latency_of_two_ticks(setup_bus):
    network, bus = setup_bus
    network.get_link("drone_01", "robot_01").latency = 2

    message = create_message()
    bus.send(message)

    assert bus.advance_tick() == 0
    assert bus.receive("robot_01") == []

    assert bus.advance_tick() == 1
    assert bus.receive("robot_01") == [message]


def test_fractional_latency_rounds_up(setup_bus):
    network, bus = setup_bus
    network.get_link("drone_01", "robot_01").latency = 1.5

    message = create_message()
    bus.send(message)

    assert bus.advance_tick() == 0
    assert bus.advance_tick() == 1
    assert bus.receive("robot_01") == [message]


def test_zero_latency_uses_one_tick(setup_bus):
    network, bus = setup_bus
    network.get_link("drone_01", "robot_01").latency = 0

    message = create_message()
    bus.send(message)

    assert bus.advance_tick() == 1
    assert bus.receive("robot_01") == [message]


def test_broadcast_uses_individual_link_latencies(setup_bus):
    network, bus = setup_bus

    network.get_link("drone_01", "robot_01").latency = 2
    network.get_link("drone_01", "drone_02").latency = 1

    message = create_broadcast()
    bus.broadcast(message)

    assert bus.advance_tick() == 1
    assert bus.receive("drone_02") == [message]
    assert bus.receive("robot_01") == []

    assert bus.advance_tick() == 1
    assert bus.receive("robot_01") == [message]


def test_advance_tick_updates_clock(setup_bus):
    _, bus = setup_bus

    assert bus.current_tick == 0

    bus.advance_tick()
    assert bus.current_tick == 1

    bus.advance_tick()
    assert bus.current_tick == 2


# Packet-loss and reproducibility tests


def test_message_bus_accepts_seed(setup_bus):
    network, _ = setup_bus

    bus = MessageBus(network, seed=42)

    assert bus.current_tick == 0


def test_message_bus_rejects_invalid_seed(setup_bus):
    network, _ = setup_bus

    with pytest.raises(TypeError):
        MessageBus(network, seed="invalid")


def test_reliability_one_guarantees_delivery(setup_bus):
    network, _ = setup_bus
    network.get_link("drone_01", "robot_01").reliability = 1.0

    bus = MessageBus(network, seed=42)
    message = create_message()

    bus.send(message)

    assert bus.advance_tick() == 1
    assert bus.receive("robot_01") == [message]
    assert bus.packet_loss_count == 0


def test_reliability_zero_always_drops_message(setup_bus):
    network, _ = setup_bus
    network.get_link("drone_01", "robot_01").reliability = 0.0

    bus = MessageBus(network, seed=42)

    bus.send(create_message())

    assert bus.advance_tick() == 0
    assert bus.receive("robot_01") == []
    assert bus.packet_loss_count == 1


def test_packet_loss_count_tracks_lost_deliveries(setup_bus):
    network, _ = setup_bus
    network.get_link("drone_01", "robot_01").reliability = 0.0

    bus = MessageBus(network, seed=42)

    bus.send(create_message())
    bus.advance_tick()

    assert bus.packet_loss_count == 1


def test_broadcast_tracks_packet_loss_per_receiver(setup_bus):
    network, _ = setup_bus

    network.get_link("drone_01", "robot_01").reliability = 0.0
    network.get_link("drone_01", "drone_02").reliability = 1.0

    bus = MessageBus(network, seed=42)
    message = create_broadcast()

    bus.broadcast(message)

    assert bus.advance_tick() == 1
    assert bus.receive("drone_02") == [message]
    assert bus.receive("robot_01") == []
    assert bus.packet_loss_count == 1


def test_same_seed_produces_same_delivery_results():
    def run_experiment():
        network = CommunicationNetwork()
        network.add_agent("drone_01")
        network.add_agent("robot_01")
        network.add_link(
            "drone_01",
            "robot_01",
            reliability=0.5,
        )

        bus = MessageBus(network, seed=123)

        for _ in range(20):
            bus.send(create_message())

        results = []

        for _ in range(20):
            results.append(bus.advance_tick())

        return results, bus.packet_loss_count

    assert run_experiment() == run_experiment()


def test_delivered_count_tracks_each_receiver_while_delivery_log_is_unique(
    setup_bus,
):
    _, bus = setup_bus
    broadcast = create_broadcast()

    assert bus.delivered_count == 0
    bus.broadcast(broadcast)
    assert bus.delivered_count == 0

    assert bus.advance_tick() == 2
    assert bus.delivered_count == 2
    assert len(bus.delivery_log) == 1
    assert bus.delivery_log[0] is broadcast

    direct = create_message()
    bus.send(direct)
    assert bus.advance_tick() == 1
    assert bus.delivered_count == 3
    assert len(bus.delivery_log) == 2
