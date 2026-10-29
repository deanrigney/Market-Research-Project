import { percent, perShare } from '../format'

// Value per share vs. the current price.
export default function ResultCard({ company, price, valuation }) {
  const upside = valuation.upside
  const color = upside === null ? '' : upside >= 0 ? 'text-green-400' : 'text-red-400'

  return (
    <section className="rounded border border-neutral-800 p-4">
      <h2 className="text-lg font-semibold">
        {company.name} <span className="text-neutral-400">({company.ticker})</span>
      </h2>
      <div className="mt-3 flex flex-wrap gap-x-10 gap-y-3 tabular-nums">
        <div>
          <div className="text-sm text-neutral-400">Value per share (DCF)</div>
          <div className="text-3xl font-semibold">{perShare(valuation.value_per_share)}</div>
        </div>
        <div>
          <div className="text-sm text-neutral-400">Current price</div>
          <div className="text-3xl font-semibold">{perShare(valuation.price)}</div>
        </div>
        <div>
          <div className="text-sm text-neutral-400">Difference</div>
          <div className={`text-3xl font-semibold ${color}`}>
            {upside === null ? '—' : `${upside >= 0 ? '+' : ''}${percent(upside)}`}
          </div>
        </div>
      </div>
      <p className="mt-3 text-sm text-neutral-400">
        Price: {price.source}
        {price.fetched_at && `, fetched ${new Date(price.fetched_at).toLocaleString()}`}.
        Beta: {price.beta === null ? 'not available' : price.beta.toFixed(2)}.
      </p>
    </section>
  )
}
