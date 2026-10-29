import { useState } from 'react'
import { fiscalYear, millions, percent } from '../format'

// Each row: label, and how to get its value (and formatted text) from a history year.
const ROWS = [
  { label: 'Revenue', show: (year) => millions(year.items.revenue?.value ?? null) },
  { label: 'Revenue growth', show: (year) => percent(year.revenue_growth) },
  { label: 'Operating income', show: (year) => millions(year.items.operating_income?.value ?? null) },
  { label: 'Operating margin', show: (year) => percent(year.operating_margin) },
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
  ['total_debt', 'Total debt'],
  ['diluted_shares', 'Diluted shares'],
]

// Link to the filing's folder on EDGAR, e.g. .../data/320193/000032019325000079/
function filingUrl(cik, record) {
  const source = record.components ? record.components[0] : record
  return `https://www.sec.gov/Archives/edgar/data/${Number(cik)}/${source.accn.replaceAll('-', '')}/`
}

export default function HistoryTable({ history, cik, fcfNote }) {
  const [showSources, setShowSources] = useState(false)

  return (
    <section className="rounded border border-neutral-800 p-4">
      <h2 className="text-lg font-semibold">History (from 10-K filings)</h2>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-sm tabular-nums">
          <thead>
            <tr className="text-neutral-400">
              <th className="py-1 pr-4 text-left font-normal"></th>
              {history.map((year) => (
                <th key={year.fiscal_year_end} className="px-2 py-1 text-right font-normal">
                  {fiscalYear(year.fiscal_year_end)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => (
              <tr key={row.label} className="border-t border-neutral-800">
                <td className="py-1 pr-4 whitespace-nowrap">{row.label}</td>
                {history.map((year) => (
                  <td key={year.fiscal_year_end} className="px-2 py-1 text-right whitespace-nowrap">
                    {row.show(year)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-neutral-400">* {fcfNote} "—" means the company didn't report it.</p>

      <button onClick={() => setShowSources(!showSources)} className="mt-3 text-sm text-sky-400 underline">
        {showSources ? 'Hide sources' : 'Show sources'}
      </button>

      {showSources && (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-xs">
            <tbody>
              {SOURCE_ITEMS.map(([key, label]) => {
                const tags = [...new Set(history.map((y) => y.items[key]?.tag).filter(Boolean))]
                return (
                  <tr key={key} className="border-t border-neutral-800 align-top">
                    <td className="py-1 pr-3 whitespace-nowrap">{label}</td>
                    <td className="py-1 pr-3 break-all text-neutral-300">{tags.join(', ') || 'not reported'}</td>
                    <td className="py-1 whitespace-nowrap">
                      {history.map((year) => {
                        const record = year.items[key]
                        if (!record) return null
                        return (
                          <a key={year.fiscal_year_end} href={filingUrl(cik, record)} target="_blank"
                             rel="noreferrer" className="mr-2 text-sky-400 underline">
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
          <p className="mt-1 text-xs text-neutral-400">
            Year links open the 10-K that reported that number on SEC EDGAR.
          </p>
        </div>
      )}
    </section>
  )
}
