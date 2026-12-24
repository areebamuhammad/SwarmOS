
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.simulation import router as simulation_router
from backend.app.simulation.engine import SimulationEngine
from backend.app.simulation.terrain_layout import initialize_disaster_terrain
from backend.app.simulation.world import DisasterWorld


def create_app() -> FastAPI:
    """Create a FastAPI application with an isolated simulation engine."""

    application = FastAPI(
        title="SwarmOS API",
        description="Backend API for the SwarmOS disaster-response simulation.",
        version="0.1.0",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    world = DisasterWorld()
    initialize_disaster_terrain(world)

    application.state.simulation_engine = SimulationEngine(
        world=world,
    )

    application.include_router(simulation_router)

    @application.get("/health", tags=["System"])
    async def health_check() -> dict[str, str]:
        """Return the current API health status."""

        return {
            "status": "healthy",
            "service": "SwarmOS API",
            "environment": "simulation",
        }

    return application


app = create_app()
