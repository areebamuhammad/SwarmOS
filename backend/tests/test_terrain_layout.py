from backend.app.simulation.terrain_layout import initialize_disaster_terrain
from backend.app.simulation.world import DisasterWorld, TerrainType


def test_default_world_remains_all_road():
    world = DisasterWorld()

    for x in range(world.width):
        for y in range(world.height):
            assert world.get_terrain(x, y) == TerrainType.ROAD


def test_disaster_layout_assigns_expected_terrain():
    world = DisasterWorld()
    initialize_disaster_terrain(world)

    assert world.get_terrain(0, 0) == TerrainType.BUILDING
    assert world.get_terrain(10, 3) == TerrainType.WATER
    assert world.get_terrain(7, 10) == TerrainType.OBSTACLE
    assert world.get_terrain(12, 12) == TerrainType.RESCUE_ZONE
    assert world.get_terrain(14, 4) == TerrainType.SUPPLY_STATION


def test_sample_agent_and_mission_positions_are_accessible():
    world = DisasterWorld()
    initialize_disaster_terrain(world)

    accessible_positions = [
        (2, 2),
        (5, 5),
        (8, 3),
        (12, 12),
        (14, 4),
        (3, 14),
    ]

    for x, y in accessible_positions:
        assert world.get_terrain(x, y) in {
            TerrainType.ROAD,
            TerrainType.RESCUE_ZONE,
            TerrainType.SUPPLY_STATION,
        }


def test_layout_is_deterministic():
    first_world = DisasterWorld()
    second_world = DisasterWorld()

    initialize_disaster_terrain(first_world)
    initialize_disaster_terrain(second_world)

    for x in range(first_world.width):
        for y in range(first_world.height):
            assert first_world.get_terrain(x, y) == second_world.get_terrain(x, y)