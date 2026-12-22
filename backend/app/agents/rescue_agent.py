
from math import isfinite
from typing import Literal

from mesa.discrete_space import Cell, CellAgent


AgentRole = Literal["drone", "rescue_robot", "supply_unit"]

AgentStatus = Literal[
    "idle",
    "assigned",
    "moving",
    "working",
    "returning",
    "disabled",
]


class RescueAgent(CellAgent):
    """Base agent for SwarmOS disaster-response simulations."""

    def __init__(
        self,
        model,
        agent_id: str,
        role: AgentRole,
        battery: float = 100.0,
        health: float = 100.0,
    ) -> None:

        # Validate agent ID
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("Agent ID must be a non-empty string.")

        agent_id = agent_id.strip()

        # Prevent duplicate project-level IDs
        if any(
            getattr(existing_agent, "agent_id", None) == agent_id
            for existing_agent in model.agents
        ):
            raise ValueError(f"Agent ID '{agent_id}' already exists.")

        # Validate role
        if role not in ("drone", "rescue_robot", "supply_unit"):
            raise ValueError("Invalid agent role.")

        # Validate battery and health
        for name, value in (
            ("battery", battery),
            ("health", health),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or not 0 <= value <= 100
            ):
                raise ValueError(
                    f"{name.capitalize()} must be between 0 and 100."
                )

        # Register agent with Mesa
        super().__init__(model)

        self.agent_id = agent_id
        self.role = role
        self.battery = float(battery)
        self.health = float(health)
        self.status: AgentStatus = "idle"

    def place_at(self, cell: Cell) -> None:
        """Place this agent in a grid cell."""

        if not isinstance(cell, Cell):
            raise TypeError("Agent placement requires a valid grid cell.")

        self.move_to(cell)
