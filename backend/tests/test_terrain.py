
import pytest

from backend.app.simulation.world import DisasterWorld, TerrainType


def test_all_cells_start_as_road() -> None:
    world = DisasterWorld(width=5, height=5)

    assert world.get_terrain(0, 0) == TerrainType.ROAD
    assert world.get_terrain(4, 4) == TerrainType.ROAD


def test_set_and_get_terrain() -> None:
    world = DisasterWorld(width=5, height=5)

    world.set_terrain(2, 3, TerrainType.WATER)

    assert world.get_terrain(2, 3) == TerrainType.WATER


def test_set_terrain_using_integer_code() -> None:
    world = DisasterWorld(width=5, height=5)

    world.set_terrain(1, 1, 2)

    assert world.get_terrain(1, 1) == TerrainType.WATER


def test_invalid_terrain_is_rejected() -> None:
    world = DisasterWorld(width=5, height=5)

    with pytest.raises(ValueError):
        world.set_terrain(1, 1, 99)


def test_out_of_bounds_coordinates_are_rejected() -> None:
    world = DisasterWorld(width=5, height=5)

    with pytest.raises(ValueError):
        world.set_terrain(5, 1, TerrainType.WATER)

    with pytest.raises(ValueError):
        world.get_terrain(1, 5)


def test_non_integer_coordinates_are_rejected() -> None:
    world = DisasterWorld(width=5, height=5)

    with pytest.raises(TypeError):
        world.set_terrain(1.5, 2, TerrainType.WATER)


def test_boolean_terrain_is_rejected() -> None:
    world = DisasterWorld(width=5, height=5)

    with pytest.raises(ValueError):
        world.set_terrain(1, 1, True)
