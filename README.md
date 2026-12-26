# SwarmOS

SwarmOS is an interactive multi-agent disaster-response simulation and 3D visualization dashboard. It models how autonomous **drones**, **rescue robots**, and **supply units** coordinate tasks across a 20×20 urban disaster grid under terrain constraints, simulated communication latency, and packet loss.

> **Disclaimer:** SwarmOS is a simulation and research/educational prototype. It is **not** a production-ready or operational emergency-response system.

---

## Problem Statement

Coordinating heterogeneous autonomous agents during a disaster is challenging because roads can be blocked by rubble or water, agents have different mobility and energy profiles, and wireless communication between units may be delayed or unreliable. SwarmOS provides a sandboxed environment to observe, control, and evaluate task allocation and movement strategies in real time.

## Simulation Objectives

- Model heterogeneous agent capabilities (`drone`, `rescue_robot`, `supply_unit`) on a deterministic 20×20 disaster grid.
- Compare centralized, decentralized, and message-driven task allocation behaviors.
- Simulate communication latency and packet loss across agent messages.
- Track operational and analytical metrics (completion rate, priority-weighted completion, response time, energy spent, and Jain fairness index).
- Visualize terrain, infrastructure, agents, and task states in an interactive 3D web dashboard.

---

## Core Features

- **Multi-agent coordination**: Heterogeneous fleet supporting `drone` (aerial reconnaissance), `rescue_robot` (ground rescue), and `supply_unit` (supply delivery).
- **Task allocation strategies**: Backend support for centralized, decentralized, and message-driven coordination.
- **Communication simulation**: Message bus and network modeling with configurable latency and packet loss.
- **Pathfinding & terrain-aware movement**: Grid-based navigation across roads, intact/partial/collapsed buildings, flooded water cells, rubble obstacles, rescue zones, and a supply station.
- **3D disaster-response visualization**: Interactive React Three Fiber / Three.js scene with:
  - Differentiated building damage tiers, roads with curbs/markings, animated water cells, and rubble clusters.
  - Helipad-style rescue zones (emissive circle, cross markings, corner bollards) and a high-visibility supply depot (canopy, amber fascia trim, separated cargo containers, emissive beacon).
  - Four-rotor drone silhouettes and wheeled ground vehicles with muted-grey disabled states.
  - Smooth frame-rate-independent exponential interpolation for agent movement (`useFrame`).
- **Metrics & analytics**: Live backend-computed metrics displayed alongside simulation tick, active agent/task counts, and API connectivity status.

---

## Technology Stack

### Backend
- **Python** with **FastAPI** `0.168.4` and **Uvicorn** `0.58.0`
- **Mesa** `3.5.4` (agent-based simulation framework)
- **Pydantic** `2.14.4` (request validation)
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

## Architecture Overview

```text
SwarmOS/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app factory, CORS, /health endpoint
│   │   ├── agents/              # RescueAgent implementation
│   │   ├── algorithms/          # Movement and pathfinding
│   │   ├── analytics/           # Metrics, benchmarks, analysis, experiment utilities
│   │   ├── api/                 # /simulation/* REST endpoints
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
│   └── .env.example             # Sample frontend environment variables
├── render.yaml                  # Render web service blueprint for backend deployment
└── requirements.txt             # Python dependencies
```

1. **Frontend** communicates with the FastAPI backend via `frontend/src/api.ts`, using `VITE_API_BASE_URL` (defaulting to `/api` for the Vite dev proxy).
2. **FastAPI backend** exposes REST endpoints under `/simulation` (`/state`, `/metrics`, `/terrain`, `/start`, `/pause`, `/reset`, `/step`, `/agents`, `/tasks`) plus `/health`.
3. **Simulation engine** maintains an in-memory `DisasterWorld` (20×20 grid), registered agents, tasks, tick clock, and coordination modules.
4. **Communication modules** handle message routing with simulated latency and packet loss.

---

## Local Setup (Windows PowerShell)

### Prerequisites
- **Python** 3.11+ (tested with Python 3.13 in this workspace)
- **Node.js** 22.18+ (with `npm`; required because `npm test` runs `src/api.test.ts` directly with Node's built-in test runner)
- **Git**

### 1. Clone and create Python virtual environment
```powershell
git clone <your-repo-url>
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

### 3. Environment configuration
The provided `.env.example` files are templates only and are not loaded automatically. To customize values locally (keep actual `.env` files out of Git):

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

- **Backend** ([`backend/.env.example`](backend/.env.example)):
  ```env
  CORS_ORIGINS=http://localhost:5173
  ```
  `CORS_ORIGINS` accepts a comma-separated list of allowed frontend origins. Wildcard `*` entries are ignored, and the default is `http://localhost:5173`. Creating `backend/.env` is optional when using the default CORS configuration; if you create it, pass `--env-file backend/.env` to Uvicorn so it is loaded.

- **Frontend** ([`frontend/.env.example`](frontend/.env.example)):
  ```env
  VITE_API_BASE_URL=/api
  ```
  Vite automatically reads `frontend/.env`. Leave unset or set to `/api` for local development. In production, set it to the deployed FastAPI backend URL (without a trailing slash) before running `npm run build`.

---

## Running Locally

### Start the backend (Terminal 1)
From the repository root with `.venv` activated:
```powershell
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000 --env-file backend/.env
```
*(Omit `--env-file backend/.env` if you did not create `backend/.env` and are using the default CORS configuration.)*

### Start the frontend (Terminal 2)
```powershell
cd frontend
npm run dev
```
Open `http://localhost:5173` in your browser. Click **Load sample scenario** to populate sample agents and tasks, then click **Start** (or **Step**) to advance the simulation.

---

## Testing, Linting, and Build

### Backend tests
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

## Deployment (Render)

The repository includes [`render.yaml`](render.yaml) for deploying the FastAPI backend as a Render Web Service (not yet deployed):

- **Build command**: `pip install -r requirements.txt`
- **Start command**: `uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- **Health check path**: `/health`
- **Environment variable**: set `CORS_ORIGINS` in the Render dashboard to your deployed frontend URL (comma-separated if multiple origins are needed; no wildcards).

### Important single-worker requirement
Because simulation state is stored **in memory**, the backend **must** run with `--workers 1`. Multiple workers would each hold an isolated simulation instance and return inconsistent state across requests.

### Frontend deployment (Render Static Site)
Deploy `frontend/` as a Render Static Site (not yet deployed):
- **Root directory**: `frontend`
- **Build command**: `npm install && npm run build`
- **Publish directory**: `dist`
- **Environment variable**: `VITE_API_BASE_URL`, set to the deployed backend URL (for example `https://<your-backend-service>.onrender.com`)

---

## Known Limitations & Security Considerations

- **In-memory state**: All agents, tasks, ticks, and metrics live in memory. Restarting the backend (or a free-tier host spinning down) resets the simulation.
- **Shared global simulation**: All visitors connected to the same backend instance share and control the same simulation state.
- **No authentication or authorization**: The public demo API does not require user authentication. All visitors share and can control the same simulation instance.
- **In-memory API safeguards**: POST requests are limited to 30 per client per 60 seconds, reset requests have an additional 30-second cooldown, request bodies are limited to 16 KB, and the simulation supports a maximum of 20 agents and 1,000 tasks. These safeguards require a single backend worker. Visitors behind the same reverse proxy may share a rate-limit bucket.
- **Build-time frontend configuration**: `VITE_API_BASE_URL` is embedded during `npm run build`. Any change to the backend URL requires rebuilding and redeploying the frontend.
- **Frontend bundle size**: Vite warns that the production JS bundle exceeds 500 kB due to Three.js / React Three Fiber being bundled in a single chunk.
