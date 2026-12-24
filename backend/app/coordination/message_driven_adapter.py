from backend.app.agents.rescue_agent import RescueAgent
from backend.app.communication.message_bus import MessageBus
from backend.app.coordination.message_driven import MessageDrivenAllocator
from backend.app.coordination.task import TaskStatus
from backend.app.coordination.task_manager import TaskManager


class MessageDrivenAllocatorAdapter:
    """Adapt single-round MessageDrivenAllocator to SimulationEngine's protocol."""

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
        self._active_round: MessageDrivenAllocator | None = None

    @property
    def is_round_active(self) -> bool:
        """Return True if a communication allocation round is in progress."""
        return (
            self._active_round is not None
            and not self._active_round.is_finished
        )

    def _can_start_round(self, agents: list[RescueAgent]) -> bool:
        """Check whether pending tasks and eligible idle agents exist."""
        has_pending = bool(
            self.task_manager.list_tasks(status=TaskStatus.PENDING)
        )
        has_idle = any(
            agent.status == "idle"
            and agent.cell is not None
            and agent.battery > 0
            for agent in agents
        )
        return has_pending and has_idle

    def allocate(
        self,
        agents: list[RescueAgent],
    ) -> list[tuple[str, str]]:
        """Start or advance one message-driven allocation round.

        Returns only (task_id, agent_id) pairs newly assigned during this call.
        """
        if not isinstance(agents, list):
            raise TypeError("Agents must be provided as a list.")

        if any(not isinstance(agent, RescueAgent) for agent in agents):
            raise TypeError(
                "All entries must be valid RescueAgent objects."
            )

        already_assigned = {
            task.task_id
            for task in self.task_manager.list_tasks(
                status=TaskStatus.ASSIGNED
            )
        }

        if self._active_round is None or self._active_round.is_finished:
            if not self._can_start_round(agents):
                self._active_round = None
                return []

            round_allocator = MessageDrivenAllocator(
                task_manager=self.task_manager,
                message_bus=self.message_bus,
            )
            scheduled = round_allocator.start(agents)
            if scheduled == 0:
                self._active_round = None
                return []

            self._active_round = round_allocator
            return []

        self._active_round.step()
        if self._active_round.is_finished:
            self._active_round = None

        return [
            (task.task_id, task.assigned_agent_id)
            for task in self.task_manager.list_tasks(
                status=TaskStatus.ASSIGNED
            )
            if (
                task.task_id not in already_assigned
                and task.assigned_agent_id is not None
            )
        ]
