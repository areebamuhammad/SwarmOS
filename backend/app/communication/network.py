from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass
class NetworkLink:
    """Represents a communication connection between two agents."""

    agent_a: str
    agent_b: str
    latency: float = 1.0
    reliability: float = 1.0
    active: bool = True

    def __post_init__(self) -> None:
        if not self.agent_a.strip() or not self.agent_b.strip():
            raise ValueError("Agent IDs cannot be empty.")

        if self.agent_a == self.agent_b:
            raise ValueError("An agent cannot connect to itself.")

        if not isfinite(self.latency) or self.latency < 0:
            raise ValueError("Latency must be a finite non-negative number.")

        if (
            not isfinite(self.reliability)
            or not 0.0 <= self.reliability <= 1.0
        ):
            raise ValueError("Reliability must be between 0 and 1.")


class CommunicationNetwork:
    """Manages simulated communication links between agents."""

    def __init__(self) -> None:
        self._agents: set[str] = set()
        self._links: dict[frozenset[str], NetworkLink] = {}

    @property
    def agents(self) -> set[str]:
        return set(self._agents)

    @property
    def links(self) -> tuple[NetworkLink, ...]:
        return tuple(self._links.values())

    def add_agent(self, agent_id: str) -> None:
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")

        self._agents.add(agent_id.strip())

    def add_link(
        self,
        agent_a: str,
        agent_b: str,
        latency: float = 1.0,
        reliability: float = 1.0,
    ) -> NetworkLink:
        agent_a = self._validate_agent(agent_a)
        agent_b = self._validate_agent(agent_b)

        if agent_a == agent_b:
            raise ValueError("An agent cannot connect to itself.")

        link = NetworkLink(
            agent_a=agent_a,
            agent_b=agent_b,
            latency=latency,
            reliability=reliability,
        )

        self._links[frozenset((agent_a, agent_b))] = link
        return link

    def has_connection(self, agent_a: str, agent_b: str) -> bool:
        key = frozenset((agent_a, agent_b))
        link = self._links.get(key)
        return link is not None and link.active

    def set_link_status(
        self,
        agent_a: str,
        agent_b: str,
        active: bool,
    ) -> None:
        link = self._get_link(agent_a, agent_b)
        link.active = active

    def remove_link(self, agent_a: str, agent_b: str) -> None:
        key = frozenset((agent_a, agent_b))

        if key not in self._links:
            raise ValueError("Communication link does not exist.")

        del self._links[key]

    def get_neighbors(self, agent_id: str) -> set[str]:
        agent_id = self._validate_agent(agent_id)
        neighbors: set[str] = set()

        for link in self._links.values():
            if not link.active:
                continue

            if link.agent_a == agent_id:
                neighbors.add(link.agent_b)
            elif link.agent_b == agent_id:
                neighbors.add(link.agent_a)

        return neighbors

    def get_link(
        self,
        agent_a: str,
        agent_b: str,
    ) -> NetworkLink:
        return self._get_link(agent_a, agent_b)

    def _validate_agent(self, agent_id: str) -> str:
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")

        agent_id = agent_id.strip()

        if agent_id not in self._agents:
            raise ValueError(f"Unknown agent: {agent_id}")

        return agent_id

    def _get_link(
        self,
        agent_a: str,
        agent_b: str,
    ) -> NetworkLink:
        agent_a = self._validate_agent(agent_a)
        agent_b = self._validate_agent(agent_b)

        link = self._links.get(frozenset((agent_a, agent_b)))

        if link is None:
            raise ValueError("Communication link does not exist.")

        return link