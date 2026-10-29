import { percent } from '../format'

// One plain-English sentence per assumption.
const EXPLAIN = {
  revenue_growth: 'How fast sales grow in forecast year 1. Growth then slides in equal steps to 3% by year 5.',
  operating_margin: 'The share of each dollar of sales left as operating profit, before interest and tax.',
  discount_rate: 'The yearly return investors need for the risk of owning this business. Future cash is shrunk by this rate.',
  long_term_growth: 'How fast cash flow grows every year after year 5, forever. Keep it near long-run inflation plus a little growth.',
  tax_rate: 'The share of operating profit paid as tax.',
  da_pct_revenue: 'Depreciation and amortization: an expense on paper, not cash, so it is added back.',
  capex_pct_revenue: 'Capital expenditure: cash spent on equipment and buildings to keep growing.',
}

const EDITABLE = [
  ['revenue_growth', 'Revenue growth (year 1)'],
  ['operating_margin', 'Operating margin'],
  ['discount_rate', 'Discount rate (WACC)'],
  ['long_term_growth', 'Long-term growth'],
]

const FIXED = [
  ['tax_rate', 'Tax rate'],
  ['da_pct_revenue', 'D&A (% of revenue)'],
  ['capex_pct_revenue', 'Capex (% of revenue)'],
]

// drafts: what you've typed, e.g. {discount_rate: "8.5"}. onDraftChange(name, text or null).
export default function Assumptions({ assumptions, drafts, onDraftChange }) {
  return (
    <section className="rounded border border-neutral-800 p-4">
      <h2 className="text-lg font-semibold">Assumptions</h2>
      <p className="text-sm text-neutral-400">Edit any of these four; the value updates automatically.</p>

      <div className="mt-3 grid gap-4 sm:grid-cols-2">
        {EDITABLE.map(([name, label]) => {
          const assumption = assumptions[name]
          // The default is what the model picked before your edit.
          const defaultValue = assumption.default ?? assumption.value
          const edited = drafts[name] !== undefined
          return (
            <div key={name}>
              <label htmlFor={name} className="font-medium">{label}</label>
              <div className="mt-1 flex items-center gap-2">
                <input
                  id={name}
                  type="number"
                  step="0.1"
                  inputMode="decimal"
                  value={edited ? drafts[name] : (defaultValue * 100).toFixed(2)}
                  onChange={(event) => onDraftChange(name, event.target.value)}
                  className="w-28 rounded border border-neutral-700 bg-neutral-900 px-2 py-1 text-right tabular-nums"
                />
                <span>%</span>
                {edited && (
                  <button onClick={() => onDraftChange(name, null)} className="text-sm text-sky-400 underline">
                    reset to {percent(defaultValue, 2)}
                  </button>
                )}
              </div>
              <p className="mt-1 text-sm text-neutral-300">{EXPLAIN[name]}</p>
              <p className="text-xs text-neutral-400">
                {edited && 'Using your input. '}
                Default {percent(defaultValue, 2)}: {assumption.default_source ?? assumption.source}
              </p>
            </div>
          )
        })}
      </div>

      <h3 className="mt-5 font-medium">From history (not editable in v1)</h3>
      <ul className="mt-1 space-y-2 text-sm">
        {FIXED.map(([name, label]) => (
          <li key={name}>
            <span className="tabular-nums">{label}: <strong>{percent(assumptions[name].value)}</strong></span>
            <span className="text-neutral-400"> ({assumptions[name].source}). {EXPLAIN[name]}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
