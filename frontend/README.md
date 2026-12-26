# SwarmOS Frontend

Web dashboard and 3D disaster-response visualization for **SwarmOS**.

## Architecture

- **React 19** + **TypeScript** (`~6.0.3`) + **Vite** (`8.4.5`)
- **Three.js** (`0.188.0`), **@react-three/fiber** (`9.8.2`), **@react-three/drei** (`10.7.9`) for the interactive 3D disaster city scene
- **lucide-react** (`1.96.0`) for UI icons

### Key Files
- `src/App.tsx` — Dashboard layout, simulation controls (`Start`, `Pause`, `Step`, `Reset`, `Load sample scenario`), KPI/analytics cards, agent and mission lists, and the 3D `DisasterWorld` scene (with smooth `useFrame` agent movement interpolation).
- `src/App.css` — Responsive dark-theme styling and typography.
- `src/api.ts` — Typed REST client for `/simulation/*` with a 15-second timeout (`AbortController`) and sanitized error messages.
- `src/api.test.ts` — Unit tests using Node's built-in test runner (`node --test`).

## Prerequisites

- **Node.js 22.18+** (with `npm`; required because `npm test` runs `src/api.test.ts` directly with Node's built-in test runner)

## Installation & Development

```powershell
cd frontend
npm install
npm run dev
```

The dev server runs at `http://localhost:5173`. Ensure the SwarmOS FastAPI backend is running separately.

## API Configuration

Configure the backend base URL with `VITE_API_BASE_URL` (see `.env.example`):

```env
VITE_API_BASE_URL=/api
```

- **Local development**: Leave unset or set to `/api` (default).
- **Production**: Set to the deployed FastAPI backend URL with no trailing slash before running `npm run build`.

`VITE_API_BASE_URL` is embedded at build time, so rebuild and redeploy after changing it.

## Commands

```powershell
npm test       # Run API client unit tests (node --test src/api.test.ts)
npm run lint   # Run ESLint across the frontend
npm run build  # Type-check with tsc -b and build production bundle to dist/
npm run preview # Preview the production build locally
```
