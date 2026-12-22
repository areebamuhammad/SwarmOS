
from uuid import uuid4

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.algorithms.pathfinding import find_path
from backend.app.communication.message import (
    CommunicationMessage,
    MessageType,
)
from backend.app.communication.message_bus import MessageBus
from backend.app.coordination.task import TaskStatus
from backend.app.coordination.task_manager import TaskManager


TASK_ROLE_REQUIREMENTS = {
    "search": "drone",
    "rescue": "rescue_robot",
    "supply_delivery": "supply_unit",
}


class MessageDrivenAllocator:
    """Coordinates task proposals through simulated agent messages."""

    def __init__(
        self,
        task_manager: TaskManager,
        message_bus: MessageBus,
    ) -> None:
        if not isinstance(task_manager, TaskManager):
            raise TypeError("A valid TaskManager is required.")

        if not isinstance(message_bus, MessageBus):
            raise TypeError("A valid MessageBus is required.")

        self.task_manager = task_manager
        self.message_bus = message_bus

        self._agents: dict[str, RescueAgent] = {}
        self._received_messages: dict[
            str, list[CommunicationMessage]
        ] = {}
        self._started = False

    @property
    def received_messages(
        self,
    ) -> dict[str, tuple[CommunicationMessage, ...]]:
        """Return messages received by each participating agent."""
        return {
            agent_id: tuple(messages)
            for agent_id, messages in self._received_messages.items()
        }

    @property
    def is_finished(self) -> bool:
        """Check whether the current proposal-delivery phase is idle."""
        if not self._started:
            return False

        if self.message_bus.pending_deliveries > 0:
            return False

        return all(
            self.message_bus.pending_count(agent_id) == 0
            for agent_id in self._agents
        )

    def start(
        self,
        agents: list[RescueAgent],
    ) -> int:
        """
        Generate and broadcast locally evaluated task proposals.

        Returns the number of proposals successfully scheduled.
        """

        if self._started:
            raise RuntimeError("This allocation round has already started.")

        if not isinstance(agents, list):
            raise TypeError("Agents must be provided as a list.")

        if any(not isinstance(agent, RescueAgent) for agent in agents):
            raise TypeError(
                "All entries must be valid RescueAgent objects."
            )

        agent_ids = [agent.agent_id for agent in agents]

        if len(agent_ids) != len(set(agent_ids)):
            raise ValueError("Agent IDs must be unique.")

        registered_agents = self.message_bus.network.agents

        for agent in agents:
            if agent.agent_id not in registered_agents:
                raise ValueError(
                    f"Agent '{agent.agent_id}' is not registered "
                    "on the communication network."
                )

        self._agents = {
            agent.agent_id: agent
            for agent in agents
        }

        self._received_messages = {
            agent.agent_id: []
            for agent in agents
        }

        self._started = True

        simulation_world = next(
            (
                agent.model
                for agent in agents
                if agent.cell is not None
            ),
            None,
        )

        if simulation_world is None:
            return 0

        pending_tasks = self.task_manager.list_tasks(
            status=TaskStatus.PENDING
        )

        scheduled_count = 0

        for agent in agents:
            if (
                agent.model is not simulation_world
                or agent.cell is None
                or agent.status != "idle"
                or agent.battery <= 0
            ):
                continue

            if self.task_manager.get_agent_tasks(agent.agent_id):
                active_tasks = [
                    task
                    for task in self.task_manager.get_agent_tasks(
                        agent.agent_id
                    )
                    if task.status in {
                        TaskStatus.ASSIGNED,
                        TaskStatus.IN_PROGRESS,
                    }
                ]

                if active_tasks:
                    continue

            for task in pending_tasks:
                required_role = TASK_ROLE_REQUIREMENTS.get(
                    task.task_type.value
                )

                if agent.role != required_role:
                    continue

                try:
                    goal_cell = simulation_world.grid[task.location]
                except (AttributeError, IndexError, KeyError, TypeError):
                    continue

                path = find_path(agent, goal_cell)

                if path is None:
                    continue

                message = CommunicationMessage(
                    sender_id=agent.agent_id,
                    receiver_id=None,
                    message_type=MessageType.TASK_PROPOSAL,
                    payload={
                        "proposal_id": str(uuid4()),
                        "task_id": task.task_id,
                        "proposed_agent_id": agent.agent_id,
                        "task_priority": int(task.priority),
                        "path_length": len(path),
                        "battery": agent.battery,
                        "created_tick": self.message_bus.current_tick,
                    },
                )

                if self.message_bus.broadcast(message):
                    scheduled_count += 1

        return scheduled_count

    def step(
        self,
    ) -> dict[str, list[CommunicationMessage]]:
        """
        Advance one communication tick and collect delivered proposals.

        This phase only collects messages. It does not assign tasks yet.
        """

        if not self._started:
            raise RuntimeError(
                "Call start() before advancing the allocator."
            )

        self.message_bus.advance_tick()

        received = {}

        for agent_id in sorted(self._agents):
            messages = self.message_bus.receive(agent_id)

            self._received_messages[agent_id].extend(messages)
            received[agent_id] = messages

        return received
