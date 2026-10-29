import { percent, perShare } from '../format'
import { Card, FadeNumber } from './Card'

function Stat({ label, children }) {
  return (
    <div>
      <div className="text-sm text-muted">{label}</div>
      <div className="mt-1 text-4xl font-semibold tracking-tight tabular-nums sm:text-5xl">{children}</div>
    </div>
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

      <div className="mt-5 grid gap-6 sm:grid-cols-3">
        <Stat label="Value per share (DCF)">
          <FadeNumber>{perShare(valuation.value_per_share)}</FadeNumber>
        </Stat>
        <Stat label="Current price">{perShare(valuation.price)}</Stat>
        <div>
          <div className="text-sm text-muted">Difference</div>
          <div className="mt-2">
            <span className={`inline-block rounded-full px-3 py-1 text-2xl font-semibold tabular-nums sm:text-3xl ${pill}`}>
              <FadeNumber>{upside === null ? '—' : `${upside >= 0 ? '+' : ''}${percent(upside)}`}</FadeNumber>
            </span>
          </div>
        </div>
      </div>

      <p className="mt-5 text-xs text-muted">
        Price: {price.source}
        {price.fetched_at && `, fetched ${new Date(price.fetched_at).toLocaleString()}`}.
        Beta: {price.beta === null ? 'not available' : price.beta.toFixed(2)}.
      </p>
    </Card>
  )
}
