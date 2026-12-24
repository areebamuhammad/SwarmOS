
from collections import defaultdict

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.algorithms.pathfinding import find_path
from backend.app.coordination.scoring import (
    TASK_ROLE_REQUIREMENTS as _CANONICAL_TASK_ROLE_REQUIREMENTS,
    agent_task_sort_key,
    is_role_compatible,
)
from backend.app.coordination.task import TaskStatus
from backend.app.coordination.task_manager import TaskManager


# Backward-compatible string-key view derived from scoring.TASK_ROLE_REQUIREMENTS.
TASK_ROLE_REQUIREMENTS = {
    task_type.value: role
    for task_type, role in _CANONICAL_TASK_ROLE_REQUIREMENTS.items()
}


class DecentralizedAllocator:
    """Proposal-based decentralized task allocation."""

    def __init__(self, task_manager: TaskManager) -> None:
        if not isinstance(task_manager, TaskManager):
            raise TypeError("A valid TaskManager is required.")

        self.task_manager = task_manager

    def allocate(
        self,
        agents: list[RescueAgent],
    ) -> list[tuple[str, str]]:
        """
        Let agents independently propose suitable tasks.

        Conflicting proposals are resolved using:
        1. Shortest valid path.
        2. Higher battery.
        3. Agent ID as deterministic tie-breaker.
        """

        if not isinstance(agents, list):
            raise TypeError("Agents must be provided as a list.")

        if any(not isinstance(agent, RescueAgent) for agent in agents):
            raise TypeError(
                "All entries must be valid RescueAgent objects."
            )

        assignments = []

        # Find the simulation world.
        simulation_world = next(
            (
                agent.model
                for agent in agents
                if agent.cell is not None
            ),
            None,
        )

        if simulation_world is None:
            return assignments

        # Keep only available agents from this world.
        available_agents = [
            agent
            for agent in agents
            if (
                agent.model is simulation_world
                and agent.cell is not None
                and agent.status == "idle"
                and agent.battery > 0
                and not any(
                    task.status in {
                        TaskStatus.ASSIGNED,
                        TaskStatus.IN_PROGRESS,
                    }
                    for task in self.task_manager.get_agent_tasks(
                        agent.agent_id
                    )
                )
            )
        ]

        pending_tasks = self.task_manager.list_tasks(
            status=TaskStatus.PENDING
        )

        # Each agent independently builds its task preferences.
        preferences = {}

        for agent in available_agents:
            agent_preferences = []

            for task in pending_tasks:

                if not is_role_compatible(agent, task):
                    continue

                try:
                    goal_cell = simulation_world.grid[task.location]
                except (AttributeError, IndexError, KeyError, TypeError):
                    continue

                path = find_path(agent, goal_cell)

                if path is None:
                    continue

                agent_preferences.append(
                    (
                        task,
                        len(path),
                    )
                )

            # Higher priority first, then shorter path.
            agent_preferences.sort(
                key=lambda item: (
                    -int(item[0].priority),
                    item[1],
                    item[0].task_id,
                )
            )

            preferences[agent.agent_id] = {
                "agent": agent,
                "tasks": agent_preferences,
                "next_index": 0,
            }

        assigned_agents = set()
        assigned_tasks = set()

        # Agents propose until no further proposals are possible.
        while True:

            proposals = defaultdict(list)

            for agent_id, data in preferences.items():

                if agent_id in assigned_agents:
                    continue

                tasks = data["tasks"]
                index = data["next_index"]

                # Skip tasks that another agent already claimed.
                while (
                    index < len(tasks)
                    and tasks[index][0].task_id in assigned_tasks
                ):
                    index += 1

                data["next_index"] = index

                if index >= len(tasks):
                    continue

                task, path_length = tasks[index]

                proposals[task.task_id].append(
                    (
                        *agent_task_sort_key(
                            path_length,
                            data["agent"].battery,
                            agent_id,
                        ),
                        data["agent"],
                        task,
                    )
                )

                data["next_index"] += 1

            if not proposals:
                break

            # Resolve competing proposals for each task.
            for task_id in sorted(proposals):

                if task_id in assigned_tasks:
                    continue

                competing_agents = proposals[task_id]

                winner = min(
                    competing_agents,
                    key=lambda proposal: proposal[:3],
                )

                selected_agent = winner[3]
                selected_task = winner[4]

                # Claim the task through the shared task registry.
                self.task_manager.assign_task(
                    selected_task.task_id,
                    selected_agent.agent_id,
                )

                selected_agent.status = "assigned"

                assigned_agents.add(selected_agent.agent_id)
                assigned_tasks.add(selected_task.task_id)

                assignments.append(
                    (
                        selected_task.task_id,
                        selected_agent.agent_id,
                    )
                )

        return assignments
