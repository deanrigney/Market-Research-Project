import { motion } from 'motion/react'
import { billions, filingUrl, fiscalYear, millions, percent, perShare } from '../format'

// "2026-01-20" -> "Jan 20, 2026"
function shortDate(isoDate) {
  return new Date(`${isoDate}T00:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

// Trillions, billions or millions, whichever reads best: $5.09T, $2.8B, $412M.
function marketCap(value) {
  if (value === null || value === undefined) return '—'
  if (value >= 1e12) return `$${(value / 1e12).toFixed(2)}T`
  return value >= 1e9 ? billions(value) : millions(value)
}

// One stat: label, big number, an optional detail line, then where it came from.
// A note (e.g. "No dividend.") explains a missing or unusual value in plain English.
function Tile({ label, value, detail, stat }) {
  return (
    <motion.div
      whileHover={{ y: -3 }}
      transition={{ duration: 0.2 }}
      className="glass-card flex flex-col rounded-2xl p-4"
    >
      <div className="text-sm text-muted">{label}</div>
      <div className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">{value}</div>
      {detail && <div className="mt-1 text-sm text-neutral-300 tabular-nums">{detail}</div>}
      {stat.note && <div className="mt-1 text-sm text-neutral-300">{stat.note}</div>}
      <div className="mt-auto pt-3 text-xs text-muted">{stat.source}</div>
    </motion.div>
  )
}

// The key stats on the Overview tab. Every number says where it came from; missing ones show "—".
export default function StatsGrid({ stats, cik }) {
  const { week52, market_cap: cap, pe, dividend_yield: dividend, beta } = stats
  const hasRange = week52.low !== null && week52.high !== null

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <Tile
        label="52-week range"
        value={hasRange ? `${perShare(week52.low)} – ${perShare(week52.high)}` : '—'}
        detail={week52.low_date && `Low ${shortDate(week52.low_date)} · High ${shortDate(week52.high_date)}`}
        stat={week52}
      />
      <Tile label="Market cap" value={marketCap(cap.value)} stat={cap} />
      <Tile
        label="P/E ratio"
        value={pe.value === null ? '—' : `${pe.value.toFixed(1)}×`}
        detail={pe.eps !== null && (
          <>
            Diluted EPS {perShare(pe.eps)} ({fiscalYear(pe.eps_fiscal_year_end)},{' '}
            <a href={filingUrl(cik, pe.eps_filing)} target="_blank" rel="noreferrer" className="text-blue-light underline-offset-2 hover:underline">
              10-K
            </a>)
          </>
        )}
        stat={pe}
      />
      <Tile
        label="Dividend yield"
        value={dividend.value === null ? '—' : percent(dividend.value, 2)}
        detail={dividend.dividend > 0 && `${perShare(dividend.dividend)} a share per year`}
        stat={dividend}
      />
      <Tile label="Beta" value={beta.value === null ? '—' : beta.value.toFixed(2)} stat={beta} />
    </div>
  )
}
