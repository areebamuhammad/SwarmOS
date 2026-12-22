from collections import defaultdict, deque

from backend.app.communication.message import CommunicationMessage
from backend.app.communication.network import CommunicationNetwork


class MessageBus:
    """Handles simulated message delivery between connected agents."""

    def __init__(self, network: CommunicationNetwork) -> None:
        if not isinstance(network, CommunicationNetwork):
            raise TypeError("network must be a CommunicationNetwork.")

        self.network = network
        self._queues: dict[str, deque[CommunicationMessage]] = defaultdict(deque)
        self._delivered_ids: set[str] = set()
        self._delivery_log: list[CommunicationMessage] = []

    @property
    def delivery_log(self) -> tuple[CommunicationMessage, ...]:
        return tuple(self._delivery_log)

    def send(self, message: CommunicationMessage) -> bool:
        if not isinstance(message, CommunicationMessage):
            raise TypeError("message must be a CommunicationMessage.")

        sender_id = message.sender_id

        if sender_id not in self.network.agents:
            raise ValueError(f"Unknown sender: {sender_id}")

        if message.message_id in self._delivered_ids:
            return False

        if message.receiver_id is None:
            return self.broadcast(message)

        receiver_id = message.receiver_id

        if receiver_id not in self.network.agents:
            raise ValueError(f"Unknown receiver: {receiver_id}")

        if not self.network.has_connection(sender_id, receiver_id):
            return False

        self._queues[receiver_id].append(message)
        self._delivered_ids.add(message.message_id)
        self._delivery_log.append(message)

        return True

    def broadcast(self, message: CommunicationMessage) -> bool:
        if not isinstance(message, CommunicationMessage):
            raise TypeError("message must be a CommunicationMessage.")

        sender_id = message.sender_id

        if sender_id not in self.network.agents:
            raise ValueError(f"Unknown sender: {sender_id}")

        if message.message_id in self._delivered_ids:
            return False

        neighbors = self.network.get_neighbors(sender_id)

        if not neighbors:
            return False

        for receiver_id in sorted(neighbors):
            self._queues[receiver_id].append(message)

        self._delivered_ids.add(message.message_id)
        self._delivery_log.append(message)

        return True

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