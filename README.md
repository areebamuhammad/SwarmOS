# SwarmOS

**Intelligent Multi-Agent Coordination for Disaster Response.**

SwarmOS is an interactive multi-agent disaster-response simulation platform and 3D visualization dashboard. It models how heterogeneous autonomous **drones**, **rescue robots**, and **supply units** coordinate search, rescue, and delivery missions across a deterministic 20×20 urban disaster grid under terrain constraints, simulated communication latency, and packet loss.

> **Disclaimer:** SwarmOS is a simulation and research/educational prototype. It is **not** a production-ready system and is **not** suitable for real-world emergency response.

---

## Project Overview

SwarmOS combines a **FastAPI + Mesa** simulation backend with a **React + TypeScript + Three.js** web dashboard. Users can load a sample disaster scenario, step through or run the simulation in real time, monitor agent and task states in a 3D city environment, and inspect backend-computed operational and analytical metrics.

## Dashboard Preview

![SwarmOS Disaster-Response Simulation Dashboard](docs/screenshots/dashboard-overview.jpg)

*SwarmOS disaster-response simulation dashboard displaying live simulation controls, operational and analytical KPIs, and the interactive 3D disaster city.*

## Problem Statement

Coordinating heterogeneous autonomous agents during a disaster is complex because:

- **Obstructed terrain:** Roads may be blocked by collapsed buildings, rubble debris, or flooded water cells.
- **Heterogeneous fleets:** Aerial drones, ground rescue robots, and supply units have distinct roles, mobility profiles, and energy consumption.
- **Unreliable communications:** Wireless messages between units can experience latency and packet loss.
- **Evaluation gap:** Without a controlled simulation environment and consistent metrics, it is difficult to compare coordination strategies and observe bottlenecks.

## Our Solution

SwarmOS provides a sandboxed, reproducible disaster-response simulation stack that separates:

1. **Simulation & coordination logic** (Mesa world, deterministic terrain layout, pathfinding, task allocation, and communication modeling).
2. **REST API & safeguard layer** (FastAPI endpoints with strict Pydantic validation and minimal single-worker rate/body-size protections).
3. **Interactive 3D command dashboard** (React Three Fiber visualization with smooth agent movement interpolation, live controls, and analytics cards).

---

## Key Features

- **Heterogeneous multi-agent fleet:** Support for `drone` (aerial reconnaissance), `rescue_robot` (ground rescue), and `supply_unit` (supply delivery).
- **Multiple task allocation strategies:** Backend modules supporting centralized, decentralized, and message-driven coordination.
- **Communication network simulation:** Message bus and network layer modeling configurable latency and packet loss.
- **Terrain-aware navigation:** Grid-based movement and pathfinding across roads, buildings, flooded water cells, rubble obstacles, rescue zones, and a supply station.
- **Interactive 3D disaster city:**
  - Differentiated building damage tiers (intact, partial, collapsed), roads with curbs and markings, animated water cells, and rubble clusters.
  - Helipad-style rescue zones with emissive circle/cross markings and corner bollards.
  - High-visibility supply depot with canopy, amber fascia trim, separated cargo containers, and an emissive beacon.
  - Distinct four-rotor drone silhouettes and wheeled ground vehicles with muted-grey disabled states.
  - Frame-rate-independent exponential interpolation for smooth agent movement (`useFrame`).
- **Live dashboard controls & analytics:** Start, Pause, Step, Reset, and Load Sample Scenario controls paired with live tick, agent/task counts, completion rate, priority-weighted completion, mean response time, total energy spent, and Jain workload fairness index.

---

## Simulation Capabilities

| Capability | Details |
| --- | --- |
| **World grid** | Deterministic 20×20 grid (`DisasterWorld`) with roads, buildings, water, rubble, rescue zones, and supply station |
| **Sample scenario** | 3 agents (`DR-01`, `RR-02`, `SU-03`) and 3 tasks (`MS-01` search, `MS-02` rescue, `MS-03` supply delivery) |
| **REST endpoints** | `GET /health`, `GET /simulation/state`, `GET /simulation/metrics`, `GET /simulation/terrain`, `POST /simulation/start`, `POST /simulation/pause`, `POST /simulation/reset`, `POST /simulation/step`, `POST /simulation/agents`, `POST /simulation/tasks` |
| **Capacity limits** | `MAX_AGENTS = 20`, `MAX_TASKS = 1000` |
| **Public API safeguards** | 30 `POST`/60s rate limit per peer IP (includes reset), independent 30s reset cooldown, 16 KB max request body size |

---

## System Architecture

```mermaid
flowchart LR
    UI["Frontend Dashboard\n(React + TypeScript + Three.js)"]
    API["FastAPI Backend\n(/simulation/* & /health)"]
    MW["PublicApiSafeguardsMiddleware\n(Rate Limit, Reset Cooldown, 16 KB Body Cap)"]
    ENG["SimulationEngine\n(In-Memory 20×20 DisasterWorld)"]
    COORD["Coordination & Algorithms\n(TaskManager, Allocators, Pathfinding)"]
    COMM["Communication\n(Message Bus & Network Simulation)"]
    ANALYTICS["Analytics\n(Metrics & Evaluation)"]

    UI -- "HTTP/JSON (VITE_API_BASE_URL)" --> MW
    MW --> API
    API --> ENG
    ENG --> COORD
    ENG --> COMM
    API --> ANALYTICS
    ANALYTICS --> ENG
```

### Repository Structure

```text
SwarmOS/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app factory, CORS, middleware, /health
│   │   ├── agents/              # RescueAgent implementation
│   │   ├── algorithms/          # Movement and pathfinding
│   │   ├── analytics/           # Metrics, benchmarks, analysis, experiment utilities
│   │   ├── api/                 # /simulation/* REST endpoints & safeguard middleware
│   │   ├── communication/       # Message, message bus, and network simulation
│   │   ├── coordination/        # Task models, task manager, and allocators
│   │   └── simulation/          # World, terrain, engine, and state
│   └── tests/                   # Backend pytest test suite
├── frontend/
│   ├── src/
│   │   ├── App.tsx              # Dashboard UI, controls, KPIs, 3D DisasterWorld scene
│   │   ├── App.css              # Layout, typography, and responsive styling
│   │   ├── api.ts               # Typed API client with timeout & error sanitization
│   │   └── api.test.ts          # Unit tests for API client error/timeout handling
│   ├── .env.example             # Sample frontend environment variables
│   └── README.md                # Frontend-specific guide
├── render.yaml                  # Render web service blueprint for backend deployment
└── requirements.txt             # Python dependencies
```

---

## Technology Stack

### Backend
- **Python** with **FastAPI** `0.168.4` and **Uvicorn** `0.58.0`
- **Mesa** `3.5.4` (agent-based simulation framework)
- **Pydantic** `2.14.4` (strict request validation)
- **NumPy** `2.5.5`, **Pandas** `3.1.2`, **SciPy** `1.18.1`
- **pytest** `9.2.0` & **httpx** `0.29.0` (testing)

### Frontend
- **React** `19.3.1` and **TypeScript** `~6.0.3`
- **Vite** `8.4.5`
- **Three.js** `0.188.0`, **@react-three/fiber** `9.8.2`, **@react-three/drei** `10.7.9`
- **lucide-react** `1.96.0` (icons)
- **ESLint** `10.17.0` (linting)
- **Node.js built-in test runner** (`node --test src/api.test.ts`)

---

## Getting Started

### Prerequisites
- **Python** 3.11+ (tested with Python 3.13 in this workspace)
- **Node.js** 22.18+ (with `npm`; required because `npm test` runs `src/api.test.ts` directly with Node's built-in test runner)
- **Git**

### 1. Clone and install backend dependencies (Windows PowerShell)
```powershell
git clone https://github.com/areebamuhammad/SwarmOS.git
cd SwarmOS
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Install frontend dependencies
```powershell
cd frontend
npm install
cd ..
```

### 3. Environment configuration (optional for local defaults)
The provided `.env.example` files are templates only and are not loaded automatically. To customize values locally (keep actual `.env` files out of Git):

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

- **Backend** ([`backend/.env.example`](backend/.env.example)):
  ```env
  CORS_ORIGINS=http://localhost:5173
  ```
  `CORS_ORIGINS` accepts a comma-separated list of allowed frontend origins. Wildcard `*` entries are ignored, and the default is `http://localhost:5173`. Creating `backend/.env` is optional when using the default CORS configuration; if you create it, pass `--env-file backend/.env` to Uvicorn.

- **Frontend** ([`frontend/.env.example`](frontend/.env.example)):
  ```env
  VITE_API_BASE_URL=/api
  ```
  Vite automatically reads `frontend/.env`. Leave unset or set to `/api` for local development. In production, set it to the deployed FastAPI backend URL (without a trailing slash) before running `npm run build`.

---

## Running Locally

### Terminal 1 — Start the backend
From the repository root with `.venv` activated:
```powershell
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```
If you created `backend/.env` to customize environment variables, pass `--env-file backend/.env`:
```powershell
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000 --env-file backend/.env
```

### Terminal 2 — Start the frontend
```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173` in your browser. Click **Load sample scenario** to populate sample agents and tasks, then click **Start** (or **Step**) to advance the simulation.

---

## Testing and Verification

### Backend test suite
From the repository root:
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

### Frontend checks
From `frontend/`:
```powershell
npm test
npm run lint
npm run build
```

---

## Deployment on Render

The repository includes [`render.yaml`](render.yaml) for deploying the FastAPI backend as a Render Web Service (not yet deployed).

### Backend (Render Web Service)
- **Build command:** `pip install -r requirements.txt`
- **Start command:** `uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- **Health check path:** `/health`
- **Environment variable:** Set `CORS_ORIGINS` in the Render dashboard to your deployed frontend URL (comma-separated if multiple origins are needed; no wildcards).

> **Single-worker requirement:** Because simulation state is stored **in memory**, the backend **must** run with `--workers 1`. Multiple workers would hold separate simulation instances and return inconsistent state across requests.

### Frontend (Render Static Site)
Deploy `frontend/` as a Render Static Site (not yet deployed):
- **Root directory:** `frontend`
- **Build command:** `npm install && npm run build`
- **Publish directory:** `dist`
- **Environment variable:** `VITE_API_BASE_URL`, set to the deployed backend URL (for example, `https://<your-backend-service>.onrender.com`).

---

## Security and Known Limitations

- **No authentication or authorization:** All API endpoints are currently public and unauthenticated. Do not expose SwarmOS for sensitive or operational workloads without adding authentication and access controls.
- **Shared in-memory simulation state:** All agents, tasks, ticks, and metrics live in process memory. Restarting the backend (or a free-tier host spinning down) resets the simulation, and all visitors connected to the same instance share and control the same state.
- **Single-worker rate limiting & proxy limitation:** The API enforces a 30 `POST`/60s rate limit (including `/simulation/reset`), an independent 30s reset cooldown, and a 16 KB request body limit in memory. Forwarding headers (`True-Client-IP`, `CF-Connecting-IP`, `X-Forwarded-For`) are intentionally **not** trusted without a verified edge-overwrite contract, so multiple visitors behind Render's reverse proxy may share the proxy's peer IP and therefore share one rate-limit bucket and reset cooldown.
- **Build-time frontend configuration:** `VITE_API_BASE_URL` is embedded during `npm run build`. Changing the backend URL requires rebuilding and redeploying the frontend.
- **Frontend bundle size:** Vite emits a warning that the production JS bundle exceeds 500 kB because Three.js and React Three Fiber are bundled in a single chunk.

---

## Future Scope

The following items are **not** yet implemented and are planned as potential future enhancements:

- User authentication, authorization, and per-session isolated simulation instances.
- Persistent storage (e.g., database-backed simulation state and experiment history).
- Distributed rate limiting and verified reverse-proxy client IP handling.
- Code-splitting the 3D scene bundle to reduce initial frontend payload size.
- Automated React component and end-to-end browser tests covering dashboard controls and 3D rendering.

---

## License

No license file currently exists in this repository. Without an explicit license, others do not have permission to reuse, modify, or distribute this project.
