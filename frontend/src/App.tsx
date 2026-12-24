
import { useCallback, useEffect, useRef, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { Grid, OrbitControls } from '@react-three/drei'
import {
  Activity,
  AlertTriangle,
  Bot,
  Boxes,
  Crosshair,
  Drone,
  Gauge,
  Map,
  Radio,
  Shield,
  Signal,
  Truck,
  Wifi,
  Play,
  Pause,
  RotateCcw,
  SkipForward,
  Plus,
} from 'lucide-react'
import {
  getSimulationState,
  getSimulationTerrain,
  startSimulation,
  pauseSimulation,
  resetSimulation,
  stepSimulation,
  createAgent,
  createTask,
  type AgentSnapshot,
  type TaskSnapshot,
  type SimulationSnapshot,
  type TerrainSnapshot,
  type TerrainCell,
} from './api'
import './App.css'

const roleDetails: Record<string, {
  name: string
  description: string
  color: string
}> = {
  drone: {
    name: 'Recon Drone',
    description: 'Aerial reconnaissance',
    color: '#35d6ff',
  },
  rescue_robot: {
    name: 'Rescue Unit',
    description: 'Ground rescue',
    color: '#a78bfa',
  },
  supply_unit: {
    name: 'Supply Unit',
    description: 'Supply delivery',
    color: '#f5b942',
  },
}

const terrainColors: Record<number, string> = {
  0: '#263b49',
  1: '#354453',
  2: '#176b91',
  3: '#9a6445',
  4: '#185e50',
  5: '#75602c',
}

function getAgentName(agent: AgentSnapshot) {
  return roleDetails[agent.role]?.name ?? agent.role
}

function getAgentColor(agent: AgentSnapshot) {
  return roleDetails[agent.role]?.color ?? '#35d6ff'
}

function getAgentDescription(agent: AgentSnapshot) {
  return roleDetails[agent.role]?.description ?? agent.role
}

function formatStatus(status: string) {
  return status.replaceAll('_', ' ').replace(/\b\w/g, (letter) =>
    letter.toUpperCase(),
  )
}

function getPriority(priority: number) {
  return ({
    1: 'Low',
    2: 'Medium',
    3: 'High',
    4: 'Critical',
  } as Record<number, string>)[priority] ?? 'Unknown'
}

function getBuildingHeight(x: number, y: number) {
  return 1.5 + ((x * 7 + y * 3) % 4) * 0.55
}

function Building({
  position,
  height,
}: {
  position: [number, number, number]
  height: number
}) {
  return (
    <group position={position}>
      <mesh position={[0, height / 2, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.88, height, 0.88]} />
        <meshStandardMaterial
          color="#354453"
          roughness={0.88}
        />
      </mesh>

      <mesh position={[0, height * 0.65, 0.445]}>
        <boxGeometry args={[0.32, 0.22, 0.025]} />
        <meshStandardMaterial
          color="#d97757"
          emissive="#7c3020"
          emissiveIntensity={0.25}
        />
      </mesh>

      <mesh position={[0, height * 0.35, 0.445]}>
        <boxGeometry args={[0.32, 0.22, 0.025]} />
        <meshStandardMaterial
          color="#6d879d"
          emissive="#182c3b"
        />
      </mesh>
    </group>
  )
}

function TerrainCellModel({ cell }: { cell: TerrainCell }) {
  const position: [number, number, number] = [
    cell.x - 9.5,
    0,
    cell.y - 9.5,
  ]

  const color = terrainColors[cell.terrain] ?? terrainColors[0]

  if (cell.terrain === 0) return null

  if (cell.terrain === 1) {
    return (
      <group position={position}>
        <mesh
          position={[0, 0.025, 0]}
          rotation={[-Math.PI / 2, 0, 0]}
          receiveShadow
        >
          <planeGeometry args={[1, 1]} />
          <meshStandardMaterial color="#202d39" />
        </mesh>

        <Building
          position={[0, 0, 0]}
          height={getBuildingHeight(cell.x, cell.y)}
        />
      </group>
    )
  }

  if (cell.terrain === 3) {
    return (
      <group position={position}>
        <mesh
          position={[0, 0.035, 0]}
          rotation={[-Math.PI / 2, 0, 0]}
        >
          <planeGeometry args={[1, 1]} />
          <meshStandardMaterial color={color} />
        </mesh>

        <mesh
          position={[0, 0.25, 0]}
          rotation={[0.2, 0.4, 0.15]}
          castShadow
        >
          <dodecahedronGeometry args={[0.32, 0]} />
          <meshStandardMaterial
            color="#a97852"
            roughness={1}
          />
        </mesh>
      </group>
    )
  }

  if (cell.terrain === 4 || cell.terrain === 5) {
    const rescue = cell.terrain === 4

    return (
      <group position={position}>
        <mesh
          position={[0, 0.035, 0]}
          rotation={[-Math.PI / 2, 0, 0]}
        >
          <planeGeometry args={[1, 1]} />
          <meshStandardMaterial
            color={color}
            roughness={0.9}
          />
        </mesh>

        <mesh position={[0, 0.18, 0]}>
          <cylinderGeometry args={[0.13, 0.13, 0.3, 12]} />
          <meshStandardMaterial
            color={rescue ? '#36d6a0' : '#f5b942'}
            emissive={rescue ? '#147a5c' : '#8b5c12'}
            emissiveIntensity={0.7}
          />
        </mesh>

        <pointLight
          position={[0, 0.45, 0]}
          color={rescue ? '#36d6a0' : '#f5b942'}
          intensity={0.6}
          distance={2}
        />
      </group>
    )
  }

  if (cell.terrain === 2) {
    return (
      <mesh
        position={[position[0], 0.055, position[2]]}
        rotation={[-Math.PI / 2, 0, 0]}
      >
        <planeGeometry args={[1, 1]} />
        <meshStandardMaterial
          color={color}
          roughness={0.25}
          metalness={0.25}
          transparent
          opacity={0.88}
        />
      </mesh>
    )
  }

  return null
}

function AgentModel({ agent }: { agent: AgentSnapshot }) {
  if (!agent.position) return null

  const aerial = agent.role === 'drone'
  const color = getAgentColor(agent)

  const position: [number, number, number] = [
    agent.position[0] - 9.5,
    aerial ? 1.3 : 0.55,
    agent.position[1] - 9.5,
  ]

  return (
    <group position={position}>
      <mesh castShadow>
        {aerial ? (
          <octahedronGeometry args={[0.42, 0]} />
        ) : (
          <boxGeometry args={[0.62, 0.42, 0.62]} />
        )}

        <meshStandardMaterial
          color={color}
          emissive={color}
          emissiveIntensity={0.45}
          metalness={0.35}
          roughness={0.35}
        />
      </mesh>

      <mesh position={[0, -0.48, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.48, 0.58, 32]} />
        <meshBasicMaterial color={color} transparent opacity={0.8} />
      </mesh>

      <pointLight color={color} intensity={1.5} distance={3} />
    </group>
  )
}

function TaskMarker({ task }: { task: TaskSnapshot }) {
  const color =
    task.priority === 4
      ? '#ff5e63'
      : task.priority === 3
        ? '#a78bfa'
        : '#f5b942'

  const position: [number, number, number] = [
    task.location[0] - 9.5,
    0.16,
    task.location[1] - 9.5,
  ]

  return (
    <group position={position}>
      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.28, 0.39, 32]} />
        <meshBasicMaterial color={color} transparent opacity={0.95} />
      </mesh>

      <mesh position={[0, 0.38, 0]}>
        <cylinderGeometry args={[0.035, 0.035, 0.55, 8]} />
        <meshStandardMaterial
          color={color}
          emissive={color}
          emissiveIntensity={0.8}
        />
      </mesh>

      <pointLight
        position={[0, 0.6, 0]}
        color={color}
        intensity={0.8}
        distance={2}
      />
    </group>
  )
}

function DisasterWorld({
  agents,
  tasks,
  terrain,
}: {
  agents: AgentSnapshot[]
  tasks: TaskSnapshot[]
  terrain: TerrainSnapshot | null
}) {
  return (
    <Canvas
      shadows
      camera={{ position: [11, 11, 13], fov: 38 }}
      dpr={[1, 1.5]}
    >
      <color attach="background" args={['#0b1420']} />
      <fog attach="fog" args={['#0b1420', 18, 34]} />

      <ambientLight intensity={1.2} />
      <directionalLight position={[8, 12, 5]} intensity={2} castShadow />

      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[20, 20]} />
        <meshStandardMaterial color="#172633" roughness={1} />
      </mesh>

      <Grid
        position={[0, 0.015, 0]}
        args={[20, 20]}
        cellSize={1}
        cellThickness={0.7}
        cellColor="#345064"
        sectionSize={3}
        sectionThickness={1}
        sectionColor="#47718a"
        fadeDistance={24}
        infiniteGrid={false}
      />

      {terrain?.cells.map((cell) => (
        <TerrainCellModel
          key={`${cell.x}-${cell.y}`}
          cell={cell}
        />
      ))}

      {tasks.map((task) => (
        <TaskMarker key={task.task_id} task={task} />
      ))}

      {agents.map((agent) => (
        <AgentModel key={agent.agent_id} agent={agent} />
      ))}

      <OrbitControls
        makeDefault
        minDistance={7}
        maxDistance={25}
        maxPolarAngle={Math.PI / 2.05}
      />
    </Canvas>
  )
}

function App() {
  const [snapshot, setSnapshot] = useState<SimulationSnapshot | null>(null)
  const [terrain, setTerrain] = useState<TerrainSnapshot | null>(null)
  const [connected, setConnected] = useState(false)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const inFlight = useRef(false)

  const refreshState = useCallback(async () => {
    try {
      const state = await getSimulationState()
      setSnapshot(state)
      setConnected(true)
      setError('')
      return state
    } catch {
      setConnected(false)
      setError('Cannot communicate with the SwarmOS backend.')
      return null
    }
  }, [])

  const refreshTerrain = useCallback(async () => {
    try {
      const terrainData = await getSimulationTerrain()
      setTerrain(terrainData)
      return terrainData
    } catch {
      setError('Could not load terrain data from the backend.')
      return null
    }
  }, [])

  useEffect(() => {
    let mounted = true

    Promise.all([
      getSimulationState(),
      getSimulationTerrain(),
    ])
      .then(([state, terrainData]) => {
        if (!mounted) return

        setSnapshot(state)
        setTerrain(terrainData)
        setConnected(true)
        setError('')
      })
      .catch(() => {
        if (!mounted) return

        setConnected(false)
        setError('Backend connection failed. Check the API server.')
      })
      .finally(() => {
        if (mounted) setLoading(false)
      })

    return () => {
      mounted = false
    }
  }, [])

  useEffect(() => {
    if (!snapshot?.is_running) return

    const interval = window.setInterval(async () => {
      if (inFlight.current) return

      inFlight.current = true

      try {
        const state = await stepSimulation()
        setSnapshot(state)
        setConnected(true)
        setError('')
      } catch {
        setConnected(false)
        setError('Simulation update failed. Check the backend connection.')
      } finally {
        inFlight.current = false
      }
    }, 800)

    return () => window.clearInterval(interval)
  }, [snapshot?.is_running])

  const performAction = async (action: () => Promise<unknown>) => {
    if (busy) return

    setBusy(true)
    setError('')

    try {
      await action()
      await refreshState()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Operation failed.')
    } finally {
      setBusy(false)
    }
  }

  const loadScenario = async () => {
    if (busy) return

    setBusy(true)
    setError('')

    try {
      const current = await getSimulationState()

      if (current.is_running) {
        throw new Error('Pause the simulation before loading a scenario.')
      }

      if (current.agents.length > 0 || current.tasks.length > 0) {
        throw new Error('Reset the simulation before loading sample data.')
      }

      await createAgent({
        agent_id: 'DR-01',
        role: 'drone',
        x: 2,
        y: 2,
        battery: 87,
      })

      await createAgent({
        agent_id: 'RR-02',
        role: 'rescue_robot',
        x: 5,
        y: 5,
        battery: 64,
      })

      await createAgent({
        agent_id: 'SU-03',
        role: 'supply_unit',
        x: 8,
        y: 3,
        battery: 92,
      })

      await createTask({
        task_id: 'MS-01',
        task_type: 'search',
        priority: 4,
        x: 12,
        y: 12,
      })

      await createTask({
        task_id: 'MS-02',
        task_type: 'rescue',
        priority: 3,
        x: 14,
        y: 4,
      })

      await createTask({
        task_id: 'MS-03',
        task_type: 'supply_delivery',
        priority: 2,
        x: 3,
        y: 14,
      })

      await refreshState()
      await refreshTerrain()
    } catch (err) {
      await refreshState()

      setError(
        err instanceof Error
          ? err.message
          : 'Could not load the sample scenario.',
      )
    } finally {
      setBusy(false)
    }
  }

  const agents = snapshot?.agents ?? []
  const tasks = snapshot?.tasks ?? []

  const activeAgents = agents.filter(
    (agent) => agent.status !== 'disabled',
  )

  const activeTasks = tasks.filter((task) =>
    ['pending', 'assigned', 'in_progress'].includes(task.status),
  )

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Shield size={23} />
          </div>

          <div>
            <h1>SwarmOS</h1>
            <span>RESCUE INTELLIGENCE</span>
          </div>
        </div>

        <div className="sidebar-label">COMMAND</div>

        <nav className="navigation">
          <a className="nav-item active" href="#overview">
            <Activity size={18} /> Overview
          </a>

          <a className="nav-item" href="#world">
            <Map size={18} /> Disaster world
          </a>

          <a className="nav-item" href="#agents">
            <Bot size={18} /> Agent fleet
          </a>

          <a className="nav-item" href="#missions">
            <Crosshair size={18} /> Missions
          </a>
        </nav>

        <div className="sidebar-label system-label">SYSTEM</div>

        <div className="system-status">
          <span className={`status-dot ${connected ? '' : 'warning'}`} />

          {connected ? 'Backend connected' : 'Backend disconnected'}

          <span className="system-caption">
            {connected ? 'Live API connection' : 'Waiting for connection'}
          </span>
        </div>

        <div className="sidebar-bottom">
          <div className="sidebar-bottom-icon">
            <Radio size={17} />
          </div>

          <div>
            <strong>Swarm coordination</strong>
            <span>Collective intelligence</span>
          </div>
        </div>
      </aside>

      <section className="main-content" id="overview">
        <header className="topbar">
          <div>
            <div className="breadcrumb">COMMAND CENTER / OVERVIEW</div>
            <h2>Disaster Response Operations</h2>
          </div>

          <div className="topbar-right">
            <div className="connection-pill">
              <span className={`status-dot ${connected ? '' : 'warning'}`} />
              {connected ? 'API CONNECTED' : 'DISCONNECTED'}
            </div>

            <div className="operator">
              <div className="operator-avatar">SO</div>
              <span>Operator</span>
            </div>
          </div>
        </header>

        <div className="dashboard-content">
          <div className="welcome-row">
            <div>
              <div className="eyebrow">LIVE SIMULATION ENVIRONMENT</div>
              <h3>Operational overview</h3>
              <p>
                Monitor autonomous rescue coordination and mission status.
              </p>
            </div>

            <div className="simulation-tag">
              <span
                className={`status-dot ${
                  snapshot?.is_running ? '' : 'warning'
                }`}
              />

              {snapshot?.is_running
                ? 'SIMULATION RUNNING'
                : 'SIMULATION PAUSED'}
            </div>
          </div>

          {error && (
            <div
              role="alert"
              style={{
                padding: '12px 16px',
                marginBottom: 16,
                border: '1px solid #9d514c',
                borderRadius: 8,
                color: '#ffb4aa',
                background: 'rgba(157, 81, 76, 0.12)',
                fontSize: 13,
              }}
            >
              <AlertTriangle
                size={15}
                style={{
                  verticalAlign: 'middle',
                  marginRight: 8,
                }}
              />

              {error}
            </div>
          )}

          <section className="metrics-grid">
            <article className="metric-card">
              <div className="metric-top">
                <span>Active agents</span>
                <Bot size={18} />
              </div>

              <strong>
                {activeAgents.length.toString().padStart(2, '0')}
                {' '}
                <small>
                  / {agents.length.toString().padStart(2, '0')}
                </small>
              </strong>

              <span className="metric-foot">
                Backend registered units
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Active missions</span>
                <Crosshair size={18} />
              </div>

              <strong>
                {activeTasks.length.toString().padStart(2, '0')}
              </strong>

              <span className="metric-foot">
                Pending and active tasks
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>API connection</span>
                <Wifi size={18} />
              </div>

              <strong className={connected ? '' : 'metric-warning'}>
                {connected ? 'ONLINE' : 'OFFLINE'}
              </strong>

              <span className="metric-foot">
                Backend connectivity
              </span>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Simulation tick</span>
                <Gauge size={18} />
              </div>

              <strong>
                {(snapshot?.tick ?? 0).toString().padStart(3, '0')}
              </strong>

              <span className="metric-foot">
                Backend simulation clock
              </span>
            </article>
          </section>

          <section
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              gap: 10,
              margin: '18px 0',
            }}
          >
            <button
              disabled={busy || !connected || snapshot?.is_running}
              onClick={() => void performAction(startSimulation)}
              style={controlStyle}
            >
              <Play size={15} /> Start
            </button>

            <button
              disabled={busy || !connected || !snapshot?.is_running}
              onClick={() => void performAction(pauseSimulation)}
              style={controlStyle}
            >
              <Pause size={15} /> Pause
            </button>

            <button
              disabled={busy || !connected || snapshot?.is_running}
              onClick={() => void performAction(stepSimulation)}
              style={controlStyle}
            >
              <SkipForward size={15} /> Step
            </button>

            <button
              disabled={busy || !connected}
              onClick={() => void performAction(resetSimulation)}
              style={controlStyle}
            >
              <RotateCcw size={15} /> Reset
            </button>

            <button
              disabled={busy || !connected || snapshot?.is_running}
              onClick={() => void loadScenario()}
              style={controlStyle}
            >
              <Plus size={15} /> Load sample scenario
            </button>
          </section>

          <section className="world-section" id="world">
            <div className="section-heading">
              <div>
                <div className="eyebrow">SPATIAL INTELLIGENCE</div>
                <h3>Disaster world</h3>
              </div>

              <div className="world-actions">
                <span className="world-coordinate">
                  GRID: {terrain?.width ?? 20} x {terrain?.height ?? 20}
                </span>

                <span className="live-indicator">
                  <span
                    className={`status-dot ${
                      connected ? '' : 'warning'
                    }`}
                  />

                  {connected ? 'LIVE DATA' : 'OFFLINE'}
                </span>
              </div>
            </div>

            <div className="world-container">
              <DisasterWorld
                agents={agents}
                tasks={tasks}
                terrain={terrain}
              />

              <div className="world-overlay world-overlay-top">
                <span>
                  <span
                    className={`status-dot ${
                      terrain ? '' : 'warning'
                    }`}
                  />

                  {terrain
                    ? 'BACKEND TERRAIN LOADED'
                    : 'LOADING BACKEND TERRAIN'}
                </span>

                <span>3D ENVIRONMENT</span>
              </div>

              <div className="world-overlay world-overlay-bottom">
                <div className="legend-item">
                  <i className="legend-drone" /> Drone
                </div>

                <div className="legend-item">
                  <i className="legend-rescue" /> Rescue
                </div>

                <div className="legend-item">
                  <i className="legend-supply" /> Supply
                </div>

                <div className="legend-item">
                  <i className="legend-building" /> Structure
                </div>

                <div className="legend-item">
                  <i
                    style={{
                      display: 'inline-block',
                      width: 9,
                      height: 9,
                      borderRadius: '50%',
                      background: '#176b91',
                      marginRight: 5,
                    }}
                  />
                  Water
                </div>

                <div className="legend-item">
                  <i
                    style={{
                      display: 'inline-block',
                      width: 9,
                      height: 9,
                      borderRadius: '50%',
                      background: '#ff5e63',
                      marginRight: 5,
                    }}
                  />
                  Mission
                </div>
              </div>

              <div className="map-hint">
                Drag to rotate - Scroll to zoom
              </div>
            </div>
          </section>

          <section className="lower-grid">
            <article className="panel" id="agents">
              <div className="panel-heading">
                <div>
                  <div className="eyebrow">AUTONOMOUS FLEET</div>
                  <h3>Agent units</h3>
                </div>

                <span className="count-badge">
                  {agents.length.toString().padStart(2, '0')} UNITS
                </span>
              </div>

              <div className="agent-list">
                {agents.length === 0 ? (
                  <p className="metric-foot">
                    {loading
                      ? 'Loading agents...'
                      : 'No agents registered. Load a sample scenario to begin.'}
                  </p>
                ) : (
                  agents.map((agent) => (
                    <div className="agent-row" key={agent.agent_id}>
                      <div
                        className="agent-icon"
                        style={{ color: getAgentColor(agent) }}
                      >
                        {agent.role === 'drone' ? (
                          <Drone size={19} />
                        ) : agent.role === 'rescue_robot' ? (
                          <Bot size={19} />
                        ) : (
                          <Truck size={19} />
                        )}
                      </div>

                      <div className="agent-info">
                        <strong>{getAgentName(agent)}</strong>
                        <span>
                          {agent.agent_id} - {getAgentDescription(agent)}
                        </span>
                      </div>

                      <div className="agent-battery">
                        <span>{Math.round(agent.battery)}%</span>

                        <div className="battery-track">
                          <i style={{ width: `${agent.battery}%` }} />
                        </div>
                      </div>

                      <span className="agent-status">
                        {formatStatus(agent.status)}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </article>

            <article className="panel" id="missions">
              <div className="panel-heading">
                <div>
                  <div className="eyebrow">MISSION CONTROL</div>
                  <h3>Task activity</h3>
                </div>

                <span className="count-badge">
                  {tasks.length.toString().padStart(2, '0')} TASKS
                </span>
              </div>

              <div className="mission-list">
                {tasks.length === 0 ? (
                  <p className="metric-foot">
                    No tasks registered.
                  </p>
                ) : (
                  tasks.map((task) => (
                    <div className="mission-row" key={task.task_id}>
                      <div
                        className={`mission-icon ${
                          task.priority === 4
                            ? 'danger'
                            : task.priority === 3
                              ? 'purple'
                              : 'amber'
                        }`}
                      >
                        {task.task_type === 'search' ? (
                          <AlertTriangle size={17} />
                        ) : task.task_type === 'rescue' ? (
                          <Crosshair size={17} />
                        ) : (
                          <Boxes size={17} />
                        )}
                      </div>

                      <div className="mission-info">
                        <strong>
                          {formatStatus(task.task_type)} operation
                        </strong>

                        <span>
                          Priority: {getPriority(task.priority)} -{' '}
                          {task.assigned_agent_id ?? 'Unassigned'}
                        </span>
                      </div>

                      <span className="mission-state active-state">
                        {formatStatus(task.status)}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </article>
          </section>

          <footer className="dashboard-footer">
            <span>
              SwarmOS - Collective Intelligence. Autonomous Coordination.
            </span>

            <span>
              <Signal size={13} />
              {connected ? 'LIVE BACKEND DATA' : 'BACKEND DISCONNECTED'}
            </span>
          </footer>
        </div>
      </section>
    </main>
  )
}

const controlStyle = {
  display: 'inline-flex',
  alignItems: 'center',
  gap: 7,
  padding: '10px 14px',
  border: '1px solid #345064',
  borderRadius: 7,
  background: '#172633',
  color: '#dce8f0',
  fontSize: 12,
  fontWeight: 600,
  cursor: 'pointer',
  opacity: 1,
}

export default App
