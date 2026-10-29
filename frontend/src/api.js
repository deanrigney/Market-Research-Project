// Talks to the backend. The Vite proxy forwards /api to FastAPI on port 8000.

export class ApiError extends Error {
  constructor(code, message) {
    super(message)
    this.code = code
  }
}

// Run the model. `signal` lets the caller cancel the request (see App.jsx).
export async function fetchModel({ ticker, overrides, price }, signal) {
  let response
  try {
    response = await fetch('/api/model', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ticker, overrides, price }),
      signal,
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error // cancelled on purpose; not a real error
    throw new ApiError('network', 'Could not reach the backend. Is it running on port 8000?')
  }

  const body = await response.json().catch(() => null)
  if (response.ok) return body

  // Our own errors look like {error: {code, message}}.
  if (body?.error) throw new ApiError(body.error.code, body.error.message)
  // FastAPI's request checks look like {detail: [{msg, loc}]}.
  if (Array.isArray(body?.detail)) {
    const first = body.detail[0]
    throw new ApiError('bad_request', `${first.loc.at(-1)}: ${first.msg}`)
  }
  throw new ApiError('unknown', `The backend replied with HTTP ${response.status}.`)
}
