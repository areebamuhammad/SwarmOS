from backend.app.agents.rescue_agent import RescueAgent
from backend.app.algorithms.pathfinding import find_path
from backend.app.coordination.task import TaskStatus, TaskType
from backend.app.coordination.task_manager import TaskManager


# Initial role-to-task compatibility rules.
TASK_ROLE_REQUIREMENTS = {
    TaskType.SEARCH: "drone",
    TaskType.RESCUE: "rescue_robot",
    TaskType.SUPPLY_DELIVERY: "supply_unit",
}


class CentralizedAllocator:
    """Greedy centralized task allocation for SwarmOS."""

    def __init__(self, task_manager: TaskManager) -> None:
        if not isinstance(task_manager, TaskManager):
            raise TypeError("A valid TaskManager is required.")

        self.task_manager = task_manager

    def allocate(
        self,
        agents: list[RescueAgent],
    ) -> list[tuple[str, str]]:
        """
        Assign pending tasks to the most suitable available agents.

        Selection order:
        1. Higher-priority tasks first.
        2. Compatible agents only.
        3. Agents from the same simulation world.
        4. Shortest valid A* path.
        5. Higher battery when path lengths are equal.
        6. Agent ID as a deterministic tie-breaker.

        Returns:
            List of (task_id, agent_id) assignments.
        """

        if not isinstance(agents, list):
            raise TypeError("Agents must be provided as a list.")

        if any(not isinstance(agent, RescueAgent) for agent in agents):
            raise TypeError(
                "All entries must be valid RescueAgent objects."
            )

        assignments = []

        # Process higher-priority tasks first.
        pending_tasks = sorted(
            self.task_manager.list_tasks(
                status=TaskStatus.PENDING
            ),
            key=lambda task: (
                -int(task.priority),
                task.task_id,
            ),
        )

        # An allocator must not mix separate simulation worlds.
        simulation_world = None

        for agent in agents:
            if agent.cell is not None:
                simulation_world = agent.model
                break

        if simulation_world is None:
            return assignments

        # Ignore agents belonging to other simulation worlds.
        valid_agents = [
            agent
            for agent in agents
            if agent.model is simulation_world
        ]

        for task in pending_tasks:

            required_role = TASK_ROLE_REQUIREMENTS[task.task_type]

            candidates = []

            for agent in valid_agents:

                # Only idle agents can receive assignments.
                if agent.status != "idle":
                    continue

                # Check task-agent compatibility.
                if agent.role != required_role:
                    continue

                # Agent must have a valid grid position.
                if agent.cell is None:
                    continue

                # Agents must have enough battery to be considered.
                if agent.battery <= 0:
                    continue

                # Check whether the destination exists in this world.
                try:
                    goal_cell = simulation_world.grid[task.location]
                except (AttributeError, IndexError, KeyError, TypeError):
                    continue

                # Calculate a valid route without moving the agent.
                path = find_path(agent, goal_cell)

                if path is None:
                    continue

                # Shortest path, then higher battery, then agent ID.
                candidates.append(
                    (
                        len(path),
                        -agent.battery,
                        agent.agent_id,
                        agent,
                    )
                )

            if not candidates:
                continue

            candidates.sort(key=lambda candidate: candidate[:3])

            selected_agent = candidates[0][3]

            # Register assignment through TaskManager.
            self.task_manager.assign_task(
                task.task_id,
                selected_agent.agent_id,
            )

            selected_agent.status = "assigned"

            assignments.append(
                (task.task_id, selected_agent.agent_id)
            )

        return assignments