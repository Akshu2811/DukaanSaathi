import type { CapabilitiesResponse, HealthResponse } from './types.ts'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function getJson<T>(path: string, signal?: AbortSignal, acceptStatuses: number[] = []): Promise<T> {
  const response = await fetch(`/api${path}`, { signal, headers: { Accept: 'application/json' } })
  if (!response.ok && !acceptStatuses.includes(response.status)) {
    throw new ApiError(response.status, `GET /api${path} failed with ${response.status}`)
  }
  return (await response.json()) as T
}

// /health returns 503 with a JSON body when the backend is degraded, so it still parses.
export const getHealth = (signal?: AbortSignal) => getJson<HealthResponse>('/health', signal, [503])

export const getCapabilities = (signal?: AbortSignal) =>
  getJson<CapabilitiesResponse>('/capabilities', signal)
