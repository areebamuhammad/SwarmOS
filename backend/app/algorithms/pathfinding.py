
import heapq
from itertools import count

from mesa.discrete_space import Cell

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.algorithms.movement import can_enter_terrain


def _belongs_to_world(agent: RescueAgent, cell: Cell) -> bool:
    """Check whether a cell belongs to the agent's simulation grid."""

    try:
        x, y = cell.coordinate
        return agent.model.grid[(x, y)] is cell
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def _heuristic(current: Cell, goal: Cell) -> int:
    """Calculate Manhattan distance between two grid cells."""

    current_x, current_y = current.coordinate
    goal_x, goal_y = goal.coordinate

    return abs(current_x - goal_x) + abs(current_y - goal_y)


def find_path(
    agent: RescueAgent,
    goal_cell: Cell,
) -> list[Cell] | None:
    """
    Find the shortest valid path using the A* algorithm.

    The returned path excludes the starting cell and includes the goal.

    Returns:
        A list of cells if a path exists.
        An empty list if the agent is already at the goal.
        None if no valid path exists.
    """

    if agent.cell is None:
        return None

    if not isinstance(goal_cell, Cell):
        return None

    start_cell = agent.cell

    if not _belongs_to_world(agent, goal_cell):
        return None

    if goal_cell is start_cell:
        return []

    # A* cannot plan a route into an occupied destination.
    if not goal_cell.is_empty:
        return None

    # Priority queue entries: (estimated_total_cost, tie_breaker, cell).
    sequence = count()
    open_set = []

    heapq.heappush(
        open_set,
        (_heuristic(start_cell, goal_cell), next(sequence), start_cell),
    )

    came_from: dict[Cell, Cell] = {}
    g_score: dict[Cell, int] = {start_cell: 0}

    while open_set:
        _, _, current_cell = heapq.heappop(open_set)

        # Goal reached: reconstruct the path.
        if current_cell is goal_cell:
            path = []

            while current_cell is not start_cell:
                path.append(current_cell)
                current_cell = came_from[current_cell]

            path.reverse()
            return path

        # Explore connected neighbouring cells.
        for neighbour in current_cell.connections.values():

            # Never enter an occupied cell.
            if not neighbour.is_empty:
                continue

            # Respect the agent's terrain permissions.
            if not can_enter_terrain(agent, neighbour):
                continue

            tentative_g_score = g_score[current_cell] + 1

            if tentative_g_score >= g_score.get(neighbour, float("inf")):
                continue

            came_from[neighbour] = current_cell
            g_score[neighbour] = tentative_g_score

            estimated_total = (
                tentative_g_score
                + _heuristic(neighbour, goal_cell)
            )

            heapq.heappush(
                open_set,
                (estimated_total, next(sequence), neighbour),
            )

    # No valid route was found.
    return None
