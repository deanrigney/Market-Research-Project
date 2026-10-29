// Number formatting used across the page. Missing values (null) show as "—".

const MISSING = '—'

// Dollars in millions: 391035000000 -> "$391,035M"
export function millions(value) {
  if (value === null || value === undefined) return MISSING
  const text = Math.abs(value / 1e6).toLocaleString('en-US', { maximumFractionDigits: 0 })
  return `${value < 0 ? '−' : ''}$${text}M`
}

// Decimals as percentages: 0.311 -> "31.1%"
export function percent(value, digits = 1) {
  if (value === null || value === undefined) return MISSING
  return `${(value * 100).toFixed(digits)}%`
}

// Per-share amounts: 92.594 -> "$92.59"
export function perShare(value) {
  if (value === null || value === undefined) return MISSING
  const text = Math.abs(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return `${value < 0 ? '−' : ''}$${text}`
}

// "2025-09-27" -> "FY2025"
export function fiscalYear(endDate) {
  return `FY${endDate.slice(0, 4)}`
}
