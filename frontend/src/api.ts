
export type AgentRole = 'drone' | 'rescue_robot' | 'supply_unit'
export type TaskType = 'search' | 'rescue' | 'supply_delivery'
export type TaskPriority = 1 | 2 | 3 | 4
export interface AgentSnapshot {
  agent_id: string
  role: string
  status: string
  battery: number
  health: number
  position: [number, number] | null
}

export interface TaskSnapshot {
  task_id: string
  task_type: string
  priority: number
  status: string
  location: [number, number]
  assigned_agent_id: string | null
}

export interface SimulationSnapshot {
  tick: number
  is_running: boolean
  agents: AgentSnapshot[]
  tasks: TaskSnapshot[]
}

export interface TerrainCell {
  x: number
  y: number
  terrain: number
}

export interface TerrainSnapshot {
  width: number
  height: number
  cells: TerrainCell[]
}

export interface CreateAgentRequest {
  agent_id?: string
  role: AgentRole
  x: number
  y: number
  battery?: number
  health?: number
}

export interface CreateTaskRequest {
  task_id?: string
  task_type: TaskType
  priority?: TaskPriority
  x: number
  y: number
}

export interface AgentCreateResponse {
  agent_id: string
  role: string
  status: string
  battery: number
  health: number
  position: [number, number]
}

export interface TaskCreateResponse {
  task_id: string
  task_type: string
  priority: number
  status: string
  location: [number, number]
}

async function apiRequest<T>(
  endpoint: string,
  method = 'GET',
  body?: unknown,
): Promise<T> {
  const response = await fetch(`/api${endpoint}`, {
    method,
    headers: {
      'Content-Type': 'application/json',
    },
    ...(body !== undefined && {
      body: JSON.stringify(body),
    }),
  })

  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `API error: ${response.status}`)
  }

  return response.json() as Promise<T>
}

export const getSimulationState = () =>
  apiRequest<SimulationSnapshot>('/simulation/state')

export const getSimulationTerrain = () =>
  apiRequest<TerrainSnapshot>('/simulation/terrain')

export const startSimulation = () =>
  apiRequest<{ is_running: boolean }>('/simulation/start', 'POST')

export const pauseSimulation = () =>
  apiRequest<{ is_running: boolean }>('/simulation/pause', 'POST')

export const resetSimulation = () =>
  apiRequest<SimulationSnapshot>('/simulation/reset', 'POST')

export const stepSimulation = () =>
  apiRequest<SimulationSnapshot>('/simulation/step', 'POST')

export const createAgent = (payload: CreateAgentRequest) =>
  apiRequest<AgentCreateResponse>(
    '/simulation/agents',
    'POST',
    payload,
  )

export const createTask = (payload: CreateTaskRequest) =>
  apiRequest<TaskCreateResponse>(
    '/simulation/tasks',
    'POST',
    payload,
  )
