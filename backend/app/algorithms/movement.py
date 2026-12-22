
from mesa.discrete_space import Cell

from backend.app.agents.rescue_agent import RescueAgent


def move_agent(agent: RescueAgent, target_cell: Cell) -> bool:
    """
    Move an agent to a connected neighbouring cell.

    Returns:
        True if movement succeeds, otherwise False.
    """

    if agent.cell is None:
        return False

    if not isinstance(target_cell, Cell):
        return False

    current_cell = agent.cell

    # Agent cannot move to its current cell.
    if target_cell is current_cell:
        return False

    # Agent can only move to a directly connected cell.
    if target_cell not in current_cell.connections.values():
        return False

    # Do not allow movement into an occupied cell.
    if not target_cell.is_empty:
        return False

    # Perform movement using Mesa's movement API.
    agent.move_to(target_cell)

    return agent.cell is target_cell
