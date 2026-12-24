
from backend.app.simulation.world import DisasterWorld, TerrainType


def _paint_rectangle(
    world: DisasterWorld,
    x_start: int,
    y_start: int,
    x_end: int,
    y_end: int,
    terrain: TerrainType,
) -> None:
    """Paint a rectangular terrain area, clipped to world boundaries."""

    for x in range(x_start, min(x_end + 1, world.width)):
        for y in range(y_start, min(y_end + 1, world.height)):
            if x >= 0 and y >= 0:
                world.set_terrain(x, y, terrain)


def initialize_disaster_terrain(world: DisasterWorld) -> None:
    """
    Build a deterministic disaster-response environment.

    The default DisasterWorld remains an all-road grid.
    This layout is applied explicitly to the production simulation.
    """

    # Damaged and intact building clusters.
    building_areas = [
        (0, 0, 1, 1),
        (4, 0, 6, 1),
        (10, 0, 12, 1),
        (16, 0, 19, 2),
        (0, 6, 1, 9),
        (4, 7, 6, 9),
        (9, 7, 11, 9),
        (16, 6, 18, 9),
        (6, 16, 9, 18),
        (15, 15, 18, 18),
    ]

    for area in building_areas:
        _paint_rectangle(
            world, *area, TerrainType.BUILDING
        )

    # Flooded areas.
    water_areas = [
        (10, 3, 10, 4),
        (10, 6, 10, 11),
        (10, 13, 10, 19),
        (17, 10, 19, 11),
    ]

    for area in water_areas:
        _paint_rectangle(
            world, *area, TerrainType.WATER
        )

    # Debris and damaged infrastructure.
    obstacle_areas = [
        (7, 10, 9, 11),
        (13, 7, 13, 8),
        (2, 17, 3, 18),
    ]

    for area in obstacle_areas:
        _paint_rectangle(
            world, *area, TerrainType.OBSTACLE
        )

    # Keep connected navigation corridors open.
    # These corridors connect the sample agents and missions.
    for x in (2, 5, 8, 12, 14):
        for y in range(world.height):
            world.set_terrain(x, y, TerrainType.ROAD)

    for y in (2, 5, 12, 14):
        for x in range(world.width):
            world.set_terrain(x, y, TerrainType.ROAD)

    # Mission-support locations.
    world.set_terrain(12, 12, TerrainType.RESCUE_ZONE)
    world.set_terrain(3, 14, TerrainType.RESCUE_ZONE)
    world.set_terrain(14, 4, TerrainType.SUPPLY_STATION)
