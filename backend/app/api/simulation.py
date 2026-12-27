
from dataclasses import asdict
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StrictStr

from backend.app.agents.rescue_agent import RescueAgent
from backend.app.analytics.metrics import compute_metrics
from backend.app.coordination.task import Task, TaskPriority, TaskType

MAX_ID_LENGTH = 100
MAX_AGENTS = 20
MAX_TASKS = 1000

router = APIRouter(
    prefix="/simulation",
    tags=["Simulation"],
)


class AgentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: StrictStr | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_ID_LENGTH,
    )
    role: StrictStr
    x: StrictInt
    y: StrictInt
    battery: StrictInt | StrictFloat = Field(default=100.0, ge=0, le=100)
    health: StrictInt | StrictFloat = Field(default=100.0, ge=0, le=100)


class TaskCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: StrictStr | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_ID_LENGTH,
    )
    task_type: TaskType
    priority: TaskPriority = TaskPriority.MEDIUM
    x: StrictInt = Field(ge=0)
    y: StrictInt = Field(ge=0)


@router.get("/state")
async def get_simulation_state(request: Request) -> dict:
    """Return the current simulation snapshot."""

    engine = request.app.state.simulation_engine

    return asdict(engine.get_snapshot())


@router.get("/metrics")
async def get_simulation_metrics(request: Request) -> dict:
    """Return simulation and live communication metrics."""

    engine = request.app.state.simulation_engine
    communication = request.app.state.communication_coordinator
    snapshot = engine.get_snapshot()

    try:
        metrics = compute_metrics(
            snapshot,
            messages_delivered=communication.message_bus.delivered_count,
            packet_loss_count=communication.message_bus.packet_loss_count,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=500,
            detail="Failed to compute simulation metrics.",
        ) from exc

    return asdict(metrics)


@router.get("/terrain")
async def get_simulation_terrain(request: Request) -> dict:
    """Return the complete terrain grid for frontend rendering."""

    world = request.app.state.simulation_engine.world

    return {
        "width": world.width,
        "height": world.height,
        "cells": [
            {
                "x": x,
                "y": y,
                "terrain": int(world.get_terrain(x, y)),
            }
            for y in range(world.height)
            for x in range(world.width)
        ],
    }


@router.post("/start")
async def start_simulation(request: Request) -> dict:
    """Set the simulation playback state to running."""

    engine = request.app.state.simulation_engine
    engine.start()

    return {
        "is_running": engine.is_running,
    }


@router.post("/pause")
async def pause_simulation(request: Request) -> dict:
    """Pause simulation playback."""

    engine = request.app.state.simulation_engine
    engine.pause()

    return {
        "is_running": engine.is_running,
    }


@router.post("/reset")
async def reset_simulation(request: Request) -> dict:
    """Reset simulation state while preserving world terrain."""

    engine = request.app.state.simulation_engine
    engine.reset()

    return asdict(engine.get_snapshot())


@router.post("/agents", status_code=201)
async def create_agent(
    payload: AgentCreateRequest,
    request: Request,
) -> dict:
    """Create and place a rescue agent in the simulation."""

    engine = request.app.state.simulation_engine

    if len(engine.list_agents()) >= MAX_AGENTS:
        raise HTTPException(
            status_code=409,
            detail="Maximum agent limit reached.",
        )

    if payload.role not in ("drone", "rescue_robot", "supply_unit"):
        raise HTTPException(
            status_code=422,
            detail="Invalid agent role.",
        )

    if not (
        0 <= payload.x < engine.world.width
        and 0 <= payload.y < engine.world.height
    ):
        raise HTTPException(
            status_code=422,
            detail="Agent position is outside the simulation world.",
        )

    agent_id = (
        payload.agent_id.strip()
        if payload.agent_id is not None
        else f"AG-{uuid4()}"
    )

    if not agent_id:
        raise HTTPException(
            status_code=422,
            detail="Agent ID must be a non-empty string.",
        )

    if any(
        agent.agent_id == agent_id
        for agent in engine.list_agents()
    ):
        raise HTTPException(
            status_code=409,
            detail="Agent ID already exists.",
        )

    cell = engine.world.grid[payload.x, payload.y]

    if cell.capacity is not None and len(cell.agents) >= cell.capacity:
        raise HTTPException(
            status_code=409,
            detail="Requested grid cell is occupied.",
        )

    agent: RescueAgent | None = None

    try:
        agent = RescueAgent(
            model=engine.world,
            agent_id=agent_id,
            role=payload.role,
            battery=payload.battery,
            health=payload.health,
        )
        agent.place_at(cell)
        engine.register_agent(agent)

    except (TypeError, ValueError) as exc:
        if agent is not None:
            agent.remove()
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return {
        "agent_id": agent.agent_id,
        "role": agent.role,
        "status": agent.status,
        "battery": agent.battery,
        "health": agent.health,
        "position": [payload.x, payload.y],
    }


@router.post("/tasks", status_code=201)
async def create_task(
    payload: TaskCreateRequest,
    request: Request,
) -> dict:
    """Create and register a disaster-response task."""

    engine = request.app.state.simulation_engine

    if not (
        0 <= payload.x < engine.world.width
        and 0 <= payload.y < engine.world.height
    ):
        raise HTTPException(
            status_code=422,
            detail="Task location is outside the simulation world.",
        )

    if len(engine.task_manager.list_tasks()) >= MAX_TASKS:
        raise HTTPException(
            status_code=409,
            detail="Maximum task limit reached.",
        )

    try:
        task = Task(
            task_type=payload.task_type,
            priority=payload.priority,
            location=(payload.x, payload.y),
            task_id=payload.task_id,
        )

        engine.register_task(task)

    except ValueError as exc:
        message = str(exc)

        status_code = (
            409 if "already registered" in message else 422
        )

        raise HTTPException(
            status_code=status_code,
            detail=message,
        ) from exc

    return {
        "task_id": task.task_id,
        "task_type": task.task_type.value,
        "priority": task.priority.value,
        "status": task.status.value,
        "location": list(task.location),
    }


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
