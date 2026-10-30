// Number formatting used across the page. Missing values (null) show as "—".

const MISSING = '—'

// Dollars in millions: 391035000000 -> "$391,035M"
export function millions(value) {
  if (value === null || value === undefined) return MISSING
  const text = Math.abs(value / 1e6).toLocaleString('en-US', { maximumFractionDigits: 0 })
  return `${value < 0 ? '−' : ''}$${text}M`
}

// Dollars in billions: 5000000000 -> "$5B"
export function billions(value) {
  if (value === null || value === undefined) return MISSING
  return `$${(value / 1e9).toLocaleString('en-US', { maximumFractionDigits: 1 })}B`
}

// Counts in millions, no $ sign: 15005000000 -> "15,005M"
export function countMillions(value) {
  if (value === null || value === undefined) return MISSING
  return `${(value / 1e6).toLocaleString('en-US', { maximumFractionDigits: 0 })}M`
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

// Plain-English names for the cost-of-debt methods the backend reports.
export const DEBT_METHODS = {
  no_debt: 'no debt, so its cost barely matters',
  actual_rating: 'your credit rating from ratings.csv',
  synthetic: 'a synthetic rating from interest coverage',
  cash_rich_fallback: 'a moderate spread, because cash is larger than debt',
  distressed_fallback: 'the lowest rating bucket, because operating income is zero or negative',
  interest_missing_fallback: "a moderate spread, because recent interest expense isn't reported",
  etf_skipped: 'skipped (ETF)',
}

// "2025-09-27" -> "FY2025"
export function fiscalYear(endDate) {
  return `FY${endDate.slice(0, 4)}`
}

// Link to the filing's folder on EDGAR, e.g. .../data/320193/000032019325000079/
export function filingUrl(cik, record) {
  const source = record.components ? record.components[0] : record
  return `https://www.sec.gov/Archives/edgar/data/${Number(cik)}/${source.accn.replaceAll('-', '')}/`
}
