
from fastapi import FastAPI

app = FastAPI(
    title="SwarmOS API",
    description="Backend API for the SwarmOS disaster-response simulation.",
    version="0.1.0",
)


@app.get("/health", tags=["System"])
async def health_check() -> dict[str, str]:
    """Return the current API health status."""
    return {
        "status": "healthy",
        "service": "SwarmOS API",
        "environment": "simulation",
    }
