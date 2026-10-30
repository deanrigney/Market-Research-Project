import { percent } from '../format'
import { Card } from './Card'

// One plain-English sentence per assumption.
const EXPLAIN = {
  revenue_growth: 'How fast sales grow in forecast year 1. Growth then slides in equal steps to 3% by year 5.',
  operating_margin: 'The share of each dollar of sales left as operating profit, before interest and tax.',
  discount_rate: 'The yearly return investors need for the risk of owning this business. Future cash is shrunk by this rate.',
  long_term_growth: 'How fast cash flow grows every year after year 5, forever. Keep it near long-run inflation plus a little growth.',
  tax_rate: 'The share of operating profit paid as tax.',
  da_pct_revenue: 'Depreciation and amortization: an expense on paper, not cash, so it is added back.',
  capex_pct_revenue: 'Capital expenditure: cash spent on equipment and buildings to keep growing.',
  working_capital_pct_revenue:
    'Cash tied up in day-to-day operations. As revenue grows, this share of the increase is held back; negative means suppliers fund the business, so growth frees up cash.',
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
  ['working_capital_pct_revenue', 'Working capital (% of revenue)'],
]

// drafts: what you've typed, e.g. {discount_rate: "8.5"}. onDraftChange(name, text or null).
export default function Assumptions({ assumptions, drafts, onDraftChange }) {
  return (
    <Card>
      <h2 className="text-lg font-semibold">Assumptions</h2>
      <p className="text-sm text-muted">Edit any of these four; the value updates automatically.</p>

      <div className="mt-5 grid gap-5 sm:grid-cols-2">
        {EDITABLE.map(([name, label]) => {
          const assumption = assumptions[name]
          // The default is what the model picked before your edit.
          const defaultValue = assumption.default ?? assumption.value
          const edited = drafts[name] !== undefined
          return (
            <div key={name} className="rounded-xl border border-line bg-surface-2/40 p-4">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor={name} className="font-medium">{label}</label>
                {edited && (
                  <button
                    onClick={() => onDraftChange(name, null)}
                    className="rounded-full border border-line px-2.5 py-0.5 text-xs text-neutral-300 transition hover:bg-surface-2"
                  >
                    Reset to {percent(defaultValue, 2)}
                  </button>
                )}
              </div>
              <div className="mt-2 flex items-center gap-2">
                <input
                  id={name}
                  type="number"
                  step="0.1"
                  inputMode="decimal"
                  value={edited ? drafts[name] : (defaultValue * 100).toFixed(2)}
                  onChange={(event) => onDraftChange(name, event.target.value)}
                  className={`w-28 rounded-lg border bg-surface-2 px-3 py-1.5 text-right text-lg tabular-nums outline-none focus:border-blue-light/60 ${
                    edited ? 'border-blue-light/50' : 'border-line'
                  }`}
                />
                <span className="text-muted">%</span>
              </div>
              <p className="mt-2 text-sm text-neutral-300">{EXPLAIN[name]}</p>
              <p className="mt-1 text-xs text-muted">
                {edited && 'Using your input. '}
                Default {percent(defaultValue, 2)}: {assumption.default_source ?? assumption.source}
              </p>
            </div>
          )
        })}
      </div>

      <h3 className="mt-6 text-sm font-medium text-neutral-300">From history (not editable in v1)</h3>
      <ul className="mt-2 divide-y divide-line text-sm">
        {FIXED.map(([name, label]) => (
          <li key={name} className="flex flex-col gap-0.5 py-2 sm:flex-row sm:gap-3">
            <span className="shrink-0 tabular-nums sm:w-56">
              {label}: <strong>{percent(assumptions[name].value)}</strong>
            </span>
            <span className="text-muted">{assumptions[name].source}. {EXPLAIN[name]}</span>
          </li>
        ))}
      </ul>
    </Card>
  )
}
