
from collections import defaultdict, deque
from dataclasses import dataclass
from math import ceil

from backend.app.communication.message import CommunicationMessage
from backend.app.communication.network import CommunicationNetwork


@dataclass
class PendingDelivery:
    """A message waiting for its scheduled delivery tick."""

    due_tick: int
    sequence: int
    sender_id: str
    receiver_id: str
    message: CommunicationMessage


class MessageBus:
    """Schedules and delivers messages using simulated network latency."""

    def __init__(self, network: CommunicationNetwork) -> None:
        if not isinstance(network, CommunicationNetwork):
            raise TypeError("network must be a CommunicationNetwork.")

        self.network = network
        self.current_tick = 0

        self._queues: dict[str, deque[CommunicationMessage]] = defaultdict(deque)
        self._pending: list[PendingDelivery] = []
        self._scheduled_ids: set[str] = set()
        self._logged_ids: set[str] = set()
        self._delivery_log: list[CommunicationMessage] = []
        self._sequence = 0

    @property
    def delivery_log(self) -> tuple[CommunicationMessage, ...]:
        """Messages that have reached at least one receiver."""
        return tuple(self._delivery_log)

    @property
    def pending_deliveries(self) -> int:
        """Number of individual receiver deliveries still scheduled."""
        return len(self._pending)

    def send(self, message: CommunicationMessage) -> bool:
        if not isinstance(message, CommunicationMessage):
            raise TypeError("message must be a CommunicationMessage.")

        sender_id = message.sender_id

        if sender_id not in self.network.agents:
            raise ValueError(f"Unknown sender: {sender_id}")

        if message.message_id in self._scheduled_ids:
            return False

        if message.receiver_id is None:
            return self.broadcast(message)

        receiver_id = message.receiver_id

        if receiver_id not in self.network.agents:
            raise ValueError(f"Unknown receiver: {receiver_id}")

        if not self.network.has_connection(sender_id, receiver_id):
            return False

        self._schedule(message, receiver_id)
        self._scheduled_ids.add(message.message_id)
        return True

    def broadcast(self, message: CommunicationMessage) -> bool:
        if not isinstance(message, CommunicationMessage):
            raise TypeError("message must be a CommunicationMessage.")

        sender_id = message.sender_id

        if sender_id not in self.network.agents:
            raise ValueError(f"Unknown sender: {sender_id}")

        if message.message_id in self._scheduled_ids:
            return False

        if message.receiver_id is not None:
            raise ValueError("Broadcast messages must not specify a receiver.")

        neighbors = sorted(self.network.get_neighbors(sender_id))

        if not neighbors:
            return False

        for receiver_id in neighbors:
            self._schedule(message, receiver_id)

        self._scheduled_ids.add(message.message_id)
        return True

    def _schedule(
        self,
        message: CommunicationMessage,
        receiver_id: str,
    ) -> None:
        link = self.network.get_link(message.sender_id, receiver_id)

        delay = max(1, ceil(link.latency))

        self._sequence += 1

        self._pending.append(
            PendingDelivery(
                due_tick=self.current_tick + delay,
                sequence=self._sequence,
                sender_id=message.sender_id,
                receiver_id=receiver_id,
                message=message,
            )
        )

    def advance_tick(self) -> int:
        """Advance the clock and deliver messages whose latency has elapsed."""
        self.current_tick += 1

        remaining: list[PendingDelivery] = []
        delivered_count = 0

        due_messages = sorted(
            self._pending,
            key=lambda item: (item.due_tick, item.sequence),
        )

        for delivery in due_messages:
            if delivery.due_tick > self.current_tick:
                remaining.append(delivery)
                continue

            if not self.network.has_connection(
                delivery.sender_id,
                delivery.receiver_id,
            ):
                continue

            self._queues[delivery.receiver_id].append(delivery.message)
            delivered_count += 1

            message_id = delivery.message.message_id

            if message_id not in self._logged_ids:
                self._delivery_log.append(delivery.message)
                self._logged_ids.add(message_id)

        self._pending = remaining
        return delivered_count

    def receive(self, agent_id: str) -> list[CommunicationMessage]:
        if agent_id not in self.network.agents:
            raise ValueError(f"Unknown agent: {agent_id}")

        messages = list(self._queues[agent_id])
        self._queues[agent_id].clear()

        return messages

    def pending_count(self, agent_id: str) -> int:
        if agent_id not in self.network.agents:
            raise ValueError(f"Unknown agent: {agent_id}")

        return len(self._queues[agent_id])
