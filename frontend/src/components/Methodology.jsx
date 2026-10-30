import { useEffect, useState } from 'react'
import { DEBT_METHODS, billions, percent } from '../format'
import { Card } from './Card'

// Reference page: how the whole model works. Every number comes from dcf_config.toml
// (via /api/methodology), so this page can't fall out of date with the settings.

function Section({ title, children }) {
  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="space-y-2.5 text-sm leading-relaxed text-neutral-300">{children}</div>
    </Card>
  )
}

function SpreadTable({ title, rows }) {
  return (
    <div className="overflow-x-auto">
      <h4 className="mb-1 font-medium text-neutral-100">{title}</h4>
      <table className="text-xs tabular-nums">
        <thead>
          <tr className="text-muted">
            <th className="py-1 pr-4 text-left font-normal">Interest coverage</th>
            <th className="py-1 pr-4 text-left font-normal">Rating</th>
            <th className="py-1 text-right font-normal">Spread</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => {
            const upper = index > 0 ? rows[index - 1].min_coverage : null
            const range = row.min_coverage === null ? `below ${upper}`
              : upper === null ? `${row.min_coverage} and up`
              : `${row.min_coverage} to ${upper}`
            return (
              <tr key={row.rating} className="border-t border-line">
                <td className="py-1 pr-4">{range}</td>
                <td className="py-1 pr-4">{row.rating}</td>
                <td className="py-1 text-right">{percent(row.spread, 2)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export default function Methodology({ lastResult }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/methodology', { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        return response.json()
      })
      .then(setData)
      .catch((err) => {
        if (err.name !== 'AbortError') setError('Could not load the settings. Is the backend running?')
      })
    return () => controller.abort()
  }, [])

  const header = (
    <header className="space-y-3 pt-6 pb-2 text-center">
      <h1 className="text-gradient text-4xl font-bold tracking-tight sm:text-5xl">Methodology</h1>
      {!data && !error && <p className="text-muted">Loading…</p>}
    </header>
  )
  if (error) return <div className="space-y-5">{header}<Card><p className="text-down">{error}</p></Card></div>
  if (!data) return header

  const { market, forecast, cost_of_debt: cod, warnings, industry_warnings: industry } = data.config

  return (
    <div className="space-y-5">
      <header className="space-y-3 pt-6 pb-2 text-center">
        <h1 className="text-gradient text-4xl font-bold tracking-tight sm:text-5xl">Methodology</h1>
        <p className="mx-auto max-w-2xl text-muted">
          How the Model Builder turns SEC filings into a value per share. Every number on this page is read from
          the model's settings file (backend/dcf_config.toml), so it always matches what the model uses.
        </p>
      </header>

      {lastResult && (
        <Section title={`For the company you last ran: ${lastResult.company.name} (${lastResult.company.ticker})`}>
          <p>
            Cost of debt: {DEBT_METHODS[lastResult.cost_of_debt.method_used]}
            {lastResult.cost_of_debt.rating && `, rating ${lastResult.cost_of_debt.rating}`}
            {lastResult.cost_of_debt.pre_tax_kd !== null && `, ${percent(lastResult.cost_of_debt.pre_tax_kd, 2)} before tax`}.
          </p>
          {lastResult.cost_of_debt.flags.length > 0 && (
            <ul className="list-disc pl-5">
              {lastResult.cost_of_debt.flags.map((flag) => <li key={flag}>{flag}</li>)}
            </ul>
          )}
          <p>Discount rate: {percent(lastResult.assumptions.discount_rate.value, 2)}, from {lastResult.assumptions.discount_rate.source}.</p>
          {lastResult.industry_warning && <p className="text-amber-200">{lastResult.industry_warning}</p>}
        </Section>
      )}

      <Section title="What a DCF is">
        <p>
          A discounted cash flow (DCF) model says a company is worth the cash it will produce in the future, with
          each future dollar shrunk ("discounted") because a dollar later is worth less than a dollar today. Money
          today can be invested, and the future is uncertain, so investors want a return for waiting.
        </p>
        <p>The model does this in five steps:</p>
        <ol className="list-decimal space-y-1 pl-5">
          <li><strong>Forecast free cash flow</strong> for {forecast.years} years: revenue → operating income → operating
            income × (1 − tax rate) + D&A − capex − increase in working capital. D&A is added back because it's an
            expense on paper, not cash leaving the business; capex is cash spent on equipment and buildings; and a
            growing business ties up more cash in working capital (see below).</li>
          <li><strong>Discount each year</strong> back to today: cash flow ÷ (1 + discount rate)^year. $100 in one year
            at 10% is worth $90.91 today; in two years, $82.64.</li>
          <li><strong>Add the terminal value</strong>, the value of every year after year {forecast.years}: next year's cash
            flow ÷ (discount rate − long-term growth), then discounted to today. This is usually most of the value.</li>
          <li><strong>Subtract debt, add cash.</strong> The total is the enterprise value (the whole business). Lenders are
            paid first, and cash belongs to shareholders, so equity value = enterprise value − debt + cash.</li>
          <li><strong>Divide by diluted shares</strong> to get the value per share, and compare it to the price.</li>
        </ol>
      </Section>

      <Section title="The four assumptions you can edit">
        <p>
          <strong>Revenue growth.</strong> Default: the company's revenue CAGR (compound annual growth rate) over the
          5 years of history, capped between {percent(forecast.growth_floor, 0)} and {percent(forecast.growth_cap, 0)}.
          Growth then slides in equal steps to {percent(forecast.growth_end, 0)} by year {forecast.years}, because fast
          growth rarely lasts.
        </p>
        <p><strong>Operating margin.</strong> Default: the average of the last 3 years' operating income ÷ revenue.
          The same margin is used in every forecast year.</p>
        <p>
          <strong>Discount rate (WACC).</strong> Default: the weighted average cost of capital, described below. If the
          stock has no beta, the discount rate is {percent(market.fallback_discount_rate, 0)}.
        </p>
        <p><strong>Long-term growth.</strong> Default: {percent(forecast.long_term_growth, 1)}. {forecast.long_term_growth_source}.
          It must stay below the discount rate, or the terminal value formula breaks.</p>
        <p className="text-muted">
          Not editable in v1, taken from the last 3 years of history: tax rate (total tax ÷ total pre-tax income; if
          that isn't meaningful because of losses, the {percent(forecast.statutory_tax_rate, 0)} US federal rate),
          D&A as % of revenue, capex as % of revenue, and working capital as % of revenue.
        </p>
      </Section>

      <Section title="Working capital">
        <p>
          A business needs cash tied up in day-to-day operations: customers who haven't paid yet (receivables) and
          stock on the shelves (inventory), partly offset by bills it hasn't paid its own suppliers yet (payables).
          When the business grows, more cash gets tied up this way, and that cash isn't available to investors.
        </p>
        <p className="rounded-lg border border-line bg-surface-2 px-3 py-2 font-mono text-xs">
          Working capital = (current assets − cash − short-term investments) − (current liabilities − short-term debt)
        </p>
        <p>
          Cash and short-term investments are left out because the model adds cash separately; short-term debt is left
          out because it's already counted as debt. The default is the 3-year average of working capital ÷ revenue.
          Each forecast year, working capital grows by that share of the revenue increase, and the increase is
          subtracted from free cash flow.
        </p>
        <p>
          Example: working capital at 10% of revenue and revenue up $50 → $5 more cash tied up, so free cash flow is $5
          lower. Many large companies (Apple, Microsoft, Coca-Cola) have <strong>negative</strong> working capital:
          customers pay them before they pay their suppliers, so suppliers effectively fund the business and growth
          frees up cash instead. If a company doesn't report current assets and liabilities (banks, for example),
          working capital is left out and the model says so.
        </p>
      </Section>

      <Section title="The discount rate">
        <p>The WACC blends what shareholders and lenders expect, weighted by how much of each the company uses:</p>
        <p className="rounded-lg border border-line bg-surface-2 px-3 py-2 font-mono text-xs">
          WACC = equity weight × cost of equity + debt weight × after-tax cost of debt
        </p>
        <p>Equity is weighted at market value (price × diluted shares) and debt at book value from the balance sheet.</p>
        <p>
          <strong>Cost of equity</strong> uses CAPM: risk-free rate + beta × equity risk premium. Beta measures how much
          the stock moves compared with the market (1.2 means about 20% more).
        </p>
        <ul className="list-disc pl-5">
          <li>Risk-free rate: <strong>{percent(market.risk_free_rate, 2)}</strong>. {market.risk_free_source}.</li>
          <li>Equity risk premium: <strong>{percent(market.equity_risk_premium, 1)}</strong>. {market.equity_risk_premium_source}.</li>
          <li>Beta: from Financial Modeling Prep, per company.</li>
        </ul>
      </Section>

      <Section title="Cost of debt">
        <p>
          Pre-tax cost of debt = risk-free rate + a default spread (extra interest for the risk of not being repaid).
          After-tax cost of debt = pre-tax × (1 − tax rate), because interest is tax-deductible. The spread is chosen
          in this order:
        </p>
        <ol className="list-decimal space-y-1 pl-5">
          <li><strong>No debt:</strong> debt's weight is zero, so the rate doesn't matter; risk-free + {percent(cod.moderate_spread, 0)} is used and flagged.</li>
          <li><strong>Actual rating:</strong> if you list one in backend/{cod.ratings_file} (e.g. <code>AAPL,AA+</code>). Ratings
            the table skips (AA+, BBB−) are priced at the base grade (AA, BBB) and flagged.</li>
          <li><strong>Synthetic rating:</strong> interest coverage = operating income ÷ interest expense, looked up in the tables
            below. Companies with a market cap of {billions(cod.large_cap_threshold)} or more use the large-company table.</li>
          <li><strong>Fallbacks</strong> when coverage can't be measured: cash larger than debt → {percent(cod.moderate_spread, 0)} spread;
            operating income zero or negative → the lowest bucket, flagged for review; profitable but no recent interest
            expense → {percent(cod.moderate_spread, 0)} spread, flagged.</li>
        </ol>
        <p><strong>Guardrails:</strong></p>
        <ul className="list-disc pl-5">
          <li>Never below the risk-free rate; never more than risk-free + {percent(cod.max_spread_above_risk_free, 0)} (higher spreads are capped and flagged).</li>
          <li>If the latest year has no interest expense, a year up to {cod.max_interest_age_years} years older is used and flagged; older than that isn't used.</li>
          <li>Sanity check: interest ÷ average debt (what the company actually paid). If it's more than {percent(cod.sanity_check_tolerance, 0)} away
            from the rate used, it's flagged. It never changes the rate.</li>
          <li>ETFs are skipped: a fund has no cost of debt of its own.</li>
        </ul>
        <p className="text-muted">Source of the tables: {cod.table_source}.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <SpreadTable title={`Large companies (${billions(cod.large_cap_threshold)}+ market cap)`} rows={cod.large_cap_table} />
          <SpreadTable title="Smaller and riskier companies" rows={cod.small_cap_table} />
        </div>
      </Section>

      <Section title="Warnings">
        <p>The model always shows its number, but adds a warning when the number needs care:</p>
        <ul className="list-disc pl-5">
          <li><strong>Value per share zero or negative:</strong> forecast cash flows don't cover the debt. Simple DCFs don't
            suit companies that are only just becoming profitable.</li>
          <li><strong>Negative forecast free cash flow:</strong> capex and the increase in working capital are higher than
            after-tax operating income plus D&A in some year.</li>
          <li><strong>Terminal value above {percent(warnings.terminal_share, 0)} of the total:</strong> the answer depends mostly on the
            long-term growth and discount rate guesses.</li>
        </ul>
        <p>
          <strong>Industries a standard DCF doesn't fit</strong>, detected by SIC code from EDGAR:
        </p>
        <ul className="list-disc pl-5">
          {industry.kinds.map((kind) => (
            <li key={kind.name}>
              <strong>{kind.name}</strong> (SIC {kind.sic_ranges.map(([low, high]) => low === high ? low : `${low}–${high}`).join(', ')}): {kind.why}
            </li>
          ))}
        </ul>
      </Section>

      <Section title="Data sources">
        <p>
          <strong>Financial statements: SEC EDGAR</strong> (free, official). Annual 10-K values only, one value per fiscal
          year. When a later filing restates a year, the most recent number is used. Companies label the same item with
          different XBRL tags, so each item tries a list of tags in order and records which one it used. Total debt is
          long-term debt + its current part + short-term borrowings; D&A falls back to depreciation + intangible
          amortization when there's no total. Calculated lines are labeled on the Financials tab. Missing values show as "—" and are never estimated. Downloads are cached
          for 7 days.
        </p>
        <p>
          <strong>Share price, beta, market cap and dividend: Financial Modeling Prep</strong>, free plan: end-of-day
          prices, 250 calls a day, personal use only. Cached for 1 hour. If the price can't be fetched, you can type it in.
        </p>
        <p>
          <strong>Daily price history (the chart and the 52-week range): Tiingo</strong>, free plan: about 5 years of
          end-of-day prices for all US stocks, 50 requests an hour and 1,000 a day, personal use only. Prices are
          adjusted for stock splits (a 4-for-1 split divides every earlier price by 4, so the chart doesn't show a fake
          crash) but not for dividends. Cached until the next day.
        </p>
        <p>
          <strong>Earnings markers on the chart: SEC EDGAR</strong> filing index. An earnings release is an 8-K that
          lists Item 2.02 ("Results of Operations and Financial Condition"), the item companies use to announce
          quarterly results. Each is paired with the 10-Q or 10-K filed for that quarter. 10-Qs and 10-Ks are marked on
          the day they were filed. Re-checked daily.
        </p>
        <p>
          <strong>Latest news: Finnhub</strong>, free plan: headlines from the last 30 days, 60 requests a minute,
          personal use only. Only the headline, source, date and link are shown; the article stays on the publisher's
          site. "About" a company means the headline names it (its SEC name without endings like "Inc.") or shows its
          ticker like "(KO)" or "$KO". This month's news is re-checked every hour.
        </p>
      </Section>

      <Section title="Limitations">
        <ul className="list-disc pl-5">
          {data.notes.map((note) => <li key={note}>{note}</li>)}
          <li>Historical free cash flow in the history table uses the forecast formula (including the actual change in
            working capital), so it won't match reported operating cash flow − capex exactly.</li>
        </ul>
      </Section>
    </div>
  )
}
