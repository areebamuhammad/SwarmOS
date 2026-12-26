
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.middleware import (
    PublicApiSafeguardsMiddleware,
    SecurityHeadersMiddleware,
)
from backend.app.api.simulation import router as simulation_router
from backend.app.simulation.engine import SimulationEngine
from backend.app.simulation.terrain_layout import initialize_disaster_terrain
from backend.app.simulation.world import DisasterWorld


def _get_cors_origins() -> list[str]:
    """Parse comma-separated CORS origins from the environment."""

    raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173")
    origins = [
        origin.strip().rstrip("/")
        for origin in raw_origins.split(",")
        if origin.strip() and origin.strip() != "*"
    ]
    return origins or ["http://localhost:5173"]


def _is_production() -> bool:
    """Return True when the app is configured to run in production."""

    return os.getenv("ENVIRONMENT", "development").strip().lower() == "production"


def create_app() -> FastAPI:
    """Create a FastAPI application with an isolated simulation engine."""

    is_production = _is_production()

    application = FastAPI(
        title="SwarmOS API",
        description="Backend API for the SwarmOS disaster-response simulation.",
        version="0.1.0",
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
        openapi_url=None if is_production else "/openapi.json",
    )

    application.add_middleware(
        PublicApiSafeguardsMiddleware,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=_get_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    application.add_middleware(
        SecurityHeadersMiddleware,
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
