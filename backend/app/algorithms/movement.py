
from mesa.discrete_space import Cell

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.simulation.world import TerrainType


# Ground agents can only enter these terrain types.
GROUND_ALLOWED_TERRAINS = {
    TerrainType.ROAD,
    TerrainType.RESCUE_ZONE,
    TerrainType.SUPPLY_STATION,
}


def can_enter_terrain(agent: RescueAgent, target_cell: Cell) -> bool:
    """
    Check whether an agent's role permits entry into the target terrain.

    Drones can fly over all terrain types in this 2D simulation.
    Ground agents must follow the allowed ground-terrain rules.
    """

    model = agent.model

    if not hasattr(model, "get_terrain"):
        return False

    try:
        x, y = target_cell.coordinate
        terrain = model.get_terrain(x, y)
    except (AttributeError, TypeError, ValueError):
        return False

    if agent.role == "drone":
        return True

    if agent.role in ("rescue_robot", "supply_unit"):
        return terrain in GROUND_ALLOWED_TERRAINS

    return False


def move_agent(agent: RescueAgent, target_cell: Cell) -> bool:
    """
    Move an agent to a connected neighbouring cell if movement is valid.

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

    # Target must belong to the same simulation grid.
    try:
        x, y = target_cell.coordinate
        if agent.model.grid[(x, y)] is not target_cell:
            return False
    except (AttributeError, KeyError, TypeError, ValueError):
        return False

    # Agent can only move to a directly connected neighbouring cell.
    if target_cell not in current_cell.connections.values():
        return False

    # Check terrain restrictions before attempting movement.
    if not can_enter_terrain(agent, target_cell):
        return False

    # Do not allow movement into an occupied cell.
    if not target_cell.is_empty:
        return False

    # Perform movement using Mesa's movement API.
    agent.move_to(target_cell)

    return agent.cell is target_cell
