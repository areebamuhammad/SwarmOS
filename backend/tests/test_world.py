import pytest

from backend.app.simulation.world import DisasterWorld


def test_world_initializes_with_default_dimensions() -> None:
    world = DisasterWorld()

    assert world.width == 20
    assert world.height == 20
    assert world.grid.dimensions == (20, 20)


def test_world_grid_has_correct_configuration() -> None:
    world = DisasterWorld()

    assert world.grid.capacity == 1
    assert world.grid.torus is False


def test_world_supports_custom_dimensions() -> None:
    world = DisasterWorld(width=15, height=10)

    assert world.width == 15
    assert world.height == 10
    assert world.grid.dimensions == (15, 10)


@pytest.mark.parametrize(
    ("width", "height"),
    [
        (0, 20),
        (20, 0),
        (-5, 20),
        (20, -5),
    ],
)
def test_world_rejects_invalid_dimensions(
    width: int,
    height: int,
) -> None:
    with pytest.raises(ValueError):
        DisasterWorld(width=width, height=height)
