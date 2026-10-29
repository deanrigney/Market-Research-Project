import { motion } from 'motion/react'
import { percent, perShare } from '../format'
import { Card, FadeNumber } from './Card'

// One stat tile. It lifts slightly on hover (switched off by "reduce motion" via MotionConfig in App).
function Stat({ label, children }) {
  return (
    <motion.div
      whileHover={{ y: -3 }}
      transition={{ duration: 0.2 }}
      className="rounded-xl border border-line bg-surface-2/30 p-4"
    >
      <div className="text-sm text-muted">{label}</div>
      <div className="mt-1 text-4xl font-semibold tracking-tight tabular-nums">{children}</div>
    </motion.div>
  )
}

// Small arrow that points up for a positive difference and down for a negative one.
function Arrow({ up }) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" className={`h-5 w-5 ${up ? '' : 'rotate-180'}`} aria-hidden="true">
      <path d="M10 4l6 8H4z" />
    </svg>
  )
}

// Value per share vs. the current price.
export default function ResultCard({ company, price, valuation, updating }) {
  const upside = valuation.upside
  const pill = upside === null ? 'bg-surface-2 text-muted'
    : upside >= 0 ? 'bg-up/10 text-up' : 'bg-down/10 text-down'

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-xl font-semibold">{company.name}</h2>
        <span className="rounded-full border border-line bg-surface-2 px-2.5 py-0.5 text-xs font-medium text-neutral-300">
          {company.ticker}
        </span>
        {updating && <span className="text-xs text-muted">Updating…</span>}
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-3">
        <Stat label="Value per share (DCF)">
          <FadeNumber>{perShare(valuation.value_per_share)}</FadeNumber>
        </Stat>
        <Stat label="Current price">{perShare(valuation.price)}</Stat>
        <Stat label="Difference">
          <span className={`inline-flex items-center gap-1 rounded-full px-3 py-0.5 text-3xl ${pill}`}>
            {upside !== null && <Arrow up={upside >= 0} />}
            <FadeNumber>{upside === null ? '—' : `${upside >= 0 ? '+' : ''}${percent(upside)}`}</FadeNumber>
          </span>
        </Stat>
      </div>

      <p className="mt-5 text-xs text-muted">
        Price: {price.source}
        {price.fetched_at && `, fetched ${new Date(price.fetched_at).toLocaleString()}`}.
        Beta: {price.beta === null ? 'not available' : price.beta.toFixed(2)}.
      </p>
    </Card>
  )
}
