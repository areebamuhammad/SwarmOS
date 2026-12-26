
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

export interface SimulationMetrics {
  started_task_count: number
  unstarted_task_count: number
  mean_response_time_started: number | null
  mean_response_time_censored: number | null
  total_task_count: number
  completed_task_count: number
  completion_rate: number | null
  priority_weighted_completion_rate: number | null
  priority_weighted_on_time_completion_rate: number | null
  tasks_without_deadline: number
  total_energy_spent: number
  energy_per_completed_task: number | null
  agent_fairness_jain: number | null
  allocated_task_count: number
  current_allocation_rate: number | null
  messages_delivered: number | null
  packet_loss_count: number | null
  messages_per_completed_task: number | null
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

const REQUEST_TIMEOUT_MS = 15_000
const rawApiBaseUrl =
  typeof import.meta !== 'undefined' &&
  import.meta.env &&
  typeof import.meta.env.VITE_API_BASE_URL === 'string'
    ? import.meta.env.VITE_API_BASE_URL.trim()
    : ''
const API_BASE_URL = (rawApiBaseUrl || '/api').replace(/\/+$/, '')

async function getErrorMessage(response: Response): Promise<string> {
  if (response.status >= 500) {
    return 'Server error. Please try again later.'
  }

  const fallback = `Request failed (${response.status}).`
  const rawBody = (await response.text()).trim()

  if (!rawBody) {
    return fallback
  }

  // Never expose raw HTML error pages.
  if (rawBody.startsWith('<')) {
    return fallback
  }

  if (rawBody.startsWith('{') || rawBody.startsWith('[')) {
    try {
      const parsed: unknown = JSON.parse(rawBody)
      if (
        typeof parsed === 'object' &&
        parsed !== null &&
        'detail' in parsed &&
        typeof (parsed as { detail: unknown }).detail === 'string'
      ) {
        const detail = (parsed as { detail: string }).detail.trim()
        return detail || fallback
      }
      return fallback
    } catch {
      return fallback
    }
  }

  return rawBody
}

async function apiRequest<T>(
  endpoint: string,
  method = 'GET',
  body?: unknown,
): Promise<T> {
  const controller = new AbortController()
  const timeoutId = globalThis.setTimeout(() => {
    controller.abort()
  }, REQUEST_TIMEOUT_MS)

  try {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
      },
      signal: controller.signal,
      ...(body !== undefined && {
        body: JSON.stringify(body),
      }),
    })

    if (!response.ok) {
      throw new Error(await getErrorMessage(response))
    }

    return (await response.json()) as T
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new Error(
        `Request timed out after ${REQUEST_TIMEOUT_MS / 1000} seconds. Please check the backend connection.`,
        { cause: error },
      )
    }
    if (error instanceof TypeError) {
      throw new Error(
        'Cannot connect to the SwarmOS backend. Check your connection.',
        { cause: error },
      )
    }
    throw error
  } finally {
    globalThis.clearTimeout(timeoutId)
  }
}

export const getSimulationState = () =>
  apiRequest<SimulationSnapshot>('/simulation/state')

export const getSimulationMetrics = () =>
  apiRequest<SimulationMetrics>('/simulation/metrics')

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
