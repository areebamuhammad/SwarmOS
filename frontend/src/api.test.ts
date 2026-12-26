import assert from 'node:assert/strict'
import { afterEach, describe, it, mock } from 'node:test'

import {
  createAgent,
  createTask,
  getSimulationMetrics,
  getSimulationState,
  getSimulationTerrain,
  pauseSimulation,
  resetSimulation,
  startSimulation,
  stepSimulation,
} from './api.ts'

const originalFetch = globalThis.fetch

afterEach(() => {
  globalThis.fetch = originalFetch
  mock.timers.reset()
  mock.restoreAll()
})

describe('apiRequest and exported API functions', () => {
  it('parses JSON on a successful API response', async () => {
    const mockSnapshot = {
      tick: 3,
      is_running: false,
      agents: [],
      tasks: [],
    }

    let capturedUrl = ''
    let capturedInit: RequestInit | undefined

    globalThis.fetch = (async (input, init) => {
      capturedUrl = String(input)
      capturedInit = init
      return new Response(JSON.stringify(mockSnapshot), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }) as typeof fetch

    const result = await getSimulationState()

    assert.deepEqual(result, mockSnapshot)
    assert.equal(capturedUrl, '/api/simulation/state')
    assert.equal(capturedInit?.method, 'GET')
  })

  it('extracts string detail from 4xx JSON error responses', async () => {
    globalThis.fetch = (async () =>
      new Response(JSON.stringify({ detail: 'Maximum task limit reached.' }), {
        status: 409,
        headers: { 'Content-Type': 'application/json' },
      })) as typeof fetch

    await assert.rejects(
      () => getSimulationMetrics(),
      (error: unknown) => {
        assert.ok(error instanceof Error)
        assert.equal(error.message, 'Maximum task limit reached.')
        return true
      },
    )
  })

  it('preserves trimmed plain-text error messages for 4xx responses', async () => {
    globalThis.fetch = (async () =>
      new Response('  Agent ID already exists.  ', {
        status: 409,
      })) as typeof fetch

    await assert.rejects(
      () => getSimulationState(),
      (error: unknown) => {
        assert.ok(error instanceof Error)
        assert.equal(error.message, 'Agent ID already exists.')
        return true
      },
    )
  })

  it('uses safe fallback for 4xx JSON array/object detail', async () => {
    for (const body of [
      { detail: [{ msg: 'field required' }] },
      { detail: { nested: 'error' } },
    ]) {
      globalThis.fetch = (async () =>
        new Response(JSON.stringify(body), {
          status: 422,
          headers: { 'Content-Type': 'application/json' },
        })) as typeof fetch

      await assert.rejects(
        () => getSimulationState(),
        (error: unknown) => {
          assert.ok(error instanceof Error)
          assert.equal(error.message, 'Request failed (422).')
          return true
        },
      )
    }
  })

  it('uses safe fallback for empty, malformed JSON, and HTML 4xx bodies', async () => {
    for (const raw of ['', '{not valid json', '<html><body>Bad Request</body></html>']) {
      globalThis.fetch = (async () =>
        new Response(raw, {
          status: 400,
        })) as typeof fetch

      await assert.rejects(
        () => getSimulationTerrain(),
        (error: unknown) => {
          assert.ok(error instanceof Error)
          assert.equal(error.message, 'Request failed (400).')
          return true
        },
      )
    }
  })

  it('suppresses raw JSON and HTML response bodies on 5xx errors', async () => {
    for (const raw of [
      JSON.stringify({ detail: 'Internal traceback details' }),
      '<html><body>500 Internal Server Error</body></html>',
      '',
    ]) {
      globalThis.fetch = (async () =>
        new Response(raw, {
          status: 500,
        })) as typeof fetch

      await assert.rejects(
        () => getSimulationTerrain(),
        (error: unknown) => {
          assert.ok(error instanceof Error)
          assert.equal(error.message, 'Server error. Please try again later.')
          return true
        },
      )
    }
  })

  it('converts network failures into a friendly connection error', async () => {
    const networkError = new TypeError('Failed to fetch')
    globalThis.fetch = (async () => {
      throw networkError
    }) as typeof fetch

    await assert.rejects(
      () => getSimulationState(),
      (error: unknown) => {
        assert.ok(error instanceof Error)
        assert.equal(
          error.message,
          'Cannot connect to the SwarmOS backend. Check your connection.',
        )
        assert.equal(error.cause, networkError)
        return true
      },
    )
  })

  it('aborts and throws a friendly error after the 15-second timeout', async () => {
    mock.timers.enable({ apis: ['setTimeout'] })

    globalThis.fetch = ((_input, init) =>
      new Promise((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          reject(new DOMException('The operation was aborted.', 'AbortError'))
        })
      })) as typeof fetch

    const requestPromise = getSimulationState()

    mock.timers.tick(15_000)

    await assert.rejects(
      () => requestPromise,
      (error: unknown) => {
        assert.ok(error instanceof Error)
        assert.equal(
          error.message,
          'Request timed out after 15 seconds. Please check the backend connection.',
        )
        assert.ok(error.cause instanceof DOMException)
        assert.equal(error.cause.name, 'AbortError')
        return true
      },
    )
  })

  it('clears the timeout timer when a request completes', async () => {
    const clearTimeoutSpy = mock.method(globalThis, 'clearTimeout')

    globalThis.fetch = (async () =>
      new Response(JSON.stringify({ is_running: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })) as typeof fetch

    await startSimulation()

    assert.equal(clearTimeoutSpy.mock.callCount(), 1)
  })

  it('uses correct HTTP methods, endpoints, and request bodies', async () => {
    const calls: Array<{ url: string; method?: string; body?: string }> = []

    globalThis.fetch = (async (input, init) => {
      calls.push({
        url: String(input),
        method: init?.method,
        body: typeof init?.body === 'string' ? init.body : undefined,
      })
      return new Response(JSON.stringify({}), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }) as typeof fetch

    await getSimulationState()
    await getSimulationMetrics()
    await getSimulationTerrain()
    await startSimulation()
    await pauseSimulation()
    await resetSimulation()
    await stepSimulation()
    await createAgent({ agent_id: 'DR-01', role: 'drone', x: 2, y: 3, battery: 90 })
    await createTask({ task_id: 'TS-01', task_type: 'search', priority: 3, x: 4, y: 5 })

    assert.deepEqual(calls, [
      { url: '/api/simulation/state', method: 'GET', body: undefined },
      { url: '/api/simulation/metrics', method: 'GET', body: undefined },
      { url: '/api/simulation/terrain', method: 'GET', body: undefined },
      { url: '/api/simulation/start', method: 'POST', body: undefined },
      { url: '/api/simulation/pause', method: 'POST', body: undefined },
      { url: '/api/simulation/reset', method: 'POST', body: undefined },
      { url: '/api/simulation/step', method: 'POST', body: undefined },
      {
        url: '/api/simulation/agents',
        method: 'POST',
        body: JSON.stringify({ agent_id: 'DR-01', role: 'drone', x: 2, y: 3, battery: 90 }),
      },
      {
        url: '/api/simulation/tasks',
        method: 'POST',
        body: JSON.stringify({ task_id: 'TS-01', task_type: 'search', priority: 3, x: 4, y: 5 }),
      },
    ])
  })
})
