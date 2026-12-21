from mesa import Model
from mesa.discrete_space import OrthogonalVonNeumannGrid


class DisasterWorld(Model):
    """Logical grid world for the SwarmOS disaster-response simulation."""

    def __init__(
        self,
        width: int = 20,
        height: int = 20,
        rng: int = 42,
    ) -> None:
        super().__init__(rng=rng)

        if width < 1 or height < 1:
            raise ValueError("World dimensions must be positive integers.")

        self.width = width
        self.height = height

        self.grid = OrthogonalVonNeumannGrid(
            dimensions=(width, height),
            torus=False,
            capacity=1,
            random=self.random,
        )
