import { useState } from 'react'
import { filingUrl, fiscalYear, millions, percent } from '../format'
import { Card, SwipeHint } from './Card'

// Green/red only for up/down: used on the growth row.
function upDown(value) {
  if (value === null || value === undefined || value === 0) return ''
  return value > 0 ? 'text-up' : 'text-down'
}

// Each row: label, the formatted text, and an optional color.
const ROWS = [
  { label: 'Revenue', show: (year) => millions(year.items.revenue?.value ?? null) },
  { label: 'Revenue growth', show: (year) => percent(year.revenue_growth), color: (year) => upDown(year.revenue_growth) },
  { label: 'Operating income', show: (year) => millions(year.items.operating_income?.value ?? null) },
  { label: 'Operating margin', show: (year) => percent(year.operating_margin) },
  { label: 'Change in working capital', show: (year) => millions(year.change_in_working_capital ?? null) },
  { label: 'Free cash flow*', show: (year) => millions(year.free_cash_flow) },
]

// The EDGAR items behind the table, for the sources list.
const SOURCE_ITEMS = [
  ['revenue', 'Revenue'],
  ['operating_income', 'Operating income'],
  ['depreciation_amortization', 'D&A'],
  ['capex', 'Capex'],
  ['income_tax', 'Income tax'],
  ['pretax_income', 'Pre-tax income'],
  ['cash', 'Cash'],
  ['short_term_investments', 'Short-term investments'],
  ['current_assets', 'Current assets'],
  ['current_liabilities', 'Current liabilities'],
  ['short_term_debt', 'Short-term debt'],
  ['total_debt', 'Total debt'],
  ['diluted_shares', 'Diluted shares'],
]

export default function HistoryTable({ history, cik, fcfNote }) {
  const [showSources, setShowSources] = useState(false)

  return (
    <Card>
      <h2 className="text-lg font-semibold">History</h2>
      <p className="text-sm text-muted">From the company's 10-K filings.</p>
      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-sm tabular-nums">
          <thead>
            <tr className="text-muted">
              <th className="py-2 pr-4 text-left font-normal"></th>
              {history.map((year) => (
                <th key={year.fiscal_year_end} className="px-3 py-2 text-right font-normal">
                  {fiscalYear(year.fiscal_year_end)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {ROWS.map((row) => (
              <tr key={row.label} className="transition hover:bg-white/[0.02]">
                <td className="py-2 pr-4 whitespace-nowrap text-neutral-300">{row.label}</td>
                {history.map((year) => (
                  <td key={year.fiscal_year_end} className={`px-3 py-2 text-right whitespace-nowrap ${row.color?.(year) ?? ''}`}>
                    {row.show(year)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SwipeHint />
      <p className="mt-3 text-xs text-muted">* {fcfNote} "—" means the company didn't report it.</p>

      <button
        onClick={() => setShowSources(!showSources)}
        className="mt-4 rounded-full border border-line px-3 py-1 text-sm text-neutral-300 transition hover:bg-surface-2"
      >
        {showSources ? 'Hide sources' : 'Show sources'}
      </button>

      {showSources && (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-xs">
            <tbody className="divide-y divide-line">
              {SOURCE_ITEMS.map(([key, label]) => {
                const tags = [...new Set(history.map((y) => y.items[key]?.tag).filter(Boolean))]
                return (
                  <tr key={key} className="align-top">
                    <td className="py-2 pr-3 whitespace-nowrap text-neutral-300">{label}</td>
                    <td className="py-2 pr-3 break-all text-muted">{tags.join(', ') || 'not reported'}</td>
                    <td className="py-2 whitespace-nowrap">
                      {history.map((year) => {
                        const record = year.items[key]
                        if (!record) return null
                        return (
                          <a key={year.fiscal_year_end} href={filingUrl(cik, record)} target="_blank"
                             rel="noreferrer" className="mr-2 text-blue-light underline-offset-2 hover:underline">
                            {fiscalYear(year.fiscal_year_end)}
                          </a>
                        )
                      })}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-muted">Year links open the 10-K that reported that number on SEC EDGAR.</p>
        </div>
      )}
    </Card>
  )
}
