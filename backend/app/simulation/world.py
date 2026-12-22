
from enum import IntEnum

from mesa import Model
from mesa.discrete_space import OrthogonalVonNeumannGrid


class TerrainType(IntEnum):
    """Available terrain types in the disaster-response world."""

    ROAD = 0
    BUILDING = 1
    WATER = 2
    OBSTACLE = 3
    RESCUE_ZONE = 4
    SUPPLY_STATION = 5


class DisasterWorld(Model):
    """Logical grid world for the SwarmOS disaster-response simulation."""

    def __init__(
        self,
        width: int = 20,
        height: int = 20,
        rng: int = 42,
    ) -> None:

        # Validate world dimensions before initializing Mesa.
        for name, value in (("width", width), ("height", height)):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 1
            ):
                raise ValueError(
                    f"{name.capitalize()} must be a positive integer."
                )

        super().__init__(rng=rng)

        self.width = width
        self.height = height

        # Create the logical city grid.
        self.grid = OrthogonalVonNeumannGrid(
            dimensions=(width, height),
            torus=False,
            capacity=1,
            random=self.random,
        )

        # Store terrain as an integer property layer.
        # Every cell starts as a road.
        self.terrain = self.grid.create_property_layer(
            name="terrain",
            default_value=int(TerrainType.ROAD),
            dtype=int,
        )

    def set_terrain(
        self,
        x: int,
        y: int,
        terrain_type: TerrainType,
    ) -> None:
        """Set the terrain type at a specific grid coordinate."""

        if (
            isinstance(x, bool)
            or not isinstance(x, int)
            or isinstance(y, bool)
            or not isinstance(y, int)
        ):
            raise TypeError("Grid coordinates must be integers.")

        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError("Grid coordinates are outside the world.")

        if isinstance(terrain_type, bool):
            raise ValueError("Invalid terrain type.")

        try:
            terrain = TerrainType(terrain_type)
        except (ValueError, TypeError):
            raise ValueError("Invalid terrain type.") from None

        self.terrain.data[x, y] = int(terrain)

    def get_terrain(self, x: int, y: int) -> TerrainType:
        """Get the terrain type at a specific grid coordinate."""

        if (
            isinstance(x, bool)
            or not isinstance(x, int)
            or isinstance(y, bool)
            or not isinstance(y, int)
        ):
            raise TypeError("Grid coordinates must be integers.")

        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError("Grid coordinates are outside the world.")

        return TerrainType(int(self.terrain.data[x, y]))
