from math import isfinite

from backend.app.communication.message_bus import MessageBus
from backend.app.communication.network import CommunicationNetwork


class LiveCommunicationCoordinator:
    """Manage the communication network and message bus for live simulation."""

    def __init__(
        self,
        latency: float = 1.0,
        reliability: float = 1.0,
        seed: int | None = 42,
    ) -> None:
        if (
            isinstance(latency, bool)
            or not isinstance(latency, (int, float))
            or not isfinite(latency)
            or latency < 0
        ):
            raise ValueError("latency must be finite and non-negative.")

        if (
            isinstance(reliability, bool)
            or not isinstance(reliability, (int, float))
            or not isfinite(reliability)
            or not 0.0 <= reliability <= 1.0
        ):
            raise ValueError("reliability must be between 0 and 1.")

        if seed is not None and (
            isinstance(seed, bool) or not isinstance(seed, int)
        ):
            raise TypeError("seed must be an integer or None.")

        self.latency = float(latency)
        self.reliability = float(reliability)
        self.seed = seed

        self._create_network()

    def _create_network(self) -> None:
        """Create a fresh network and its associated message bus."""
        self.network = CommunicationNetwork()
        self.message_bus = MessageBus(
            network=self.network,
            seed=self.seed,
        )

    def register_agent(self, agent_id: str) -> None:
        """Register an agent and connect it to all existing agents."""
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")

        agent_id = agent_id.strip()

        if agent_id in self.network.agents:
            raise ValueError(f"Agent '{agent_id}' is already registered.")

        existing_agents = sorted(self.network.agents)

        self.network.add_agent(agent_id)

        for existing_id in existing_agents:
            self.network.add_link(
                agent_a=agent_id,
                agent_b=existing_id,
                latency=self.latency,
                reliability=self.reliability,
            )

    def reset(self) -> None:
        """Replace the network and message bus with fresh instances."""
        self._create_network()