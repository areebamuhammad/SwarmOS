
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
        self._responded_proposals: set[tuple[str, str]] = set()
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
        """Check whether all proposal and response messages are delivered."""
        if not self._started:
            return False

        if self.message_bus.pending_deliveries > 0:
            return False

        return all(
            self.message_bus.pending_count(agent_id) == 0
            for agent_id in self._agents
        )

    def start(self, agents: list[RescueAgent]) -> int:
        """Generate and broadcast locally evaluated task proposals."""

        if self._started:
            raise RuntimeError(
                "This allocation round has already started."
            )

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
                except (
                    AttributeError,
                    IndexError,
                    KeyError,
                    TypeError,
                ):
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

    def _validate_proposal(
        self,
        message: CommunicationMessage,
    ) -> tuple[bool, str]:
        """Validate a proposal against the current simulation state."""

        payload = message.payload

        proposal_id = payload.get("proposal_id")
        task_id = payload.get("task_id")
        proposed_agent_id = payload.get("proposed_agent_id")

        if not isinstance(proposal_id, str) or not proposal_id.strip():
            return False, "Invalid proposal ID."

        if not isinstance(task_id, str) or not task_id.strip():
            return False, "Invalid task ID."

        if proposed_agent_id != message.sender_id:
            return False, "Proposal sender does not match candidate."

        candidate = self._agents.get(proposed_agent_id)

        if candidate is None:
            return False, "Proposing agent is not registered."

        task = self.task_manager.get_task(task_id)

        if task is None:
            return False, "Task does not exist."

        if task.status != TaskStatus.PENDING:
            return False, "Task is no longer pending."

        required_role = TASK_ROLE_REQUIREMENTS.get(
            task.task_type.value
        )

        if candidate.role != required_role:
            return False, "Candidate role is incompatible."

        if (
            candidate.cell is None
            or candidate.status != "idle"
            or candidate.battery <= 0
        ):
            return False, "Candidate is not available."

        active_tasks = [
            assigned_task
            for assigned_task in self.task_manager.get_agent_tasks(
                candidate.agent_id
            )
            if assigned_task.status in {
                TaskStatus.ASSIGNED,
                TaskStatus.IN_PROGRESS,
            }
        ]

        if active_tasks:
            return False, "Candidate already has an active task."

        simulation_world = next(
            (
                agent.model
                for agent in self._agents.values()
                if agent.cell is not None
            ),
            None,
        )

        if candidate.model is not simulation_world:
            return False, "Candidate belongs to another simulation world."

        try:
            goal_cell = candidate.model.grid[task.location]
        except (
            AttributeError,
            IndexError,
            KeyError,
            TypeError,
        ):
            return False, "Task location is invalid."

        path = find_path(candidate, goal_cell)

        if path is None:
            return False, "No valid path to the task."

        path_length = payload.get("path_length")

        if (
            isinstance(path_length, bool)
            or not isinstance(path_length, int)
            or path_length != len(path)
        ):
            return False, "Proposal path length is invalid."

        task_priority = payload.get("task_priority")

        if (
            isinstance(task_priority, bool)
            or not isinstance(task_priority, int)
            or task_priority != int(task.priority)
        ):
            return False, "Proposal priority is invalid."

        proposed_battery = payload.get("battery")

        if (
            isinstance(proposed_battery, bool)
            or not isinstance(proposed_battery, (int, float))
            or proposed_battery != candidate.battery
        ):
            return False, "Proposal battery value is invalid."

        return True, "Proposal validated."

    def _respond_to_proposal(
        self,
        receiver_id: str,
        message: CommunicationMessage,
    ) -> None:
        """Send one acceptance or rejection to the original proposer."""

        if message.message_type != MessageType.TASK_PROPOSAL:
            return

        proposal_id = message.payload.get("proposal_id")

        if not isinstance(proposal_id, str) or not proposal_id.strip():
            return

        response_key = (receiver_id, proposal_id)

        if response_key in self._responded_proposals:
            return

        is_valid, reason = self._validate_proposal(message)

        response_type = (
            MessageType.TASK_ACCEPTANCE
            if is_valid
            else MessageType.TASK_REJECTION
        )

        response = CommunicationMessage(
            sender_id=receiver_id,
            receiver_id=message.sender_id,
            message_type=response_type,
            payload={
                "proposal_id": proposal_id,
                "task_id": message.payload.get("task_id"),
                "proposed_agent_id": message.sender_id,
                "reason": reason,
            },
        )

        if self.message_bus.send(response):
            self._responded_proposals.add(response_key)

    def step(
        self,
    ) -> dict[str, list[CommunicationMessage]]:
        """Advance one tick, collect messages and respond to proposals."""

        if not self._started:
            raise RuntimeError(
                "Call start() before advancing the allocator."
            )

        self.message_bus.advance_tick()

        received: dict[str, list[CommunicationMessage]] = {}

        for agent_id in sorted(self._agents):
            messages = self.message_bus.receive(agent_id)

            self._received_messages[agent_id].extend(messages)
            received[agent_id] = messages

            for message in messages:
                self._respond_to_proposal(agent_id, message)

        return received
