import { useEffect, useState } from 'react'
import { AnimatePresence } from 'motion/react'
import { fetchFinancials } from '../api'
import { filingUrl, fiscalYear } from '../format'
import { Card, Reveal, SwipeHint } from './Card'

const MISSING = '—'

// Format one number the way a 10-K table does: dollars in millions (no "$" or "M" on every cell),
// per-share amounts in dollars, share counts in millions. Small companies get one decimal place.
function cell(value, unit, decimals) {
  if (value === null || value === undefined) return MISSING
  if (unit === 'per_share') {
    const text = Math.abs(value).toFixed(2)
    return value < 0 ? `−$${text}` : `$${text}`
  }
  const text = Math.abs(value / 1e6).toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
  return value < 0 ? `−${text}` : text
}

// Income statement, balance sheet and cash flow statement from the 10-Ks, one at a time.
// Every number links to the filing it came from; hovering shows the XBRL tag.
export default function FinancialsTab({ ticker }) {
  const [answer, setAnswer] = useState(null) // {ticker, data} or {ticker, error}
  const [statementName, setStatementName] = useState('Income statement')
  const [showSources, setShowSources] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    fetchFinancials(ticker, controller.signal)
      .then((data) => setAnswer({ ticker, data }))
      .catch((err) => {
        if (err.name !== 'AbortError') setAnswer({ ticker, error: err })
      })
    return () => controller.abort()
  }, [ticker])

  const current = answer?.ticker === ticker ? answer : null
  if (current?.error) {
    return (
      <section className="rounded-2xl border border-down/20 bg-down/[0.05] p-5 sm:p-6">
        <p className="text-red-200">{current.error.message}</p>
      </section>
    )
  }
  if (!current) return <FinancialsLoading />

  const { data } = current
  const statement = data.statements.find((s) => s.name === statementName)
  const years = data.fiscal_year_ends
  // One decimal place for companies with under $10B of assets, so small numbers don't round to 0.
  const totalAssets = data.statements[1].lines.find((l) => l.item === 'total_assets').values.at(-1)?.value
  const decimals = totalAssets && totalAssets < 10e9 ? 1 : 0

  // Numbers we calculated (rather than read straight off the filing) get a numbered marker and a footnote.
  const footnotes = []
  for (const line of statement.lines) {
    const note = line.values.find((record) => record?.note)?.note
    if (note && !footnotes.some((f) => f.note === note)) footnotes.push({ label: line.label, note })
  }
  const marker = (line) => {
    const note = line.values.find((record) => record?.note)?.note
    const index = footnotes.findIndex((f) => f.note === note)
    return index >= 0 ? <sup className="ml-0.5 text-blue-light">{index + 1}</sup> : null
  }

  return (
    <div className="space-y-6">
      {data.industry_warning && (
        <section className="rounded-2xl border border-amber-300/15 bg-amber-950/40 p-5 text-sm text-amber-100/80 backdrop-blur-[18px] sm:p-6">
          {data.industry_warning}
        </section>
      )}

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div role="group" aria-label="Financial statement" className="flex flex-wrap rounded-full border border-line bg-surface-2/40 p-0.5 text-sm">
            {data.statements.map(({ name }) => (
              <button
                key={name}
                type="button"
                onClick={() => setStatementName(name)}
                aria-pressed={statementName === name}
                className={`rounded-full px-3 py-1 transition ${
                  statementName === name ? 'bg-surface-2 text-neutral-100' : 'text-muted hover:text-neutral-200'
                }`}
              >
                {name}
              </button>
            ))}
          </div>
          <p className="text-xs text-muted">$ millions, except per-share amounts · fiscal years</p>
        </div>

        <AnimatePresence mode="wait">
          <Reveal key={statementName}>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-sm tabular-nums">
                <thead>
                  <tr className="text-muted">
                    {/* On a phone the line names stay put while the years scroll sideways. */}
                    <th className="sticky left-0 z-10 bg-surface sm:static sm:bg-transparent py-2 pr-4 text-left font-normal">{statement.name}</th>
                    {years.map((end) => (
                      <th key={end} className="px-3 py-2 text-right font-normal">{fiscalYear(end)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {statement.lines.map((line) => (
                    <tr key={line.item} className={`transition hover:bg-white/[0.02] ${line.total ? 'font-semibold' : ''}`}>
                      <td className={`sticky left-0 z-10 bg-surface sm:static sm:bg-transparent py-2 pr-4 whitespace-nowrap ${line.total ? 'text-neutral-100' : 'text-neutral-300'}`}>
                        {line.label}
                        {marker(line)}
                      </td>
                      {line.values.map((record, index) => (
                        <td key={years[index]} className="px-3 py-2 text-right whitespace-nowrap">
                          {record ? (
                            <a
                              href={filingUrl(data.cik, record)}
                              target="_blank"
                              rel="noreferrer"
                              title={`${record.tag}${record.filed ? ` · 10-K filed ${record.filed}` : ''}`}
                              className="underline-offset-2 hover:text-blue-light hover:underline"
                            >
                              {cell(record.value, line.unit, decimals)}
                            </a>
                          ) : (
                            <span className="text-muted">{MISSING}</span>
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Reveal>
        </AnimatePresence>
        <SwipeHint />

        <div className="mt-4 space-y-1 text-xs text-muted">
          {footnotes.map((f, index) => (
            <p key={f.note}>
              <sup className="text-blue-light">{index + 1}</sup> {f.label}: {f.note}
            </p>
          ))}
          <p>
            "—" means the company didn't report that line in its 10-K (for example, many companies have no
            research &amp; development). Click any number to open the filing it came from. Cash flow lines
            (capital expenditures, buybacks, dividends) are cash paid out.
          </p>
          <p>Source: {data.source}.</p>
        </div>

        <button
          onClick={() => setShowSources(!showSources)}
          className="mt-4 rounded-full border border-line px-3 py-1 text-sm text-neutral-300 transition hover:bg-surface-2"
        >
          {showSources ? 'Hide tags' : 'Show tags'}
        </button>
        {showSources && (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-xs">
              <tbody className="divide-y divide-line">
                {statement.lines.map((line) => {
                  const tags = [...new Set(line.values.map((record) => record?.tag).filter(Boolean))]
                  return (
                    <tr key={line.item} className="align-top">
                      <td className="py-2 pr-3 whitespace-nowrap text-neutral-300">{line.label}</td>
                      <td className="py-2 break-all text-muted">{tags.join(', ') || 'not reported'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-muted">
              Tags are the XBRL labels the company used in its filing. Where two tags are joined with + or −, we
              calculated the line from them (see the numbered notes).
            </p>
          </div>
        )}
      </Card>
    </div>
  )
}

// Shimmering rows in the shape of the table while it loads.
function FinancialsLoading() {
  return (
    <Card aria-busy="true">
      <p className="sr-only">Loading financial statements…</p>
      <div className="skeleton h-8 w-80 max-w-full" />
      <div className="mt-5 space-y-3">
        {[0, 1, 2, 3, 4, 5, 6].map((i) => <div key={i} className="skeleton h-5 w-full" />)}
      </div>
    </Card>
  )
}
