const RAW_API_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')
const API_BASE = `${RAW_API_URL}/api`

export async function fetchHealth() {
  const res = await fetch(`${API_BASE}/health`)
  if (!res.ok) throw new Error(`Health check failed (${res.status})`)
  return res.json()
}

export async function fetchIncidents() {
  const res = await fetch(`${API_BASE}/incidents`)
  if (!res.ok) throw new Error(`Failed to load incidents (${res.status})`)
  return res.json()
}

export async function fetchIncidentDetail(incidentId) {
  const res = await fetch(`${API_BASE}/incidents/${incidentId}`)
  if (!res.ok) throw new Error(`Failed to load ${incidentId} (${res.status})`)
  return res.json()
}

export async function resolveIncident(incidentId, report, approver = 'oncall-lead@cosmicraft.dev', notes = '') {
  const res = await fetch(`${API_BASE}/incidents/${incidentId}/resolve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ report, approver, notes }),
  })
  if (!res.ok) throw new Error(`Failed to resolve ${incidentId} (${res.status})`)
  return res.json()
}

export async function resetIncident(incidentId) {
  const res = await fetch(`${API_BASE}/incidents/${incidentId}/reset`, {
    method: 'POST',
  })
  if (!res.ok) throw new Error(`Failed to reset ${incidentId} (${res.status})`)
  return res.json()
}

export async function executeSqlProbe(sqlQuery) {
  const res = await fetch(`${API_BASE}/sql/execute`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sql_query: sqlQuery }),
  })
  if (!res.ok) throw new Error(`SQL probe failed (${res.status})`)
  return res.json()
}

/**
 * Consume the FastAPI SSE stream from POST /api/investigate/{incident_id}.
 */
export async function streamInvestigation(incidentId, mode, onEvent, signal) {
  const res = await fetch(`${API_BASE}/investigate/${incidentId}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode }),
    signal,
  })
  if (!res.ok) {
    throw new Error(`Investigation request failed (${res.status})`)
  }
  if (!res.body) {
    throw new Error('Streaming response body unavailable.')
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    const chunks = buffer.split('\n\n')
    buffer = chunks.pop() || ''

    for (const chunk of chunks) {
      const line = chunk
        .split('\n')
        .find((l) => l.startsWith('data:'))
      if (!line) continue
      const jsonStr = line.slice(5).trim()
      if (!jsonStr) continue
      try {
        const parsed = JSON.parse(jsonStr)
        onEvent(parsed)
      } catch (err) {
        console.error('Failed to parse SSE payload', err, jsonStr)
      }
    }
  }
}
