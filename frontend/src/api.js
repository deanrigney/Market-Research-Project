// Talks to the backend. The Vite proxy forwards /api to FastAPI on port 8000.

export class ApiError extends Error {
  constructor(code, message) {
    super(message)
    this.code = code
  }
}

// Every request goes through here, so every page gets the same clear error messages.
// `signal` lets the caller cancel the request (see ValuationTab.jsx).
async function request(url, options = {}) {
  let response
  try {
    response = await fetch(url, options)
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
  // A plain-text 502 or 504 comes from the Vite proxy itself: the backend didn't answer.
  // (Our backend's own errors always come as JSON, handled above.)
  if (body === null && (response.status === 502 || response.status === 504)) {
    throw new ApiError('network', 'Could not reach the backend. Is it running on port 8000?')
  }
  throw new ApiError('unknown', `The backend replied with HTTP ${response.status}.`)
}

// Run the model.
export function fetchModel({ ticker, overrides, price }, signal) {
  return request('/api/model', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ticker, overrides, price }),
    signal,
  })
}

// Name, price and key stats for the stock page.
export function fetchStock(ticker, signal) {
  return request(`/api/stock/${encodeURIComponent(ticker)}`, { signal })
}

// About 5 years of daily prices for the chart.
export function fetchHistory(ticker, signal) {
  return request(`/api/stock/${encodeURIComponent(ticker)}/history`, { signal })
}

// The three financial statements for the Financials tab.
export function fetchFinancials(ticker, signal) {
  return request(`/api/stock/${encodeURIComponent(ticker)}/financials`, { signal })
}

// Earnings releases, 10-Qs and 10-Ks from the last 5 years, for the chart's markers.
export function fetchEvents(ticker, signal) {
  return request(`/api/stock/${encodeURIComponent(ticker)}/events`, { signal })
}

// Headlines from the last 30 days, newest first.
export function fetchNews(ticker, signal) {
  return request(`/api/stock/${encodeURIComponent(ticker)}/news`, { signal })
}
