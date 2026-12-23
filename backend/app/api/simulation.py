from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(
    prefix="/simulation",
    tags=["Simulation"],
)


@router.get("/state")
async def get_simulation_state(request: Request) -> dict:
    """Return the current simulation snapshot."""

    engine = request.app.state.simulation_engine

    return asdict(engine.get_snapshot())


@router.post("/step")
async def step_simulation(request: Request) -> dict:
    """Advance the simulation by exactly one tick."""

    engine = request.app.state.simulation_engine

    try:
        engine.step()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Simulation step failed.",
        ) from exc

    return asdict(engine.get_snapshot())